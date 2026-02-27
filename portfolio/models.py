"""
ポートフォリオ・トランザクションモデル。

ユーザーの保有資産と入出金・取引履歴を管理する。
Portfolioは資産別の集約ポジション、Transactionは全資金移動の監査証跡。
"""

from decimal import Decimal
from django.conf import settings
from django.db import models
from django.core.validators import MinValueValidator

from markets.models import Asset


class Portfolio(models.Model):
    """
    ユーザー保有ポジション（資産別集約）。

    同一資産の複数回購入は平均取得価格に集約される。
    数量が0になった場合はレコードを削除せず保持する。

    Attributes:
        user: ポジション保有ユーザー
        asset: 保有資産
        quantity: 保有数量（0以上）
        avg_price: 平均取得価格
        updated_at: 最終更新日時
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="portfolio_positions",
        verbose_name="ユーザー",
    )
    asset = models.ForeignKey(
        Asset,
        on_delete=models.PROTECT,
        related_name="portfolio_positions",
        verbose_name="資産",
    )
    quantity = models.DecimalField(
        max_digits=15,
        decimal_places=6,
        default=Decimal("0"),
        validators=[MinValueValidator(Decimal("0"))],
        verbose_name="保有数量",
    )
    avg_price = models.DecimalField(
        max_digits=15,
        decimal_places=6,
        default=Decimal("0"),
        validators=[MinValueValidator(Decimal("0"))],
        verbose_name="平均取得価格",
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="更新日時",
    )

    class Meta:
        verbose_name = "ポートフォリオ"
        verbose_name_plural = "ポートフォリオ"
        # 同一ユーザー・資産の組み合わせは一意
        unique_together = ("user", "asset")
        ordering = ["asset__symbol"]

    def __str__(self) -> str:
        return f"{self.user.username}: {self.asset.symbol} x{self.quantity}"

    @property
    def total_cost_basis(self) -> Decimal:
        """取得原価合計を返す。"""
        return self.quantity * self.avg_price

    def unrealized_pnl(self, current_price: Decimal) -> Decimal:
        """
        含み損益を計算する。

        Args:
            current_price: 現在の市場価格

        Returns:
            含み損益額
        """
        if self.quantity <= Decimal("0"):
            return Decimal("0")
        return (current_price - self.avg_price) * self.quantity

    @property
    def has_position(self) -> bool:
        """有効なポジションを保有しているかどうか。"""
        return self.quantity > Decimal("0")


class TransactionType(models.TextChoices):
    """トランザクション種別。"""
    DEPOSIT = "deposit", "入金"
    WITHDRAW = "withdraw", "出金"
    BUY = "buy", "購入"
    SELL = "sell", "売却"
    PNL = "pnl", "損益確定"


class Transaction(models.Model):
    """
    資金移動の監査証跡。

    全ての残高変動を記録する。入金・出金・売買・損益確定を
    統一的に管理し、資金の流れを完全に追跡可能にする。

    Attributes:
        user: トランザクション実行ユーザー
        transaction_type: トランザクション種別
        amount: 金額（正の値: 増加、負の値: 減少）
        balance_after: トランザクション後の残高
        description: 取引内容の説明
        trade: 関連する取引（任意）
        created_at: トランザクション日時
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="transactions",
        verbose_name="ユーザー",
    )
    transaction_type = models.CharField(
        max_length=10,
        choices=TransactionType.choices,
        db_index=True,
        verbose_name="種別",
    )
    amount = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        verbose_name="金額",
        help_text="正: 増加、負: 減少",
    )
    balance_after = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        verbose_name="残高（後）",
    )
    description = models.CharField(
        max_length=500,
        default="",
        verbose_name="説明",
    )
    trade = models.ForeignKey(
        "trading.Trade",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="transactions",
        verbose_name="関連取引",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        verbose_name="日時",
    )

    class Meta:
        verbose_name = "トランザクション"
        verbose_name_plural = "トランザクション"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        sign = "+" if self.amount >= 0 else ""
        return (
            f"{self.user.username} | {self.get_transaction_type_display()} | "
            f"{sign}¥{self.amount:,.2f}"
        )