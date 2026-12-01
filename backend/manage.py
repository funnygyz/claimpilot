#!/usr/bin/env python
"""Django 命令行入口（工作台业务服务）。"""
import os
import sys


def main() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:  # pragma: no cover
        raise ImportError(
            "无法导入 Django，请确认已激活 backend/.venv 并执行 `uv sync`。"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
