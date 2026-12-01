"""Milvus 集合与索引定义：HNSW/COSINE + BM25 稀疏 + 标量 INVERTED。"""
from __future__ import annotations

from pymilvus import DataType, Function, FunctionType, MilvusClient

TEXT_MAX_LEN = 4096


def build_schema(dim: int):
    schema = MilvusClient.create_schema(auto_id=False, enable_dynamic_field=False)

    schema.add_field("pk", DataType.VARCHAR, max_length=128, is_primary=True)
    schema.add_field(
        "text",
        DataType.VARCHAR,
        max_length=TEXT_MAX_LEN,
        enable_analyzer=True,
        # 规则是中文，用中文分析器；BM25 的分词质量直接决定稀疏召回
        analyzer_params={"type": "chinese"},
    )
    schema.add_field("vector", DataType.FLOAT_VECTOR, dim=dim)
    schema.add_field("sparse", DataType.SPARSE_FLOAT_VECTOR)

    schema.add_field("rule_id", DataType.VARCHAR, max_length=64)
    schema.add_field("version", DataType.VARCHAR, max_length=32)
    schema.add_field("title", DataType.VARCHAR, max_length=256)
    schema.add_field("platform", DataType.VARCHAR, max_length=32)
    schema.add_field("country", DataType.VARCHAR, max_length=8)
    schema.add_field("category", DataType.VARCHAR, max_length=64)
    schema.add_field("status", DataType.VARCHAR, max_length=16)
    schema.add_field("effect", DataType.VARCHAR, max_length=32)
    schema.add_field("effective_from", DataType.INT64)
    schema.add_field("effective_to", DataType.INT64)
    schema.add_field("is_placeholder", DataType.BOOL)
    schema.add_field("chunk_no", DataType.INT16)

    schema.add_function(
        Function(
            name="bm25",
            function_type=FunctionType.BM25,
            input_field_names=["text"],
            output_field_names=["sparse"],
        )
    )
    return schema


def build_index_params(client: MilvusClient):
    index = client.prepare_index_params()
    index.add_index(
        field_name="vector",
        index_type="HNSW",
        metric_type="COSINE",
        params={"M": 16, "efConstruction": 200},
    )
    index.add_index(
        field_name="sparse",
        index_type="SPARSE_INVERTED_INDEX",
        # BM25 Function 的输出字段必须用 BM25 度量（Milvus 3.x 的硬性要求）
        metric_type="BM25",
    )
    for field in ("rule_id", "platform", "country", "status", "category"):
        index.add_index(field_name=field, index_type="INVERTED")
    return index


def create_collection(
    client: MilvusClient, name: str, dim: int, *, drop: bool = False
) -> dict:
    if drop and client.has_collection(name):
        client.drop_collection(name)
    if client.has_collection(name):
        return {"created": False, "collection": name, "reason": "already exists"}

    client.create_collection(
        collection_name=name,
        schema=build_schema(dim),
        index_params=build_index_params(client),
    )
    client.load_collection(name)
    return {"created": True, "collection": name, "dim": dim}


def describe_collection(client: MilvusClient, name: str) -> dict:
    if not client.has_collection(name):
        return {"exists": False}
    info = client.describe_collection(name)
    stats = client.get_collection_stats(name)
    return {
        "exists": True,
        "fields": [f["name"] for f in info.get("fields", [])],
        "row_count": stats.get("row_count"),
    }


def connect(uri: str, token: str = "") -> MilvusClient:
    return MilvusClient(uri=uri, token=token or None, timeout=30)
