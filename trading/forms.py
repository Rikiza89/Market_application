"""
取引フォーム。

注文作成時のバリデーションロジックをフォーム層で管理する。
SL/TPの論理的整合性チェックを含む。
"""

from decimal import Decimal

from django import forms

from trading.models import OrderType


class TradeForm(forms.Form):
    """
    注文フォーム。

    シンボル・注文種別・数量・SL/TPのバリデーションを行う。
    SL/TPは注文種別に応じた論理チェックを実施。
    """

    symbol = forms.CharField(
        max_length=20,
        label="シンボル",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "例: AAPL, EURUSD=X",
            "readonly": "readonly",
        }),
    )
    order_type = forms.ChoiceField(
        choices=OrderType.choices,
        label="注文種別",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    quantity = forms.DecimalField(
        max_digits=15,
        decimal_places=6,
        min_value=Decimal("0.000001"),
        label="数量",
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "placeholder": "数量",
            "step": "0.01",
            "min": "0.000001",
        }),
    )
    stop_loss = forms.DecimalField(
        max_digits=15,
        decimal_places=6,
        required=False,
        min_value=Decimal("0.000001"),
        label="ストップロス",
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "placeholder": "任意",
            "step": "0.01",
        }),
    )
    take_profit = forms.DecimalField(
        max_digits=15,
        decimal_places=6,
        required=False,
        min_value=Decimal("0.000001"),
        label="テイクプロフィット",
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "placeholder": "任意",
            "step": "0.01",
        }),
    )

    def clean(self) -> dict:
        """
        SL/TPの論理的整合性を検証する。

        買い注文: SLはエントリーより低く、TPはエントリーより高くあるべき
        売り注文: SLはエントリーより高く、TPはエントリーより低くあるべき
        （ただしエントリー価格は注文時に決定されるため、ここではSLとTPの関係のみチェック）
        """
        cleaned = super().clean()
        sl = cleaned.get("stop_loss")
        tp = cleaned.get("take_profit")

        if sl and tp:
            order_type = cleaned.get("order_type")
            if order_type == OrderType.BUY and sl >= tp:
                raise forms.ValidationError(
                    "買い注文: ストップロスはテイクプロフィットより低く設定してください"
                )
            elif order_type == OrderType.SELL and tp >= sl:
                raise forms.ValidationError(
                    "売り注文: テイクプロフィットはストップロスより低く設定してください"
                )

        return cleaned