"""
市場資産モデル。

株式・FXなどの取引可能資産を定義する。
asset_typeフィールドで資産種別を厳密に管理。
"""

from django.db import models


class AssetType(models.TextChoices):
    """資産種別の列挙型。新しい種別追加時はここに定義する。"""

    STOCK = "stock", "株式"
    FOREX = "forex", "外国為替"
    ETF = "etf", "ETF"
    CRYPTO = "crypto", "暗号資産"


class Asset(models.Model):
    """
    取引可能資産マスタ。

    Attributes:
        symbol: ティッカーシンボル（例: AAPL, EURUSD=X）
        name: 資産の表示名
        asset_type: 資産種別（AssetType列挙型）
        exchange: 取引所名（任意）
        is_active: 取引可能フラグ
        created_at: 登録日時
    """

    symbol = models.CharField(
        max_length=20,
        unique=True,
        db_index=True,
        verbose_name="シンボル",
        help_text="ティッカーシンボル（例: AAPL, EURUSD=X）",
    )
    name = models.CharField(
        max_length=200,
        verbose_name="資産名",
    )
    asset_type = models.CharField(
        max_length=10,
        choices=AssetType.choices,
        default=AssetType.STOCK,
        db_index=True,
        verbose_name="資産種別",
    )
    exchange = models.CharField(
        max_length=50,
        blank=True,
        default="",
        verbose_name="取引所",
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name="取引可能",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="登録日時",
    )

    class Meta:
        verbose_name = "資産"
        verbose_name_plural = "資産"
        ordering = ["symbol"]

    def __str__(self) -> str:
        return f"{self.symbol} ({self.get_asset_type_display()})"

    @property
    def is_forex(self) -> bool:
        """FXペアかどうかを判定する。"""
        return self.asset_type == AssetType.FOREX