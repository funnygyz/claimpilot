"""依赖装配：把 repo / retriever / reranker / rules 组装成图上下文（进程内缓存）。"""
from __future__ import annotations

from functools import lru_cache

from app.config import get_settings
from app.graph.build import GraphContext, build_graph
from app.llm.client import build_chat_client
from app.neo4j_repo import build_category_repo
from app.repo import PgRepo
from app.retrieval.embedder import EmbeddingService
from app.retrieval.reranker import build_reranker
from app.retrieval.retriever import HybridRetriever
from app.retrieval.schema import connect


@lru_cache(maxsize=1)
def get_context() -> GraphContext:
    s = get_settings()
    client = connect(s.milvus_uri, s.milvus_token)
    service = EmbeddingService(settings=s)
    reranker = build_reranker(s)
    retriever = HybridRetriever(client, s.milvus_collection, service, reranker)
    repo = PgRepo(s.database_url)
    return GraphContext(
        repo=repo,
        retriever=retriever,
        settings=s,
        rules=repo.load_rules(),
        llm=build_chat_client(s),
        categories=build_category_repo(s),
    )


@lru_cache(maxsize=1)
def get_graph():
    return build_graph(get_context())
