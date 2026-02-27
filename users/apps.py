"""usersアプリケーション設定。"""

from django.apps import AppConfig


class UsersConfig(AppConfig):
    """usersアプリ設定。シグナルの自動登録を行う。"""

    default_auto_field = "django.db.models.BigAutoField"
    name = "users"
    verbose_name = "ユーザー管理"

    def ready(self) -> None:
        """アプリ起動時にシグナルモジュールをインポートする。"""
        import users.signals  # noqa: F401