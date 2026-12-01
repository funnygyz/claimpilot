"""命令行跑判定链路：不启服务也能验证 编排。

用法（在 ai-service 下）：
    python scripts/run_graph.py --limit 3
    python scripts/run_graph.py --ticket-id 42 --durable true
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
try:  # Windows 控制台默认 GBK，避免打印葡语/中文时崩掉
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001
    pass

from app.deps import get_graph, get_context
from app.graph.build import summarize
from app.observability import Trace


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=3)
    ap.add_argument("--ticket-id", type=int)
    ap.add_argument("--durable", default="true")
    ap.add_argument("--type", default="damaged")
    ap.add_argument("--seller-fault", default="true")
    ap.add_argument("--message", help="覆盖买家留言（演示 LLM 抽取用）")
    ap.add_argument("--brief", action="store_true", help="只打印结论，不打印 trace")
    args = ap.parse_args()

    ctx = get_context()
    graph = get_graph()
    assume = {
        "type": args.type,
        "seller_fault": args.seller_fault.lower() in ("1", "true", "yes"),
        "is_durable": args.durable.lower() in ("1", "true", "yes"),
    }
    if args.message:
        assume = {"buyer_message": args.message}  # 让 LLM 自己抽，不预设 type

    ids = [args.ticket_id] if args.ticket_id else ctx.repo.pending_ticket_ids(args.limit)
    for tid in ids:
        trace = Trace(
            ticket_id=tid,
            path=ctx.settings.trace_log_path,
            enabled=ctx.settings.trace_enabled,
        )
        state = graph.invoke({"ticket_id": tid, "assume": assume, "trace": trace})
        out = summarize(state)
        record = trace.finish(
            status=(out.get("verdict") or {}).get("status"),
            route=out.get("route"),
            amount=(out.get("refund") or {}).get("amount"),
            errors=out.get("errors", []),
        )
        out["trace_id"] = record["trace_id"]
        if args.brief:
            v = out["verdict"] or {}
            tno = out.get("ticket_no") or f"id={out.get('ticket_id')}"
            complaint = out.get("complaint") or {}
            refund = out.get("refund") or {}
            print(f"{tno[:22]} | {v.get('status')} {v.get('liability')} "
                  f"| amount {refund.get('amount')} | route {out.get('route')} "
                  f"| complaint {complaint.get('type')}/{complaint.get('method')}")
            print(f"  reply: {(out.get('reply') or '')[:160]}")
        else:
            print(json.dumps(out, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
