"""
ユーザープロファイルモデル。

Django組み込みUserモデルを拡張し、ペーパートレーディング用の
残高管理機能を提供する。残高操作はDecimalで厳密に管理。
"""

from decimal import Decimal
from django.conf import settings
from django.db import models
from django.core.validators import MinValueValidator


class UserProfile(models.Model):
    """
    ユーザープロファイル。

    Attributes:
        user: Django Userとの1対1リレーション
        balance: ペーパートレーディング用残高（円）
        created_at: プロファイル作成日時
        updated_at: 最終更新日時
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
        verbose_name="ユーザー",
    )
    balance = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        default=Decimal("10000000.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        verbose_name="残高",
        help_text="ペーパートレーディング用残高（円）",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="作成日時")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新日時")

    class Meta:
        verbose_name = "ユーザープロファイル"
        verbose_name_plural = "ユーザープロファイル"

    def __str__(self) -> str:
        return f"{self.user.username} (残高: ¥{self.balance:,.2f})"

    def has_sufficient_balance(self, amount: Decimal) -> bool:
        """
        指定金額の取引が可能かチェックする。

        Args:
            amount: 必要金額

        Returns:
            残高が十分であればTrue

        Raises:
            ValueError: amountが負の場合
        """
        if amount < Decimal("0"):
            raise ValueError("金額は正の値でなければなりません")
        return self.balance >= amount

    def deposit(self, amount: Decimal) -> None:
        """
        残高に入金する。

        Args:
            amount: 入金額（正の値）

        Raises:
            ValueError: amountが0以下の場合
        """
        if amount <= Decimal("0"):
            raise ValueError("入金額は正の値でなければなりません")
        self.balance += amount
        self.save(update_fields=["balance", "updated_at"])

    def withdraw(self, amount: Decimal) -> None:
        """
        残高から出金する。

        Args:
            amount: 出金額（正の値）

        Raises:
            ValueError: amountが0以下または残高不足の場合
        """
        if amount <= Decimal("0"):
            raise ValueError("出金額は正の値でなければなりません")
        if not self.has_sufficient_balance(amount):
            raise ValueError(
                f"残高不足: 現在残高 ¥{self.balance:,.2f}, 必要額 ¥{amount:,.2f}"
            )
        self.balance -= amount
        self.save(update_fields=["balance", "updated_at"])