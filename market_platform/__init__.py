"""
Market Platformパッケージ初期化。

Djangoの起動時にCeleryアプリを読み込み、
@shared_taskデコレータが正しく動作するようにする。
"""

from market_platform.celery import app as celery_app

__all__: list[str] = ["celery_app"]