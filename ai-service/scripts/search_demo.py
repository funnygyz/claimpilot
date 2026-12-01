"""检索小工具：单模式查询，或一次对比三种模式（+ 精排）。

用法（在 ai-service 下）：
    python scripts/search_demo.py "商品破损 运费谁承担"
    python scripts/search_demo.py "48小时发货" --mode sparse
    python scripts/search_demo.py "买家收到货60天后说商品坏了" --compare
"""
from __future__ import annotations

import argparse
import pathlib
import sys
from datetime import date

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.config import get_settings
from app.retrieval.embedder import EmbeddingService
from app.retrieval.reranker import build_reranker
from app.retrieval.retriever import HybridRetriever
from app.retrieval.schema import connect


def make_retriever() -> tuple[HybridRetriever, object]:
    s = get_settings()
    client = connect(s.milvus_uri, s.milvus_token)
    service = EmbeddingService(settings=s)
    reranker = build_reranker(s)
    return HybridRetriever(client, s.milvus_collection, service, reranker), s


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("query")
    parser.add_argument("--mode", default="hybrid", choices=["hybrid", "dense", "sparse"])
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--platform", default="shopee")
    parser.add_argument("--country", default="BR")
    parser.add_argument("--include-placeholder", action="store_true")
    parser.add_argument("--on-date", help="按生效期过滤，格式 YYYY-MM-DD")
    parser.add_argument("--rerank", dest="rerank", action="store_true", default=None)
    parser.add_argument("--no-rerank", dest="rerank", action="store_false")
    parser.add_argument("--compare", action="store_true", help="三种模式 + 精排并排对比")
    args = parser.parse_args()

    retriever, s = make_retriever()
    on_date = date.fromisoformat(args.on_date) if args.on_date else None
    common = dict(
        top_k=args.top_k,
        platform=args.platform,
        country=args.country,
        on_date=on_date,
        include_placeholder=args.include_placeholder,
    )

    if args.compare:
        print(f"query: {args.query}")
        print(f"model: {s.embedding_model} | collection: {s.milvus_collection} | top_k={args.top_k}")
        for label, mode, rr in (
            ("dense", "dense", False),
            ("sparse", "sparse", False),
            ("hybrid", "hybrid", False),
            ("hybrid+rerank", "hybrid", True),
        ):
            rows = retriever.search(args.query, mode=mode, rerank=rr, **common)
            ids = [f"{r['rule_id']}({r['score']:.3f})" for r in rows]
            print(f"  {label:<14}: " + (" | ".join(ids) if ids else "（无命中）"))
        return 0

    rows = retriever.search(args.query, mode=args.mode, rerank=args.rerank, **common)
    tag = "hybrid+rerank" if args.rerank else args.mode
    print(f"backend={s.embedding_backend} mode={tag} placeholder={args.include_placeholder} hits={len(rows)}")
    for i, row in enumerate(rows, 1):
        print(f"{i}. {row['rule_id']}@{row['version']}  score={row['score']:.4f}  {row['title']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
