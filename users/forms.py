"""
ユーザー関連フォーム。

ユーザー登録・入出金フォームを定義する。
全バリデーションはフォーム層で実行し、ビュー層への責務漏洩を防ぐ。
"""

from decimal import Decimal, InvalidOperation

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User


class UserRegistrationForm(UserCreationForm):
    """
    ユーザー登録フォーム。

    Django標準のUserCreationFormを拡張し、メールアドレスを必須化。
    """

    email = forms.EmailField(
        required=True,
        label="メールアドレス",
        widget=forms.EmailInput(attrs={
            "class": "form-control",
            "placeholder": "email@example.com",
        }),
    )

    class Meta:
        model = User
        fields = ("username", "email", "password1", "password2")
        labels = {
            "username": "ユーザー名",
        }
        widgets = {
            "username": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "ユーザー名",
            }),
        }

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        # パスワードフィールドにBootstrapクラスを適用
        for field_name in ("password1", "password2"):
            self.fields[field_name].widget.attrs.update({
                "class": "form-control",
            })


class DepositWithdrawForm(forms.Form):
    """
    入出金フォーム。

    金額バリデーションをフォーム層で実施する。
    """

    ACTIONS = [
        ("deposit", "入金"),
        ("withdraw", "出金"),
    ]

    action = forms.ChoiceField(
        choices=ACTIONS,
        label="操作",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    amount = forms.DecimalField(
        max_digits=15,
        decimal_places=2,
        min_value=Decimal("1.00"),
        label="金額",
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "placeholder": "金額を入力",
            "step": "0.01",
            "min": "1",
        }),
    )