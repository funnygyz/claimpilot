"""判定质量评测：用固定事实集跑规则引擎，对比期望结论。

为什么不用 LLM 生成用例：判定是确定性的，评测也应该确定性。
本脚本不调用任何模型、不连 Milvus，只依赖规则（DB 或数据集文件），因此可进 CI。

用法（在 ai-service 下）：
    python scripts/eval_judgment.py                     # 从 PG 读规则
    python scripts/eval_judgment.py --source file       # 从数据集文件读，CI 用
    python scripts/eval_judgment.py --min-accuracy 0.9 --out ../docs/判定评测.md
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

try:  # Windows 控制台默认 GBK，避免输出 ✅/❌ 时崩掉
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

from app.config import get_settings
from app.engine.verdict import RuleSpec, judge

ROOT = pathlib.Path(__file__).resolve().parents[2]
CASES = pathlib.Path(__file__).resolve().parents[1] / "evals" / "judgment_cases.json"
DATASET = ROOT / "backend" / "apps" / "rules" / "datasets" / "shopee_br_2024-06-18.json"


def load_rules_from_file(dataset: pathlib.Path = DATASET) -> list[RuleSpec]:
    items = json.loads(dataset.read_text(encoding="utf-8"))
    conditions = json.loads(
        dataset.with_name(dataset.stem + ".conditions.json").read_text(encoding="utf-8")
    )
    rules: list[RuleSpec] = []
    for item in items:
        extra = conditions.get(item["rule_id"], {})
        rules.append(
            RuleSpec(
                rule_id=item["rule_id"],
                version=item["version"],
                title=item["title"],
                effect=item["effect"],
                condition=extra.get("condition") or {},
                priority=int(extra.get("priority", 100)),
                action=extra.get("action") or "",
                category=item.get("category") or "",
                source_url=item.get("source_url") or "",
                kind=extra.get("kind") or "judge",
                grants_refund=bool(extra.get("grants_refund", True)),
                critical=bool(extra.get("critical", False)),
                blocks_refund=bool(extra.get("blocks_refund", False)),
            )
        )
    return rules


def load_rules_from_db() -> list[RuleSpec]:
    from app.repo import PgRepo

    return PgRepo(get_settings().database_url).load_rules()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=["db", "file"], default="db")
    ap.add_argument("--min-accuracy", type=float, default=0.9)
    ap.add_argument("--out", help="写 markdown 报告")
    args = ap.parse_args()

    rules = load_rules_from_file() if args.source == "file" else load_rules_from_db()
    cases = json.loads(CASES.read_text(encoding="utf-8"))

    rows, failed = [], []
    for case in cases:
        facts = dict(case["facts"])
        # 类目例外是可选事实：没写就按"无例外"处理，避免所有用例都要带这个键
        facts.setdefault("category.blocked_types", [])
        verdict = judge(facts, rules)
        exp = case["expected"]
        status_ok = verdict.status == exp["status"]
        liability_ok = verdict.liability == exp.get("liability", verdict.liability)
        basis_ok = all(b in verdict.refund_basis for b in exp.get("basis_contains", []))
        ok = status_ok and liability_ok and basis_ok
        rows.append((case, verdict, ok, status_ok, liability_ok, basis_ok))
        if not ok and not case.get("known_gap"):
            failed.append(case["id"])

    gated = [r for r in rows if not r[0].get("known_gap")]
    passed = sum(1 for r in gated if r[2])
    accuracy = passed / len(gated) if gated else 0.0

    lines = [
        "# 判定质量评测",
        "",
        f"- 规则来源：{args.source}（{len(rules)} 条）",
        f"- 用例：{len(rows)} 条，其中已知缺口 {len(rows) - len(gated)} 条（不计入门禁）",
        f"- 通过：{passed}/{len(gated)}，准确率 {accuracy:.1%}",
        f"- 门槛：{args.min_accuracy:.0%}",
        "",
        "| 用例 | 期望 | 实际 | 结果 |",
        "|---|---|---|---|",
    ]
    for case, verdict, ok, *_ in rows:
        exp = case["expected"]
        mark = "✅" if ok else ("⚠️ 已知缺口" if case.get("known_gap") else "❌")
        lines.append(
            f"| {case['id']} | {exp['status']}/{exp.get('liability', '-')} | "
            f"{verdict.status}/{verdict.liability} | {mark} |"
        )

    gaps = [r[0] for r in rows if r[0].get("known_gap")]
    if gaps:
        lines += ["", "## 已知缺口", ""]
        for case in gaps:
            lines.append(f"- `{case['id']}`：{case['known_gap']}")

    report = "\n".join(lines) + "\n"
    print(report)
    if args.out:
        pathlib.Path(args.out).write_text(report, encoding="utf-8")
        print(f"已写入 {args.out}")

    if failed:
        print("失败用例：" + ", ".join(failed), file=sys.stderr)
    ok_gate = accuracy >= args.min_accuracy
    print(f"门禁：{'PASS' if ok_gate else 'FAIL'}（{accuracy:.1%} vs {args.min_accuracy:.0%}）")
    return 0 if ok_gate else 1


if __name__ == "__main__":
    sys.exit(main())
