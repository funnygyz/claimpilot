"""导入带来源的规则 JSON（source_url 必须非空）。

用法：
    python manage.py import_rules --file apps/rules/datasets/shopee_br_2024-06-18.json
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.rules.models import Rule

REQUIRED = ("rule_id", "version", "platform", "country", "title", "text", "effect", "source_url")
VALID_EFFECTS = {c[0] for c in Rule.Effect.choices}


def _date(value: str | None):
    if not value:
        return None
    return date.fromisoformat(value)


class Command(BaseCommand):
    help = "从 JSON 导入有来源的规则（强制 source_url）"

    def add_arguments(self, parser):
        parser.add_argument("--file", required=True, help="规则 JSON 路径")
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument(
            "--placeholder",
            action="store_true",
            help="把导入的规则标为占位（默认 False）",
        )

    def handle(self, *args, **opts):
        path = Path(opts["file"])
        if not path.exists():
            raise CommandError(f"找不到文件：{path}")

        items = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(items, list) or not items:
            raise CommandError("文件内容应为非空 JSON 数组")

        # 条件与优先级放在同名 sidecar 文件里（<dataset>.conditions.json），保持文本与逻辑分离
        cond_path = path.with_name(path.stem + ".conditions.json")
        conditions: dict[str, dict] = {}
        if cond_path.exists():
            conditions = json.loads(cond_path.read_text(encoding="utf-8"))
            if not isinstance(conditions, dict):
                raise CommandError("conditions 文件应为 {rule_id: {...}} 的对象")
            unknown_ids = set(conditions) - {x.get("rule_id") for x in items}
            if unknown_ids:
                raise CommandError(f"conditions 里有规则不存在：{sorted(unknown_ids)}")

        errors: list[str] = []
        for i, item in enumerate(items):
            missing = [k for k in REQUIRED if not str(item.get(k) or "").strip()]
            if missing:
                errors.append(f"#{i} 缺少字段 {missing}")
                continue
            if item["effect"] not in VALID_EFFECTS:
                errors.append(f"#{i} {item['rule_id']} effect 非法：{item['effect']}")
            if not opts["placeholder"] and not str(item["source_url"]).startswith("http"):
                errors.append(f"#{i} {item['rule_id']} source_url 不是 http 链接")
        if errors:
            raise CommandError("校验失败：\n  " + "\n  ".join(errors))

        created = updated = 0
        for item in items:
            if opts["dry_run"]:
                created += 1
                continue
            extra = conditions.get(item["rule_id"], {})
            condition = extra.get("condition") or {}
            if not isinstance(condition, dict):
                raise CommandError(f"{item['rule_id']} 的 condition 必须是对象")
            _, is_new = Rule.objects.update_or_create(
                rule_id=item["rule_id"],
                version=item["version"],
                defaults={
                    "platform": item["platform"],
                    "country": item["country"],
                    "category": item.get("category") or "",
                    "title": item["title"][:200],
                    "text": item["text"],
                    "effect": item["effect"],
                    "status": item.get("status") or Rule.Status.ACTIVE,
                    "effective_from": _date(item.get("effective_from")),
                    "effective_to": _date(item.get("effective_to")),
                    "source_url": item["source_url"][:200],
                    "is_placeholder": bool(opts["placeholder"]),
                    "condition": condition,
                    "priority": int(extra.get("priority", 100)),
                    "action": str(extra.get("action") or "")[:64],
                    "kind": str(extra.get("kind") or "judge")[:16],
                    "grants_refund": bool(extra.get("grants_refund", True)),
                    "critical": bool(extra.get("critical", False)),
                    "blocks_refund": bool(extra.get("blocks_refund", False)),
                },
            )
            created += int(is_new)
            updated += int(not is_new)

        mode = "（dry-run）" if opts["dry_run"] else ""
        self.stdout.write(
            self.style.SUCCESS(
                f"导入完成{mode}：新增 {created}，更新 {updated}，共 {len(items)} 条；"
                f"placeholder={bool(opts['placeholder'])}"
            )
        )
