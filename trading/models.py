"""
取引モデル。

ペーパートレーディングの注文・取引履歴を管理する。
全金額はDecimalで厳密に計算し、浮動小数点誤差を排除する。
"""

from decimal import Decimal
from django.conf import settings
from django.db import models
from django.core.validators import MinValueValidator

from markets.models import Asset


class OrderType(models.TextChoices):
    """注文種別。"""
    BUY = "buy", "買い"
    SELL = "sell", "売り"


class TradeStatus(models.TextChoices):
    """取引ステータス。"""
    OPEN = "open", "オープン"
    CLOSED = "closed", "クローズ"
    CANCELLED = "cancelled", "キャンセル"


class Trade(models.Model):
    """
    個別取引レコード。

    ペーパートレーディングの売買注文を記録する。
    ストップロス・テイクプロフィットは任意設定。

    Attributes:
        user: 取引を行ったユーザー
        asset: 取引対象資産
        order_type: 買い/売り
        quantity: 数量
        price: 約定価格
        stop_loss: ストップロス価格（任意）
        take_profit: テイクプロフィット価格（任意）
        close_price: 決済価格（クローズ時に設定）
        status: 取引ステータス
        pnl: 実現損益（クローズ時に計算）
        created_at: 注文日時
        closed_at: 決済日時
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="trades",
        verbose_name="ユーザー",
    )
    asset = models.ForeignKey(
        Asset,
        on_delete=models.PROTECT,
        related_name="trades",
        verbose_name="資産",
    )
    order_type = models.CharField(
        max_length=4,
        choices=OrderType.choices,
        verbose_name="注文種別",
    )
    quantity = models.DecimalField(
        max_digits=15,
        decimal_places=6,
        validators=[MinValueValidator(Decimal("0.000001"))],
        verbose_name="数量",
    )
    price = models.DecimalField(
        max_digits=15,
        decimal_places=6,
        validators=[MinValueValidator(Decimal("0.000001"))],
        verbose_name="約定価格",
    )
    stop_loss = models.DecimalField(
        max_digits=15,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.000001"))],
        verbose_name="ストップロス",
    )
    take_profit = models.DecimalField(
        max_digits=15,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.000001"))],
        verbose_name="テイクプロフィット",
    )
    close_price = models.DecimalField(
        max_digits=15,
        decimal_places=6,
        null=True,
        blank=True,
        verbose_name="決済価格",
    )
    status = models.CharField(
        max_length=10,
        choices=TradeStatus.choices,
        default=TradeStatus.OPEN,
        db_index=True,
        verbose_name="ステータス",
    )
    pnl = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name="実現損益",
        help_text="クローズ時に計算される実現損益",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="注文日時",
    )
    closed_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="決済日時",
    )

    class Meta:
        verbose_name = "取引"
        verbose_name_plural = "取引"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "status"]),
            models.Index(fields=["asset", "status"]),
        ]

    def __str__(self) -> str:
        return (
            f"{self.get_order_type_display()} {self.asset.symbol} "
            f"x{self.quantity} @ {self.price}"
        )

    @property
    def total_cost(self) -> Decimal:
        """取引総額を返す。"""
        return self.quantity * self.price

    @property
    def is_open(self) -> bool:
        """オープン中の取引かどうか。"""
        return self.status == TradeStatus.OPEN

    @property
    def is_buy(self) -> bool:
        """買い注文かどうか。"""
        return self.order_type == OrderType.BUY

    def calculate_pnl(self, current_price: Decimal) -> Decimal:
        """
        指定価格での損益を計算する。

        Args:
            current_price: 現在価格または決済価格

        Returns:
            損益額（買いの場合: (現在価格 - 約定価格) * 数量）
        """
        if self.is_buy:
            return (current_price - self.price) * self.quantity
        else:
            # 売りポジションは価格下落で利益
            return (self.price - current_price) * self.quantity