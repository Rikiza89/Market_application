"""
取引エンジンサービス。

ペーパートレーディングの注文処理を管理する。
残高チェック・ポジション更新・トランザクション記録を
アトミックに実行し、データ整合性を保証する。
"""

import logging
from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from django.db import transaction as db_transaction
from django.utils import timezone

from markets.models import Asset
from trading.models import Trade, TradeStatus, OrderType
from portfolio.models import Portfolio, Transaction, TransactionType
from users.models import UserProfile
from services.market_data import get_current_price, DataFetchError

logger = logging.getLogger(__name__)


class TradingError(Exception):
    """取引処理の基底例外。"""
    pass


class InsufficientBalanceError(TradingError):
    """残高不足例外。"""
    pass


class InsufficientPositionError(TradingError):
    """保有数量不足例外（売り注文時）。"""
    pass


class InvalidOrderError(TradingError):
    """不正な注文パラメータ例外。"""
    pass


@dataclass(frozen=True)
class OrderRequest:
    """
    注文リクエスト。

    ビュー層から取引エンジンへ渡す注文データの構造体。
    バリデーション済みの値のみを格納する。

    Attributes:
        user_id: ユーザーID
        symbol: ティッカーシンボル
        order_type: 買い/売り
        quantity: 注文数量
        stop_loss: ストップロス価格（任意）
        take_profit: テイクプロフィット価格（任意）
    """

    user_id: int
    symbol: str
    order_type: str
    quantity: Decimal
    stop_loss: Optional[Decimal] = None
    take_profit: Optional[Decimal] = None


@dataclass(frozen=True)
class OrderResult:
    """
    注文実行結果。

    取引エンジンからビュー層へ返す実行結果の構造体。

    Attributes:
        success: 成功フラグ
        trade: 作成されたTradeオブジェクト
        message: 結果メッセージ
        executed_price: 約定価格
        total_cost: 取引総額
    """

    success: bool
    trade: Optional[Trade] = None
    message: str = ""
    executed_price: Decimal = Decimal("0")
    total_cost: Decimal = Decimal("0")


def _validate_order(request: OrderRequest) -> None:
    """
    注文リクエストのバリデーション。

    Args:
        request: 注文リクエスト

    Raises:
        InvalidOrderError: パラメータ不正時
    """
    if request.quantity <= Decimal("0"):
        raise InvalidOrderError("数量は正の値でなければなりません")

    if request.order_type not in (OrderType.BUY, OrderType.SELL):
        raise InvalidOrderError(f"不正な注文種別: {request.order_type}")

    if request.stop_loss is not None and request.stop_loss <= Decimal("0"):
        raise InvalidOrderError("ストップロスは正の値でなければなりません")

    if request.take_profit is not None and request.take_profit <= Decimal("0"):
        raise InvalidOrderError("テイクプロフィットは正の値でなければなりません")


def _get_or_create_asset(symbol: str, asset_type: str = "stock") -> Asset:
    """
    Assetレコードを取得または作成する。

    初回取引時に自動でAssetマスタに登録する。

    Args:
        symbol: ティッカーシンボル
        asset_type: 資産種別

    Returns:
        Assetオブジェクト
    """
    # FXペアの判定
    if symbol.upper().endswith("=X"):
        asset_type = "forex"

    asset, created = Asset.objects.get_or_create(
        symbol=symbol.upper(),
        defaults={
            "name": symbol.upper(),
            "asset_type": asset_type,
        },
    )
    if created:
        logger.info("新規アセット登録: symbol=%s, type=%s", symbol, asset_type)
    return asset


def execute_order(request: OrderRequest) -> OrderResult:
    """
    注文を実行する。

    残高チェック→価格取得→Trade作成→Portfolio更新→Transaction記録を
    単一トランザクション内でアトミックに実行する。

    Args:
        request: 注文リクエスト

    Returns:
        OrderResult: 実行結果

    Raises:
        TradingError: 取引処理エラー
    """
    _validate_order(request)

    try:
        current_price = get_current_price(request.symbol)
    except DataFetchError as e:
        raise TradingError(f"価格取得失敗: {e}") from e

    total_cost = request.quantity * current_price

    # アトミックトランザクションで全操作を実行
    with db_transaction.atomic():
        profile = UserProfile.objects.select_for_update().get(
            user_id=request.user_id
        )
        asset = _get_or_create_asset(request.symbol)

        if request.order_type == OrderType.BUY:
            return _execute_buy(
                profile=profile,
                asset=asset,
                request=request,
                current_price=current_price,
                total_cost=total_cost,
            )
        else:
            return _execute_sell(
                profile=profile,
                asset=asset,
                request=request,
                current_price=current_price,
            )


def _execute_buy(
    profile: UserProfile,
    asset: Asset,
    request: OrderRequest,
    current_price: Decimal,
    total_cost: Decimal,
) -> OrderResult:
    """
    買い注文を実行する。

    残高から取引額を減算し、ポートフォリオの平均取得価格を更新する。
    select_for_updateで排他ロックを取得済みの前提。

    Args:
        profile: ユーザープロファイル（ロック済み）
        asset: 取引対象資産
        request: 注文リクエスト
        current_price: 現在価格
        total_cost: 取引総額

    Returns:
        OrderResult

    Raises:
        InsufficientBalanceError: 残高不足
    """
    if not profile.has_sufficient_balance(total_cost):
        raise InsufficientBalanceError(
            f"残高不足: 必要額 ¥{total_cost:,.2f}, 現在残高 ¥{profile.balance:,.2f}"
        )

    # 残高減算
    profile.balance -= total_cost
    profile.save(update_fields=["balance", "updated_at"])

    # Trade作成
    trade = Trade.objects.create(
        user_id=request.user_id,
        asset=asset,
        order_type=OrderType.BUY,
        quantity=request.quantity,
        price=current_price,
        stop_loss=request.stop_loss,
        take_profit=request.take_profit,
        status=TradeStatus.OPEN,
    )

    # Portfolio更新（加重平均取得価格を再計算）
    position, created = Portfolio.objects.select_for_update().get_or_create(
        user_id=request.user_id,
        asset=asset,
        defaults={"quantity": Decimal("0"), "avg_price": Decimal("0")},
    )

    # 新しい平均取得価格: (既存数量*既存平均 + 新規数量*約定価格) / 合計数量
    total_qty = position.quantity + request.quantity
    if total_qty > Decimal("0"):
        position.avg_price = (
            (position.quantity * position.avg_price + request.quantity * current_price)
            / total_qty
        )
    position.quantity = total_qty
    position.save(update_fields=["quantity", "avg_price", "updated_at"])

    # Transaction記録
    Transaction.objects.create(
        user_id=request.user_id,
        transaction_type=TransactionType.BUY,
        amount=-total_cost,
        balance_after=profile.balance,
        description=f"買い: {asset.symbol} x{request.quantity} @ ¥{current_price:,.2f}",
        trade=trade,
    )

    logger.info(
        "買い注文実行: user=%d, symbol=%s, qty=%s, price=%s, total=%s",
        request.user_id, request.symbol, request.quantity, current_price, total_cost,
    )

    return OrderResult(
        success=True,
        trade=trade,
        message=f"{asset.symbol} を {request.quantity} 株 ¥{current_price:,.2f} で購入しました",
        executed_price=current_price,
        total_cost=total_cost,
    )


def _execute_sell(
    profile: UserProfile,
    asset: Asset,
    request: OrderRequest,
    current_price: Decimal,
) -> OrderResult:
    """
    売り注文を実行する。

    保有ポジションから数量を減算し、実現損益を計算する。
    売却額を残高に加算する。

    Args:
        profile: ユーザープロファイル（ロック済み）
        asset: 取引対象資産
        request: 注文リクエスト
        current_price: 現在価格

    Returns:
        OrderResult

    Raises:
        InsufficientPositionError: 保有数量不足
    """
    try:
        position = Portfolio.objects.select_for_update().get(
            user_id=request.user_id,
            asset=asset,
        )
    except Portfolio.DoesNotExist:
        raise InsufficientPositionError(
            f"{asset.symbol} のポジションがありません"
        )

    if position.quantity < request.quantity:
        raise InsufficientPositionError(
            f"保有数量不足: 保有 {position.quantity}, 売却要求 {request.quantity}"
        )

    # 売却額と損益計算
    sell_amount = request.quantity * current_price
    pnl = (current_price - position.avg_price) * request.quantity

    # 残高加算
    profile.balance += sell_amount
    profile.save(update_fields=["balance", "updated_at"])

    # Trade作成（売り注文はクローズ状態で作成）
    trade = Trade.objects.create(
        user_id=request.user_id,
        asset=asset,
        order_type=OrderType.SELL,
        quantity=request.quantity,
        price=position.avg_price,
        close_price=current_price,
        status=TradeStatus.CLOSED,
        pnl=pnl,
        closed_at=timezone.now(),
    )

    # Portfolio更新
    position.quantity -= request.quantity
    if position.quantity <= Decimal("0"):
        position.quantity = Decimal("0")
        position.avg_price = Decimal("0")
    position.save(update_fields=["quantity", "avg_price", "updated_at"])

    # Transaction記録（売却額）
    Transaction.objects.create(
        user_id=request.user_id,
        transaction_type=TransactionType.SELL,
        amount=sell_amount,
        balance_after=profile.balance,
        description=(
            f"売り: {asset.symbol} x{request.quantity} @ ¥{current_price:,.2f} "
            f"(損益: ¥{pnl:,.2f})"
        ),
        trade=trade,
    )

    logger.info(
        "売り注文実行: user=%d, symbol=%s, qty=%s, price=%s, pnl=%s",
        request.user_id, request.symbol, request.quantity, current_price, pnl,
    )

    return OrderResult(
        success=True,
        trade=trade,
        message=(
            f"{asset.symbol} を {request.quantity} 株 ¥{current_price:,.2f} で売却しました "
            f"(損益: ¥{pnl:,.2f})"
        ),
        executed_price=current_price,
        total_cost=sell_amount,
    )


def close_trade(trade_id: int, user_id: int) -> OrderResult:
    """
    オープン中の取引を現在価格で決済する。

    Args:
        trade_id: 決済する取引ID
        user_id: ユーザーID（権限チェック用）

    Returns:
        OrderResult

    Raises:
        TradingError: 取引が存在しない、権限なし、または既にクローズ済み
    """
    try:
        trade = Trade.objects.select_for_update().get(id=trade_id, user_id=user_id)
    except Trade.DoesNotExist:
        raise TradingError("指定された取引が見つかりません")

    if not trade.is_open:
        raise TradingError("この取引は既にクローズされています")

    # 売り注文として決済を実行
    return execute_order(
        OrderRequest(
            user_id=user_id,
            symbol=trade.asset.symbol,
            order_type=OrderType.SELL,
            quantity=trade.quantity,
        )
    )