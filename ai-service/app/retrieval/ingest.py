"""把 PostgreSQL 里的规则切块、向量化、写入 Milvus。

用法（在 ai-service 下）：
    # 用 API 后端（需要 EMBEDDING_API_KEY）
    python -m app.retrieval.ingest --drop

    # 没有 key 时先用假向量打通链路（不用于评估）
    $env:EMBEDDING_BACKEND='hash'; python -m app.retrieval.ingest --drop --include-placeholder

    # 只看会写多少 chunk，不写库
    python -m app.retrieval.ingest --dry-run
"""
from __future__ import annotations

import argparse
import sys

from app.config import get_settings
from app.retrieval.chunker import build_chunks
from app.retrieval.embedder import EmbeddingService
from app.retrieval.schema import connect, create_collection, describe_collection

RULE_SQL = """
select rule_id, version, platform, country, category, title, text, effect,
       status, effective_from, effective_to, source_url, is_placeholder
from biz.biz_rule
where status = 'active'
"""


def _dsn(database_url: str) -> str:
    # SQLAlchemy 风格 postgresql+psycopg:// → psycopg 原生的 postgresql://
    return database_url.replace("postgresql+psycopg://", "postgresql://")


def _ymd(value) -> int:
    return int(value.strftime("%Y%m%d")) if value else 0


def fetch_rules(database_url: str, include_placeholder: bool, limit: int = 0) -> list[dict]:
    import psycopg

    sql = RULE_SQL
    if not include_placeholder:
        sql += " and is_placeholder = false"
    sql += " order by platform, country, rule_id, version"
    if limit:
        sql += f" limit {int(limit)}"

    with psycopg.connect(_dsn(database_url)) as conn, conn.cursor() as cur:
        cur.execute(sql)
        cols = [d[0] for d in cur.description]
        rules = []
        for row in cur.fetchall():
            item = dict(zip(cols, row))
            item["effective_from"] = _ymd(item.get("effective_from"))
            item["effective_to"] = _ymd(item.get("effective_to"))
            rules.append(item)
    return rules


def ingest(
    *,
    drop: bool = False,
    include_placeholder: bool = True,
    limit: int = 0,
    dry_run: bool = False,
    batch_size: int = 64,
) -> dict:
    s = get_settings()
    rules = fetch_rules(s.database_url, include_placeholder, limit)
    chunks: list[dict] = []
    for rule in rules:
        chunks.extend(build_chunks(rule))

    summary = {
        "rules": len(rules),
        "chunks": len(chunks),
        "backend": s.embedding_backend,
        "collection": s.milvus_collection,
        "dry_run": dry_run,
    }
    if dry_run or not chunks:
        return summary

    client = connect(s.milvus_uri, s.milvus_token)
    created = create_collection(client, s.milvus_collection, s.embedding_dim, drop=drop)
    summary["collection_created"] = created.get("created", False)

    service = EmbeddingService(settings=s)
    vectors = service.embed([c["text"] for c in chunks])
    rows = [{**chunk, "vector": vec} for chunk, vec in zip(chunks, vectors)]

    inserted = 0
    for i in range(0, len(rows), batch_size):
        part = rows[i : i + batch_size]
        client.insert(collection_name=s.milvus_collection, data=part)
        inserted += len(part)

    client.flush(s.milvus_collection)
    summary["inserted"] = inserted
    summary["stats"] = describe_collection(client, s.milvus_collection)
    summary["embedding"] = service.describe()
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="规则入库 Milvus")
    parser.add_argument("--drop", action="store_true", help="先删集合再建（重建）")
    parser.add_argument("--include-placeholder", action="store_true", help="包含占位规则")
    parser.add_argument("--limit", type=int, default=0, help="最多多少条规则")
    parser.add_argument("--dry-run", action="store_true", help="只统计，不写库")
    args = parser.parse_args(argv)

    result = ingest(
        drop=args.drop,
        include_placeholder=args.include_placeholder,
        limit=args.limit,
        dry_run=args.dry_run,
    )
    for k, v in result.items():
        print(f"{k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
