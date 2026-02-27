"""
バックテストエンジンサービス。

backtesting.pyライブラリを使用して戦略のバックテストを実行する。
戦略はStrategyクラスを継承して定義し、結果を構造化データで返す。
"""

import logging
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Optional

import pandas as pd
from backtesting import Backtest, Strategy
from backtesting.lib import crossover

from services.market_data import get_ohlc_data, DataFetchError

logger = logging.getLogger(__name__)


class StrategyType(str, Enum):
    """利用可能なバックテスト戦略。"""
    SMA_CROSSOVER = "sma_crossover"
    RSI = "rsi"
    MACD_CROSSOVER = "macd_crossover"


# 戦略のUI表示名
STRATEGY_LABELS: dict[str, str] = {
    StrategyType.SMA_CROSSOVER: "SMAクロスオーバー",
    StrategyType.RSI: "RSI逆張り",
    StrategyType.MACD_CROSSOVER: "MACDクロスオーバー",
}


class BacktestError(Exception):
    """バックテスト実行時の例外。"""
    pass


@dataclass(frozen=True)
class TradeRecord:
    """
    バックテスト内の個別取引記録。

    Attributes:
        entry_date: エントリー日
        exit_date: イグジット日
        entry_price: エントリー価格
        exit_price: イグジット価格
        pnl: 損益
        pnl_pct: 損益率（%）
        direction: ロング/ショート
        duration: 保有期間（日数）
    """
    entry_date: str
    exit_date: str
    entry_price: float
    exit_price: float
    pnl: float
    pnl_pct: float
    direction: str
    duration: int


@dataclass
class BacktestResult:
    """
    バックテスト実行結果。

    Attributes:
        symbol: テスト対象シンボル
        strategy: 使用戦略名
        start_date: テスト開始日
        end_date: テスト終了日
        initial_capital: 初期資金
        final_equity: 最終エクイティ
        total_return_pct: トータルリターン（%）
        sharpe_ratio: シャープレシオ
        max_drawdown_pct: 最大ドローダウン（%）
        total_trades: 総取引数
        win_rate_pct: 勝率（%）
        profit_factor: プロフィットファクター
        trades: 個別取引リスト
        equity_curve: エクイティカーブデータ
    """
    symbol: str
    strategy: str
    start_date: str
    end_date: str
    initial_capital: float
    final_equity: float
    total_return_pct: float
    sharpe_ratio: float
    max_drawdown_pct: float
    total_trades: int
    win_rate_pct: float
    profit_factor: float
    trades: list[TradeRecord] = field(default_factory=list)
    equity_curve: list[dict] = field(default_factory=list)


# ===================================================================
# 戦略定義
# ===================================================================

def _sma(values: pd.Series, n: int) -> pd.Series:
    """SMA計算ヘルパー。backtesting.pyのindicator互換。"""
    return pd.Series(values).rolling(n).mean()


def _ema(values: pd.Series, n: int) -> pd.Series:
    """EMA計算ヘルパー。"""
    return pd.Series(values).ewm(span=n, adjust=False).mean()


def _rsi(values: pd.Series, n: int = 14) -> pd.Series:
    """RSI計算ヘルパー。"""
    delta = pd.Series(values).diff()
    gain = delta.where(delta > 0, 0.0).rolling(n).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(n).mean()
    rs = gain / loss.replace(0, float("nan"))
    return 100 - (100 / (1 + rs))


class SmaCrossoverStrategy(Strategy):
    """
    SMAクロスオーバー戦略。

    短期SMAが長期SMAを上抜けた時に買い、
    下抜けた時に売る。
    """
    fast_period = 10
    slow_period = 30

    def init(self) -> None:
        """指標の初期化。"""
        self.sma_fast = self.I(_sma, self.data.Close, self.fast_period)
        self.sma_slow = self.I(_sma, self.data.Close, self.slow_period)

    def next(self) -> None:
        """各バーでのロジック実行。"""
        if crossover(self.sma_fast, self.sma_slow):
            self.buy()
        elif crossover(self.sma_slow, self.sma_fast):
            self.sell()


class RsiStrategy(Strategy):
    """
    RSI逆張り戦略。

    RSIが売られ過ぎ水準を下回ったら買い、
    買われ過ぎ水準を上回ったら売る。
    """
    rsi_period = 14
    oversold = 30
    overbought = 70

    def init(self) -> None:
        """指標の初期化。"""
        self.rsi = self.I(_rsi, self.data.Close, self.rsi_period)

    def next(self) -> None:
        """各バーでのロジック実行。"""
        if self.rsi[-1] < self.oversold:
            self.buy()
        elif self.rsi[-1] > self.overbought:
            self.sell()


class MacdCrossoverStrategy(Strategy):
    """
    MACDクロスオーバー戦略。

    MACDラインがシグナルラインを上抜けた時に買い、
    下抜けた時に売る。
    """
    fast_period = 12
    slow_period = 26
    signal_period = 9

    def init(self) -> None:
        """指標の初期化。"""
        self.macd_line = self.I(
            lambda c: _ema(c, self.fast_period) - _ema(c, self.slow_period),
            self.data.Close,
        )
        self.signal_line = self.I(
            _ema, self.macd_line, self.signal_period,
        )

    def next(self) -> None:
        """各バーでのロジック実行。"""
        if crossover(self.macd_line, self.signal_line):
            self.buy()
        elif crossover(self.signal_line, self.macd_line):
            self.sell()


# 戦略名からクラスへのディスパッチマップ
_STRATEGY_MAP: dict[str, type[Strategy]] = {
    StrategyType.SMA_CROSSOVER: SmaCrossoverStrategy,
    StrategyType.RSI: RsiStrategy,
    StrategyType.MACD_CROSSOVER: MacdCrossoverStrategy,
}


# ===================================================================
# バックテスト実行
# ===================================================================

def run_backtest(
    symbol: str,
    strategy_name: str,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    initial_capital: float = 10_000_000.0,
    commission: float = 0.001,
) -> BacktestResult:
    """
    バックテストを実行する。

    Args:
        symbol: ティッカーシンボル
        strategy_name: 戦略名（StrategyType値）
        start_date: 開始日（YYYY-MM-DD形式、Noneの場合は全期間）
        end_date: 終了日（YYYY-MM-DD形式）
        initial_capital: 初期資金（デフォルト: 10,000,000円）
        commission: 手数料率（デフォルト: 0.1%）

    Returns:
        BacktestResult: バックテスト結果

    Raises:
        BacktestError: 戦略不明またはデータ不足
    """
    strategy_cls = _STRATEGY_MAP.get(strategy_name)
    if strategy_cls is None:
        raise BacktestError(
            f"不明な戦略: {strategy_name}。利用可能: {list(_STRATEGY_MAP.keys())}"
        )

    # OHLCデータ取得（バックテスト用に1Y以上推奨）
    try:
        df = get_ohlc_data(symbol, timeframe="5Y")
    except DataFetchError as e:
        raise BacktestError(f"データ取得失敗: {e}") from e

    # 日付範囲でフィルタリング
    if start_date:
        df = df[df.index >= pd.Timestamp(start_date)]
    if end_date:
        df = df[df.index <= pd.Timestamp(end_date)]

    if len(df) < 50:
        raise BacktestError(
            f"データ不足: {len(df)}行。バックテストには最低50行必要です"
        )

    # カラム名をキャピタライズ（backtesting.pyの要件）
    df_bt = df.rename(columns={
        "open": "Open",
        "high": "High",
        "low": "Low",
        "close": "Close",
        "volume": "Volume",
    })

    try:
        bt = Backtest(
            df_bt,
            strategy_cls,
            cash=initial_capital,
            commission=commission,
            exclusive_orders=True,
        )
        stats = bt.run()
    except Exception as e:
        logger.error("バックテスト実行エラー: %s", str(e))
        raise BacktestError(f"バックテスト実行失敗: {e}") from e

    # 結果を構造化データに変換
    result = _parse_stats(stats, symbol, strategy_name, initial_capital)

    logger.info(
        "バックテスト完了: symbol=%s, strategy=%s, return=%.2f%%",
        symbol, strategy_name, result.total_return_pct,
    )
    return result


def _parse_stats(
    stats: pd.Series,
    symbol: str,
    strategy_name: str,
    initial_capital: float,
) -> BacktestResult:
    """
    backtesting.pyの統計結果を構造化データに変換する。

    Args:
        stats: backtesting.pyの実行結果
        symbol: シンボル
        strategy_name: 戦略名
        initial_capital: 初期資金

    Returns:
        BacktestResult
    """
    # 個別取引の抽出
    trade_records: list[TradeRecord] = []
    trades_df = stats.get("_trades")
    if trades_df is not None and not trades_df.empty:
        for _, row in trades_df.iterrows():
            trade_records.append(
                TradeRecord(
                    entry_date=str(row.get("EntryTime", "")),
                    exit_date=str(row.get("ExitTime", "")),
                    entry_price=float(row.get("EntryPrice", 0)),
                    exit_price=float(row.get("ExitPrice", 0)),
                    pnl=float(row.get("PnL", 0)),
                    pnl_pct=float(row.get("ReturnPct", 0)),
                    direction="Long" if row.get("Size", 0) > 0 else "Short",
                    duration=int(row.get("Duration", pd.Timedelta(0)).days)
                    if isinstance(row.get("Duration"), pd.Timedelta) else 0,
                )
            )

    # エクイティカーブの抽出
    equity_curve: list[dict] = []
    equity_data = stats.get("_equity_curve")
    if equity_data is not None and not equity_data.empty:
        for dt, row in equity_data.iterrows():
            equity_curve.append({
                "date": str(dt),
                "equity": float(row.get("Equity", 0)),
            })

    # 安全な値取得（NaNをデフォルト値に変換）
    def _safe(val: object, default: float = 0.0) -> float:
        try:
            f = float(val)
            return default if pd.isna(f) else f
        except (TypeError, ValueError):
            return default

    return BacktestResult(
        symbol=symbol,
        strategy=strategy_name,
        start_date=str(stats.get("Start", "")),
        end_date=str(stats.get("End", "")),
        initial_capital=initial_capital,
        final_equity=_safe(stats.get("Equity Final [$]"), initial_capital),
        total_return_pct=_safe(stats.get("Return [%]")),
        sharpe_ratio=_safe(stats.get("Sharpe Ratio")),
        max_drawdown_pct=_safe(stats.get("Max. Drawdown [%]")),
        total_trades=int(_safe(stats.get("# Trades"))),
        win_rate_pct=_safe(stats.get("Win Rate [%]")),
        profit_factor=_safe(stats.get("Profit Factor"), 1.0),
        trades=trade_records,
        equity_curve=equity_curve,
    )