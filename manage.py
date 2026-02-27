#!/usr/bin/env python
"""
Djangoコマンドラインユーティリティ。

管理コマンドの実行エントリーポイント。
"""

import os
import sys


def main() -> None:
    """管理コマンドを実行する。"""
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "market_platform.settings")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Djangoがインストールされていません。"
            "仮想環境を有効化し、requirements.txtをインストールしてください。"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()