"""
WSGI設定。

Django開発サーバーおよび本番WSGIサーバー用のエントリーポイント。
"""

import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "market_platform.settings")
application = get_wsgi_application()