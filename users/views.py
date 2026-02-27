"""
ユーザービュー。

認証・プロファイル・入出金・ダッシュボード画面を提供する。
ビジネスロジックはサービス層に委譲し、ビューはリクエスト処理のみ担当。
"""

import logging
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView, LogoutView
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, TemplateView

from portfolio.models import Portfolio, Transaction, TransactionType
from trading.models import Trade, TradeStatus
from users.forms import UserRegistrationForm, DepositWithdrawForm
from services.market_data import get_current_price, DataFetchError

logger = logging.getLogger(__name__)


class DashboardView(LoginRequiredMixin, TemplateView):
    """
    ダッシュボード画面。

    ポートフォリオサマリー、直近取引、残高情報を表示する。
    """

    template_name = "dashboard.html"

    def get_context_data(self, **kwargs: object) -> dict:
        ctx = super().get_context_data(**kwargs)
        user = self.request.user
        profile = user.profile

        # オープンポジション取得
        positions = Portfolio.objects.filter(
            user=user, quantity__gt=Decimal("0")
        ).select_related("asset")

        # 含み損益計算（価格取得失敗時はスキップ）
        position_data: list[dict] = []
        total_unrealized_pnl = Decimal("0")
        total_position_value = Decimal("0")

        for pos in positions:
            try:
                current_price = get_current_price(pos.asset.symbol)
                unrealized = pos.unrealized_pnl(current_price)
                market_value = pos.quantity * current_price
            except DataFetchError:
                current_price = pos.avg_price
                unrealized = Decimal("0")
                market_value = pos.total_cost_basis

            total_unrealized_pnl += unrealized
            total_position_value += market_value

            position_data.append({
                "position": pos,
                "current_price": current_price,
                "unrealized_pnl": unrealized,
                "market_value": market_value,
            })

        # 直近取引
        recent_trades = Trade.objects.filter(
            user=user
        ).select_related("asset").order_by("-created_at")[:10]

        # 総資産 = 現金残高 + ポジション時価総額
        total_equity = profile.balance + total_position_value

        # 実現損益合計
        from django.db.models import Sum
        realized_pnl = Trade.objects.filter(
            user=user, status=TradeStatus.CLOSED, pnl__isnull=False
        ).aggregate(total=Sum("pnl"))["total"] or Decimal("0")

        ctx.update({
            "profile": profile,
            "positions": position_data,
            "recent_trades": recent_trades,
            "total_equity": total_equity,
            "total_unrealized_pnl": total_unrealized_pnl,
            "total_position_value": total_position_value,
            "realized_pnl": realized_pnl,
        })
        return ctx


class UserRegistrationView(CreateView):
    """ユーザー登録ビュー。登録後に自動ログインしダッシュボードへ遷移。"""

    form_class = UserRegistrationForm
    template_name = "registration/register.html"
    success_url = reverse_lazy("users:dashboard")

    def form_valid(self, form: UserRegistrationForm):
        response = super().form_valid(form)
        login(self.request, self.object)
        messages.success(self.request, "アカウントが作成されました。ようこそ！")
        return response


class CustomLoginView(LoginView):
    """カスタムログインビュー。Bootstrap対応テンプレートを使用。"""

    template_name = "registration/login.html"
    redirect_authenticated_user = True


class CustomLogoutView(LogoutView):
    """ログアウトビュー。"""

    next_page = reverse_lazy("users:login")


class ProfileView(LoginRequiredMixin, View):
    """
    プロファイル・入出金ビュー。

    GETでプロファイル表示、POSTで入出金処理を実行する。
    """

    template_name = "users/profile.html"

    def get(self, request) -> render:
        profile = request.user.profile
        form = DepositWithdrawForm()
        transactions = Transaction.objects.filter(
            user=request.user
        ).order_by("-created_at")[:20]

        return render(request, self.template_name, {
            "profile": profile,
            "form": form,
            "transactions": transactions,
        })

    def post(self, request) -> redirect:
        form = DepositWithdrawForm(request.POST)
        profile = request.user.profile

        if not form.is_valid():
            transactions = Transaction.objects.filter(
                user=request.user
            ).order_by("-created_at")[:20]
            return render(request, self.template_name, {
                "profile": profile,
                "form": form,
                "transactions": transactions,
            })

        action = form.cleaned_data["action"]
        amount = form.cleaned_data["amount"]

        try:
            if action == "deposit":
                profile.deposit(amount)
                tx_type = TransactionType.DEPOSIT
                msg = f"¥{amount:,.2f} を入金しました"
            else:
                profile.withdraw(amount)
                tx_type = TransactionType.WITHDRAW
                msg = f"¥{amount:,.2f} を出金しました"

            # トランザクション記録
            Transaction.objects.create(
                user=request.user,
                transaction_type=tx_type,
                amount=amount if action == "deposit" else -amount,
                balance_after=profile.balance,
                description=msg,
            )
            messages.success(request, msg)

        except ValueError as e:
            messages.error(request, str(e))

        return redirect("users:profile")