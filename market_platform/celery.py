"""
Celeryアプリケーション設定。

Djangoプロジェクトと統合し、非同期タスク実行基盤を提供する。
タスクの自動検出はtasksモジュールから行う。
"""

import os

from celery import Celery

# Djangoの設定モジュールをCeleryに認識させる
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "market_platform.settings")

app = Celery("market_platform")

# Django settingsからCELERY_プレフィックスの設定を読み込む
app.config_from_object("django.conf:settings", namespace="CELERY")

# 登録済みアプリおよびtasksモジュールからタスクを自動検出
app.autodiscover_tasks(["tasks"])