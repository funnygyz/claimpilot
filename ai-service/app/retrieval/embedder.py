"""向量化入口，支持 api（OpenAI 兼容）、fastembed（本地 ONNX）、hash（测试用假向量）。

输出做 L2 归一化；结果走 Redis 缓存（`cp:emb:{model}:{sha1(text)}`，TTL 1 天）。
"""
from __future__ import annotations

import hashlib
import math
import random
import time
from typing import Sequence

import httpx

from app.config import Settings, get_settings

EMBED_CACHE_PREFIX = "cp:emb"


class EmbeddingError(RuntimeError):
    """向量化失败（网络、鉴权、维度不匹配等）。"""


def l2_normalize(vec: Sequence[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm == 0:
        return list(vec)
    return [x / norm for x in vec]


def _sha1(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


class BaseEmbedder:
    name: str = "base"
    dim: int = 0

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        raise NotImplementedError

    def describe(self) -> dict:
        return {"backend": self.name, "dim": self.dim}


class HashEmbedder(BaseEmbedder):
    """确定性假向量：同样的文本永远得到同样的向量。

    只用于「没有 key 也能验证 Milvus 建表/写入/检索链路」，
    语义完全无意义，不要拿它跑召回评估。
    """

    def __init__(self, dim: int = 1024):
        self.name = "hash"
        self.dim = dim

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        out = []
        for text in texts:
            seed = int(_sha1(text)[:16], 16)
            rnd = random.Random(seed)
            vec = [rnd.uniform(-1, 1) for _ in range(self.dim)]
            out.append(l2_normalize(vec))
        return out


class ApiEmbedder(BaseEmbedder):
    """OpenAI 兼容接口：POST {base_url}/embeddings。"""

    def __init__(
        self,
        model: str,
        api_key: str,
        base_url: str | None,
        dim: int,
        batch_size: int = 32,
        normalize: bool = True,
        timeout: float = 30.0,
        max_retries: int = 3,
    ):
        if not api_key:
            raise EmbeddingError("embedding_backend=api 但 EMBEDDING_API_KEY 为空")
        self.name = f"api:{model}"
        self.dim = dim
        self.model = model
        self.api_key = api_key
        self.base_url = (base_url or "https://api.openai.com/v1").rstrip("/")
        self.batch_size = max(1, batch_size)
        self.normalize = normalize
        self.timeout = timeout
        self.max_retries = max_retries

    def _post(self, batch: list[str]) -> list[list[float]]:
        payload = {"model": self.model, "input": batch}
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        last_err: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                resp = httpx.post(
                    f"{self.base_url}/embeddings", json=payload, headers=headers, timeout=self.timeout
                )
                if resp.status_code >= 400:
                    raise EmbeddingError(f"HTTP {resp.status_code}: {resp.text[:200]}")
                data = resp.json()
                vectors = [item["embedding"] for item in data["data"]]
                if len(vectors) != len(batch):
                    raise EmbeddingError(f"返回条数不匹配：期望 {len(batch)}，实际 {len(vectors)}")
                return vectors
            except Exception as exc:  # noqa: BLE001 - 统一重试
                last_err = exc
                time.sleep(1.5 * (attempt + 1))
        raise EmbeddingError(f"embedding 调用失败（重试 {self.max_retries} 次）：{last_err}")

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), self.batch_size):
            batch = list(texts[i : i + self.batch_size])
            vectors = self._post(batch)
            for vec in vectors:
                if len(vec) != self.dim:
                    raise EmbeddingError(
                        f"维度不匹配：配置 {self.dim}，模型返回 {len(vec)}；"
                        "请修改 EMBEDDING_DIM 或集合需重建"
                    )
                out.append(l2_normalize(vec) if self.normalize else list(vec))
        return out


class FastEmbedder(BaseEmbedder):
    """本地 ONNX（fastembed），不依赖 torch。首次使用会下载模型。"""

    def __init__(self, model: str, dim: int, batch_size: int = 32, normalize: bool = True):
        try:
            from fastembed import TextEmbedding  # 延迟导入，未安装时不拖累其它后端
        except ImportError as exc:  # pragma: no cover - 取决于环境
            raise EmbeddingError(
                "未安装 fastembed，执行：uv pip install fastembed"
            ) from exc
        self.name = f"fastembed:{model}"
        self.dim = dim
        self.batch_size = max(1, batch_size)
        self.normalize = normalize
        self._model = TextEmbedding(model_name=model)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors = [v.tolist() for v in self._model.embed(list(texts), batch_size=self.batch_size)]
        out = []
        for vec in vectors:
            if len(vec) != self.dim:
                raise EmbeddingError(f"维度不匹配：配置 {self.dim}，模型返回 {len(vec)}")
            out.append(l2_normalize(vec) if self.normalize else vec)
        return out


def build_embedder(settings: Settings | None = None) -> BaseEmbedder:
    s = settings or get_settings()
    backend = (s.embedding_backend or "api").lower()
    if backend == "hash":
        return HashEmbedder(dim=s.embedding_dim)
    if backend == "fastembed":
        return FastEmbedder(
            model=s.embedding_model,
            dim=s.embedding_dim,
            batch_size=s.embedding_batch_size,
            normalize=s.embedding_normalize,
        )
    return ApiEmbedder(
        model=s.embedding_model,
        api_key=s.embedding_api_key,
        base_url=s.embedding_base_url,
        dim=s.embedding_dim,
        batch_size=s.embedding_batch_size,
        normalize=s.embedding_normalize,
    )


class EmbeddingService:
    """带 Redis 缓存的向量化服务（对外只暴露 `embed`）。"""

    def __init__(self, embedder: BaseEmbedder | None = None, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.embedder = embedder or build_embedder(self.settings)
        self._redis = None
        if self.settings.embedding_cache_enabled:
            try:
                import redis

                self._redis = redis.Redis.from_url(self.settings.redis_url, decode_responses=True)
                self._redis.ping()
            except Exception:  # noqa: BLE001 - 缓存不可用不影响主流程
                self._redis = None

    def describe(self) -> dict:
        info = self.embedder.describe()
        info["cache"] = bool(self._redis)
        return info

    def _cache_key(self, text: str) -> str:
        return f"{EMBED_CACHE_PREFIX}:{self.embedder.name}:{_sha1(text)}"

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        texts = list(texts)
        if not texts:
            return []

        results: list[list[float] | None] = [None] * len(texts)
        pending: list[int] = []
        for i, text in enumerate(texts):
            cached = None
            if self._redis is not None:
                try:
                    cached = self._redis.get(self._cache_key(text))
                except Exception:  # noqa: BLE001
                    cached = None
            if cached:
                import json

                results[i] = json.loads(cached)
            else:
                pending.append(i)

        if pending:
            vectors = self.embedder.embed([texts[i] for i in pending])
            for idx, vec in zip(pending, vectors):
                results[idx] = vec
                if self._redis is not None:
                    try:
                        import json

                        self._redis.setex(
                            self._cache_key(texts[idx]),
                            self.settings.embedding_cache_ttl,
                            json.dumps(vec),
                        )
                    except Exception:  # noqa: BLE001
                        pass

        return [r or [] for r in results]
