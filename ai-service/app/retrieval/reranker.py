"""对混合检索的候选逐条打分再取 top-k；RRF 决定谁进候选，精排决定顺序。

后端 SiliconFlow `/v1/rerank`，默认 `BAAI/bge-reranker-v2-m3`。
"""
from __future__ import annotations

import time

import httpx

from app.config import Settings, get_settings


class RerankError(RuntimeError):
    """精排调用失败（网络、鉴权、返回格式）。"""


class ApiReranker:
    def __init__(
        self,
        model: str,
        api_key: str,
        base_url: str,
        timeout: float = 30.0,
        max_retries: int = 3,
    ):
        if not api_key:
            raise RerankError("rerank 已启用但 API key 为空")
        self.model = model
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries

    def rerank(self, query: str, documents: list[str], top_n: int | None = None) -> list[tuple[int, float]]:
        """返回 [(原始下标, 相关性分数)]，按分数降序。"""
        if not documents:
            return []
        payload = {
            "model": self.model,
            "query": query,
            "documents": documents,
            "top_n": top_n or len(documents),
            "return_documents": False,
        }
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        last_err: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                resp = httpx.post(
                    f"{self.base_url}/rerank", json=payload, headers=headers, timeout=self.timeout
                )
                if resp.status_code >= 400:
                    raise RerankError(f"HTTP {resp.status_code}: {resp.text[:200]}")
                data = resp.json()
                results = data.get("results")
                if not isinstance(results, list):
                    raise RerankError(f"返回格式异常：{str(data)[:200]}")
                pairs = [(int(r["index"]), float(r.get("relevance_score", 0.0))) for r in results]
                pairs.sort(key=lambda x: x[1], reverse=True)
                return pairs
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                time.sleep(1.0 * (attempt + 1))
        raise RerankError(f"rerank 调用失败（重试 {self.max_retries} 次）：{last_err}")


def build_reranker(settings: Settings | None = None) -> ApiReranker | None:
    s = settings or get_settings()
    if not s.rerank_enabled:
        return None
    base = s.rerank_base_url or s.embedding_base_url or "https://api.siliconflow.cn/v1"
    key = s.rerank_api_key or s.embedding_api_key
    return ApiReranker(model=s.rerank_model, api_key=key, base_url=base)
