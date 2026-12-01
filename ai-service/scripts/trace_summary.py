"""汇总 trace：看判定耗时、瓶颈节点、状态分布。

用法（在 ai-service 下）：
    python scripts/trace_summary.py
    python scripts/trace_summary.py --limit 200
"""
from __future__ import annotations

import argparse
import json
import pathlib
import statistics
import sys
from collections import Counter, defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

from app.config import get_settings


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, int(round((len(ordered) - 1) * p)))
    return ordered[idx]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--path", default=None)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    path = pathlib.Path(args.path or get_settings().trace_log_path)
    if not path.exists():
        print(f"没有 trace 文件：{path}（先跑几次判定）")
        return 1

    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if args.limit:
        lines = lines[-args.limit :]
    records = [json.loads(ln) for ln in lines]

    totals = [r.get("total_ms", 0) for r in records]
    span_values: dict[str, list[float]] = defaultdict(list)
    for r in records:
        for name, ms in (r.get("spans") or {}).items():
            span_values[name].append(ms)

    print(f"文件：{path}")
    print(f"记录：{len(records)} 条")
    print(f"耗时：p50={percentile(totals, 0.5):.0f}ms  p95={percentile(totals, 0.95):.0f}ms  max={max(totals):.0f}ms")
    print("状态分布：" + str(dict(Counter(r.get("status") for r in records))))
    print("分流分布：" + str(dict(Counter(r.get("route") for r in records))))
    print("\n节点平均耗时（ms）：")
    for name, values in sorted(span_values.items(), key=lambda kv: -statistics.mean(kv[1])):
        print(f"  {name:<16} avg={statistics.mean(values):8.1f}  p95={percentile(values, 0.95):8.1f}  n={len(values)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
