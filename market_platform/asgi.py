"""
ASGI設定。

非同期対応サーバー用のエントリーポイント。
"""

import os
from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "market_platform.settings")
application = get_asgi_application()