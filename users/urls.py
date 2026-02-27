"""
ユーザーURLルーティング。

認証関連とダッシュボードのURLパターンを定義。
名前空間 'users' で他アプリから参照可能。
"""

from django.urls import path
from users.views import (
    DashboardView,
    UserRegistrationView,
    CustomLoginView,
    CustomLogoutView,
    ProfileView,
)

app_name = "users"

urlpatterns: list = [
    path("", DashboardView.as_view(), name="dashboard"),
    path("register/", UserRegistrationView.as_view(), name="register"),
    path("login/", CustomLoginView.as_view(), name="login"),
    path("logout/", CustomLogoutView.as_view(), name="logout"),
    path("profile/", ProfileView.as_view(), name="profile"),
]