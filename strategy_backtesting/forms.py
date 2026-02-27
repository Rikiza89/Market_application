"""
バックテストフォーム。

戦略選択・パラメータ入力のバリデーションをフォーム層で管理する。
日付範囲の論理チェックを含む。
"""

from datetime import date

from django import forms

from services.backtest_engine import StrategyType, STRATEGY_LABELS


class BacktestForm(forms.Form):
    """
    バックテスト実行フォーム。

    シンボル・戦略・日付範囲・初期資金を指定する。
    日付バリデーションで未来日や開始>終了を防止。
    """

    symbol = forms.CharField(
        max_length=20,
        label="シンボル",
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "例: AAPL, MSFT, EURUSD=X",
        }),
    )
    strategy = forms.ChoiceField(
        choices=[(s.value, STRATEGY_LABELS[s]) for s in StrategyType],
        label="戦略",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    start_date = forms.DateField(
        required=False,
        label="開始日",
        widget=forms.DateInput(attrs={
            "class": "form-control",
            "type": "date",
        }),
    )
    end_date = forms.DateField(
        required=False,
        label="終了日",
        widget=forms.DateInput(attrs={
            "class": "form-control",
            "type": "date",
        }),
    )
    initial_capital = forms.FloatField(
        initial=10_000_000,
        min_value=10_000,
        label="初期資金",
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "step": "10000",
        }),
    )

    def clean(self) -> dict:
        """日付範囲の論理バリデーション。"""
        cleaned = super().clean()
        start = cleaned.get("start_date")
        end = cleaned.get("end_date")

        if start and end and start >= end:
            raise forms.ValidationError("開始日は終了日より前に設定してください")

        if start and start > date.today():
            raise forms.ValidationError("開始日に未来日は指定できません")

        return cleaned