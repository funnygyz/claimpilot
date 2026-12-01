"""稠密 + BM25 + RRF 混合检索，支持检索前过滤和可选精排。

过滤在检索前下发；结果按 rule_id 去重；rerank 只重排候选，不扩大召回。
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pymilvus import AnnSearchRequest, MilvusClient, RRFRanker

from app.retrieval.embedder import EmbeddingService

OUTPUT_FIELDS = [
    "rule_id",
    "version",
    "title",
    "text",
    "platform",
    "country",
    "category",
    "status",
    "effect",
    "is_placeholder",
]


def _q(value: str) -> str:
    """把值安全地放进 Milvus 表达式（只允许常规字符，避免表达式注入）。"""
    cleaned = str(value).replace('"', "").replace("\\", "")
    return f'"{cleaned}"'


def build_filter(
    *,
    platform: str | None = None,
    country: str | None = None,
    status: str | None = "active",
    on_date: date | datetime | None = None,
    include_placeholder: bool = False,
    extra: str | None = None,
) -> str:
    parts: list[str] = []
    if status:
        parts.append(f"status == {_q(status)}")
    if platform:
        parts.append(f"platform == {_q(platform)}")
    if country:
        parts.append(f"country == {_q(country)}")
    if not include_placeholder:
        parts.append("is_placeholder == false")
    if on_date is not None:
        ymd = int(on_date.strftime("%Y%m%d"))
        parts.append(f"effective_from <= {ymd}")
        parts.append(f"(effective_to == 0 or effective_to >= {ymd})")
    if extra:
        parts.append(f"({extra})")
    return " and ".join(parts)


class HybridRetriever:
    def __init__(
        self,
        client: MilvusClient,
        collection: str,
        embedding: EmbeddingService,
        reranker=None,
    ):
        self.client = client
        self.collection = collection
        self.embedding = embedding
        self.reranker = reranker
    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        platform: str | None = None,
        country: str | None = None,
        status: str | None = "active",
        on_date: date | datetime | None = None,
        include_placeholder: bool = False,
        mode: str = "hybrid",
        candidate_limit: int = 50,
        rerank: bool | None = None,
        rerank_top_n: int = 20,
    ) -> list[dict[str, Any]]:
        expr = build_filter(
            platform=platform,
            country=country,
            status=status,
            on_date=on_date,
            include_placeholder=include_placeholder,
        )
        use_rerank = bool(self.reranker) if rerank is None else bool(rerank and self.reranker)
        fetch = max(top_k, rerank_top_n) if use_rerank else max(top_k, candidate_limit if mode == "hybrid" else top_k)

        rows = self._raw_search(query, expr=expr, mode=mode, limit=fetch, candidate_limit=candidate_limit)
        if not use_rerank or not rows:
            return rows[:top_k]

        pairs = self.reranker.rerank(query, [r.get("text") or r.get("title") or "" for r in rows])
        out: list[dict[str, Any]] = []
        for idx, score in pairs[:top_k]:
            row = dict(rows[idx])
            row["rerank_score"] = round(float(score), 6)
            row["score"] = row["rerank_score"]
            out.append(row)
        return out
    def _raw_search(self, query: str, *, expr: str, mode: str, limit: int, candidate_limit: int):
        if mode == "dense":
            vector = self.embedding.embed([query])[0]
            hits = self.client.search(
                collection_name=self.collection,
                data=[vector],
                anns_field="vector",
                search_params={"metric_type": "COSINE", "params": {"ef": 64}},
                limit=limit,
                filter=expr,
                output_fields=OUTPUT_FIELDS,
            )
            return self._normalize(hits)

        if mode == "sparse":
            hits = self.client.search(
                collection_name=self.collection,
                data=[query],
                anns_field="sparse",
                search_params={"metric_type": "BM25"},
                limit=limit,
                filter=expr,
                output_fields=OUTPUT_FIELDS,
            )
            return self._normalize(hits)

        # hybrid：两路各取 candidate_limit，再 RRF 融合
        # 注意：多路检索要用 MilvusClient.hybrid_search（search 只接受单路 data）
        vector = self.embedding.embed([query])[0]
        requests = [
            AnnSearchRequest(
                data=[vector],
                anns_field="vector",
                param={"metric_type": "COSINE", "params": {"ef": 64}},
                limit=candidate_limit,
                expr=expr,
            ),
            AnnSearchRequest(
                data=[query],
                anns_field="sparse",
                param={"metric_type": "BM25"},
                limit=candidate_limit,
                expr=expr,
            ),
        ]
        hits = self.client.hybrid_search(
            collection_name=self.collection,
            reqs=requests,
            ranker=RRFRanker(k=60),
            limit=limit,
            output_fields=OUTPUT_FIELDS,
        )
        return self._normalize(hits)
    @staticmethod
    def _normalize(hits) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        seen: set[tuple] = set()
        for hit_list in hits:
            for h in hit_list:
                entity = h.get("entity", {}) if isinstance(h, dict) else {}
                key = (entity.get("rule_id"), entity.get("version"))
                # 同一条规则可能被切成多个 chunk，结果里只保留得分最高的那条
                if key in seen:
                    continue
                seen.add(key)
                rows.append(
                    {
                        "pk": h.get("id"),
                        "score": round(float(h.get("distance", 0)), 6),
                        "rule_id": entity.get("rule_id"),
                        "version": entity.get("version"),
                        "title": entity.get("title"),
                        "text": entity.get("text"),
                        "platform": entity.get("platform"),
                        "country": entity.get("country"),
                        "category": entity.get("category"),
                        "is_placeholder": entity.get("is_placeholder"),
                    }
                )
        return rows
