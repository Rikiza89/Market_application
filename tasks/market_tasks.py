"""
市場関連の非同期タスク。

Celeryワーカーで実行される定期タスクおよびオンデマンドタスクを定義。
価格更新・SL/TPトリガーチェックなどのバックグラウンド処理。
"""

import logging
from decimal import Decimal

from celery import shared_task
from django.utils import timezone

from markets.models import Asset
from trading.models import Trade, TradeStatus, OrderType
from portfolio.models import Transaction, TransactionType
from users.models import UserProfile
from services.market_data import get_current_price, DataFetchError

logger = logging.getLogger(__name__)


@shared_task(
    bind=True,
    max_retries=3,
    default_retry_delay=30,
    soft_time_limit=60,
    name="tasks.market_tasks.update_watched_asset_prices",
)
def update_watched_asset_prices(self) -> dict[str, str]:
    """
    オープンポジションを持つ全資産の価格を更新し、SL/TPをチェックする。

    Celery Beatにより定期実行される。
    各資産の現在価格を取得し、ストップロス・テイクプロフィットの
    トリガー条件を判定する。

    Returns:
        処理結果のサマリー辞書
    """
    # オープン中の取引がある資産のみ対象
    open_trades = Trade.objects.filter(
        status=TradeStatus.OPEN
    ).select_related("asset", "user")

    if not open_trades.exists():
        logger.info("オープン取引なし: SL/TPチェックスキップ")
        return {"status": "skipped", "reason": "no_open_trades"}

    # 資産ごとに価格取得を集約（API呼び出し最小化）
    asset_symbols: set[str] = {t.asset.symbol for t in open_trades}
    price_cache: dict[str, Decimal] = {}

    for symbol in asset_symbols:
        try:
            price_cache[symbol] = get_current_price(symbol)
        except DataFetchError as e:
            logger.warning("価格取得失敗（スキップ）: symbol=%s, error=%s", symbol, str(e))
            continue

    triggered_count = 0

    for trade in open_trades:
        current_price = price_cache.get(trade.asset.symbol)
        if current_price is None:
            continue

        triggered = _check_sl_tp_trigger(trade, current_price)
        if triggered:
            triggered_count += 1

    result = {
        "status": "completed",
        "assets_checked": str(len(price_cache)),
        "trades_checked": str(open_trades.count()),
        "triggers_executed": str(triggered_count),
    }
    logger.info("価格更新完了: %s", result)
    return result


def _check_sl_tp_trigger(trade: Trade, current_price: Decimal) -> bool:
    """
    個別取引のSL/TPトリガーをチェックし、該当時は自動決済する。

    買いポジション:
        - SLトリガー: 現在価格 <= ストップロス価格
        - TPトリガー: 現在価格 >= テイクプロフィット価格
    売りポジション:
        - SLトリガー: 現在価格 >= ストップロス価格
        - TPトリガー: 現在価格 <= テイクプロフィット価格

    Args:
        trade: チェック対象の取引
        current_price: 現在価格

    Returns:
        トリガーが発動した場合True
    """
    is_buy = trade.order_type == OrderType.BUY
    triggered = False
    trigger_reason = ""

    if trade.stop_loss:
        if is_buy and current_price <= trade.stop_loss:
            triggered = True
            trigger_reason = "ストップロス"
        elif not is_buy and current_price >= trade.stop_loss:
            triggered = True
            trigger_reason = "ストップロス"

    if not triggered and trade.take_profit:
        if is_buy and current_price >= trade.take_profit:
            triggered = True
            trigger_reason = "テイクプロフィット"
        elif not is_buy and current_price <= trade.take_profit:
            triggered = True
            trigger_reason = "テイクプロフィット"

    if triggered:
        _auto_close_trade(trade, current_price, trigger_reason)

    return triggered


def _auto_close_trade(
    trade: Trade,
    close_price: Decimal,
    reason: str,
) -> None:
    """
    トリガーされた取引を自動決済する。

    Args:
        trade: 決済する取引
        close_price: 決済価格
        reason: 決済理由（SL/TP）
    """
    from django.db import transaction as db_transaction

    pnl = trade.calculate_pnl(close_price)

    with db_transaction.atomic():
        # Trade更新
        trade.close_price = close_price
        trade.status = TradeStatus.CLOSED
        trade.pnl = pnl
        trade.closed_at = timezone.now()
        trade.save(update_fields=[
            "close_price", "status", "pnl", "closed_at",
        ])

        # 残高更新（売却額 + 損益を加算）
        profile = UserProfile.objects.select_for_update().get(
            user_id=trade.user_id
        )
        # 買いポジションの場合: 元本 + 損益 を返却
        if trade.order_type == OrderType.BUY:
            return_amount = trade.quantity * close_price
            profile.balance += return_amount
        else:
            # 売りポジションの場合: 損益のみ（既にエントリー時に受け取り済み）
            profile.balance += pnl
        profile.save(update_fields=["balance", "updated_at"])

        # Transaction記録
        Transaction.objects.create(
            user_id=trade.user_id,
            transaction_type=TransactionType.PNL,
            amount=pnl,
            balance_after=profile.balance,
            description=(
                f"自動決済（{reason}）: {trade.asset.symbol} "
                f"x{trade.quantity} @ ¥{close_price:,.2f} "
                f"(損益: ¥{pnl:,.2f})"
            ),
            trade=trade,
        )

    logger.info(
        "自動決済実行: trade=%d, reason=%s, price=%s, pnl=%s",
        trade.id, reason, close_price, pnl,
    )


@shared_task(
    bind=True,
    max_retries=2,
    default_retry_delay=10,
    name="tasks.market_tasks.fetch_price_async",
)
def fetch_price_async(self, symbol: str) -> dict[str, str]:
    """
    非同期で単一シンボルの価格を取得する。

    UIからのオンデマンド価格更新リクエストに使用。

    Args:
        symbol: ティッカーシンボル

    Returns:
        価格情報辞書
    """
    try:
        price = get_current_price(symbol)
        return {
            "symbol": symbol,
            "price": str(price),
            "status": "success",
        }
    except DataFetchError as e:
        logger.error("非同期価格取得失敗: symbol=%s, error=%s", symbol, str(e))
        # リトライ
        raise self.retry(exc=e)