"""检索评测：20 条中文 query，对比 dense / sparse / hybrid / hybrid+rerank。

指标：
- Recall@K：期望规则是否出现在前 K 条；
- MRR：第一条命中规则的排名倒数均值（越接近 1 越好）。

用法（在 ai-service 下）：
    python scripts/eval_recall.py --top-k 5
    python scripts/eval_recall.py --top-k 5 --out ../docs/检索评测.md
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
from datetime import datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.config import get_settings
from app.retrieval.embedder import EmbeddingService
from app.retrieval.reranker import build_reranker
from app.retrieval.retriever import HybridRetriever
from app.retrieval.schema import connect

EVAL_FILE = pathlib.Path(__file__).resolve().parents[1] / "evals" / "queries.json"

MODES = [
    ("dense", "dense", False),
    ("sparse", "sparse", False),
    ("hybrid", "hybrid", False),
    ("hybrid+rerank", "hybrid", True),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--top-k", type=int, default=5)
    ap.add_argument("--platform", default="shopee")
    ap.add_argument("--country", default="BR")
    ap.add_argument("--out", help="把结果写成 markdown")
    args = ap.parse_args()

    cases = json.loads(EVAL_FILE.read_text(encoding="utf-8"))
    s = get_settings()
    client = connect(s.milvus_uri, s.milvus_token)
    service = EmbeddingService(settings=s)
    reranker = build_reranker(s)
    retriever = HybridRetriever(client, s.milvus_collection, service, reranker)

    detail: dict[str, list[dict]] = {label: [] for label, _, _ in MODES}
    for case in cases:
        for label, mode, rr in MODES:
            rows = retriever.search(
                case["query"],
                top_k=args.top_k,
                mode=mode,
                rerank=rr,
                platform=args.platform,
                country=args.country,
            )
            ids = [r["rule_id"] for r in rows]
            rank = next((i + 1 for i, rid in enumerate(ids) if rid in case["expected"]), None)
            detail[label].append(
                {"query": case["query"], "expected": case["expected"], "rank": rank, "top": ids[:3]}
            )

    lines: list[str] = []
    stats = client.get_collection_stats(s.milvus_collection)
    row_count = stats.get("row_count")
    probe = client.query(
        collection_name=s.milvus_collection,
        filter="",
        output_fields=["rule_id"],
        limit=1000,
    )
    rule_count = len({r["rule_id"] for r in probe})
    lines.append("# 检索评测\n")
    lines.append(f"- 语料：`{s.milvus_collection}`（{rule_count} 条真实规则 / {row_count} chunk）")
    lines.append(f"- 向量：`{s.embedding_model}`（{s.embedding_dim} 维，COSINE）")
    lines.append(f"- 精排：`{s.rerank_model}`")
    lines.append(f"- 评测集：{len(cases)} 条中文 query（`ai-service/evals/queries.json`）")
    lines.append(f"- 指标：Recall@{args.top_k} / MRR\n")

    lines.append("| 模式 | 命中数 | " + f"Recall@{args.top_k} | MRR |")
    lines.append("|---|---|---|---|")
    summary = {}
    for label, _, _ in MODES:
        rows = detail[label]
        hits = sum(1 for r in rows if r["rank"])
        mrr = sum((1.0 / r["rank"]) if r["rank"] else 0.0 for r in rows) / len(rows)
        summary[label] = (hits, hits / len(rows), mrr)
        lines.append(f"| {label} | {hits}/{len(rows)} | {hits / len(rows):.3f} | {mrr:.3f} |")

    lines.append("\n## 未命中明细\n")
    for label, _, _ in MODES:
        misses = [r for r in detail[label] if not r["rank"]]
        lines.append(f"### {label}（{len(misses)} 条未命中）")
        if not misses:
            lines.append("- 全部命中")
        else:
            for m in misses:
                lines.append(f"- `{m['query']}` → 期望 `{m['expected'][0]}`，实际 top3：{m['top']}")
        lines.append("")

    report = "\n".join(lines)
    print(report)
    if args.out:
        pathlib.Path(args.out).write_text(report, encoding="utf-8")
        print(f"\n已写入 {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
