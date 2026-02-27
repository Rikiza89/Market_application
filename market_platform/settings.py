"""
Market Platform Django設定モジュール。

環境変数により本番・開発環境を切り替え可能。
DB_ENGINE環境変数でSQLiteとPostgreSQLを選択する。
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# .envファイルから環境変数を読み込む
load_dotenv()

BASE_DIR: Path = Path(__file__).resolve().parent.parent

# --- セキュリティ設定 ---
SECRET_KEY: str = os.environ.get(
    "DJANGO_SECRET_KEY",
    "django-insecure-CHANGE-THIS-IN-PRODUCTION"
)
DEBUG: bool = os.environ.get("DJANGO_DEBUG", "True").lower() in ("true", "1", "yes")
ALLOWED_HOSTS: list[str] = os.environ.get(
    "DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1"
).split(",")

# --- アプリケーション定義 ---
INSTALLED_APPS: list[str] = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    # プロジェクトアプリ
    "users",
    "markets",
    "trading",
    "portfolio",
    "analysis",
    "strategy_backtesting",
    # サードパーティ
    "django_celery_results",
]

MIDDLEWARE: list[str] = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF: str = "market_platform.urls"

TEMPLATES: list[dict] = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION: str = "market_platform.wsgi.application"

# --- データベース設定 ---
# DB_ENGINE環境変数で切り替え: "sqlite" または "postgresql"
_db_engine: str = os.environ.get("DB_ENGINE", "sqlite").lower()

if _db_engine == "postgresql":
    DATABASES: dict = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ.get("DB_NAME", "market_platform"),
            "USER": os.environ.get("DB_USER", "postgres"),
            "PASSWORD": os.environ.get("DB_PASSWORD", ""),
            "HOST": os.environ.get("DB_HOST", "localhost"),
            "PORT": os.environ.get("DB_PORT", "5432"),
            "OPTIONS": {
                "connect_timeout": 5,
            },
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

# --- パスワードバリデーション ---
AUTH_PASSWORD_VALIDATORS: list[dict] = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- 国際化 ---
LANGUAGE_CODE: str = "ja"
TIME_ZONE: str = "Asia/Tokyo"
USE_I18N: bool = True
USE_TZ: bool = True

# --- 静的ファイル・メディア ---
STATIC_URL: str = "static/"
STATICFILES_DIRS: list[Path] = [BASE_DIR / "static"]
STATIC_ROOT: Path = BASE_DIR / "staticfiles"

MEDIA_URL: str = "media/"
MEDIA_ROOT: Path = BASE_DIR / "media"

# --- デフォルトPK ---
DEFAULT_AUTO_FIELD: str = "django.db.models.BigAutoField"

# --- 認証リダイレクト ---
LOGIN_URL: str = "/users/login/"
LOGIN_REDIRECT_URL: str = "/"
LOGOUT_REDIRECT_URL: str = "/users/login/"

# --- Celery設定 ---
CELERY_BROKER_URL: str = os.environ.get(
    "CELERY_BROKER_URL", "redis://localhost:6379/0"
)
CELERY_RESULT_BACKEND: str = os.environ.get(
    "CELERY_RESULT_BACKEND", "django-db"
)
CELERY_ACCEPT_CONTENT: list[str] = ["json"]
CELERY_TASK_SERIALIZER: str = "json"
CELERY_RESULT_SERIALIZER: str = "json"
CELERY_TIMEZONE: str = TIME_ZONE
# タスクの結果をDjangoDBに保存
CELERY_RESULT_EXTENDED: bool = True
# タスク実行のタイムアウト（秒）
CELERY_TASK_SOFT_TIME_LIMIT: int = 120
CELERY_TASK_TIME_LIMIT: int = 180

# --- Celery Beat スケジュール（定期タスク） ---
from celery.schedules import crontab  # noqa: E402

CELERY_BEAT_SCHEDULE: dict = {
    # 平日の市場時間中、5分ごとに価格を更新
    "update-watched-prices": {
        "task": "tasks.market_tasks.update_watched_asset_prices",
        "schedule": crontab(minute="*/5", hour="9-16", day_of_week="1-5"),
    },
}

# --- ペーパートレーディング設定 ---
DEFAULT_PAPER_BALANCE: int = int(
    os.environ.get("DEFAULT_PAPER_BALANCE", "10000000")
)

# --- ロギング設定 ---
_log_level: str = os.environ.get("LOG_LEVEL", "INFO")

LOGGING: dict = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "structured": {
            "format": "[{asctime}] {levelname} {name} {module}.{funcName}:{lineno} | {message}",
            "style": "{",
            "datefmt": "%Y-%m-%d %H:%M:%S",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "structured",
            "level": _log_level,
        },
        "file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": BASE_DIR / "logs" / "market_platform.log",
            "maxBytes": 10 * 1024 * 1024,  # 10MB
            "backupCount": 5,
            "formatter": "structured",
            "level": _log_level,
        },
    },
    "root": {
        "handlers": ["console", "file"],
        "level": _log_level,
    },
    "loggers": {
        "django": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
        "services": {
            "handlers": ["console", "file"],
            "level": "DEBUG" if DEBUG else "INFO",
            "propagate": False,
        },
    },
}

# ログディレクトリが存在しない場合は作成
(BASE_DIR / "logs").mkdir(exist_ok=True)