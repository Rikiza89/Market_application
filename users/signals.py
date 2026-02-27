"""
ユーザーシグナルハンドラ。

User作成時にUserProfileを自動生成する。
初期残高はsettings.DEFAULT_PAPER_BALANCEから取得。
"""

from decimal import Decimal
from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.contrib.auth.models import User

from users.models import UserProfile


@receiver(post_save, sender=User)
def create_user_profile(
    sender: type,  # noqa: ARG001
    instance: User,
    created: bool,
    **kwargs: object,
) -> None:
    """
    Userモデル保存時にプロファイルを自動作成する。

    既存ユーザーの場合はプロファイルを保存のみ行う。
    初期残高はsettingsのDEFAULT_PAPER_BALANCEを使用。
    """
    if created:
        default_balance = Decimal(str(settings.DEFAULT_PAPER_BALANCE))
        UserProfile.objects.create(
            user=instance,
            balance=default_balance,
        )
    else:
        # プロファイルが存在する場合のみ保存
        if hasattr(instance, "profile"):
            instance.profile.save()