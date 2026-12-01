"""Milvus 连通性冒烟：建集合 → 插入 → 检索 → 清理。

注意：不要调 `client.flush()`——在 Windows + Docker 环境下 flush 会长时间阻塞
（服务端一直返回 Flushed=false），冒烟测试用 Strong 一致性直接读即可。

用法（在 ai-service 的 venv 里跑）：
    ai-service\\.venv\\Scripts\\python.exe scripts\\check-milvus.py
"""
from pymilvus import MilvusClient

URI = "http://127.0.0.1:19530"
COLL = "cp_smoke"
DIM = 8


def main() -> None:
    client = MilvusClient(uri=URI, timeout=20)
    print("collections(before):", client.list_collections())

    if client.has_collection(COLL):
        client.drop_collection(COLL)

    client.create_collection(collection_name=COLL, dimension=DIM, metric_type="COSINE")
    rows = [{"id": i, "vector": [float(i + 1)] * DIM, "text": f"rule-{i}"} for i in range(5)]
    res = client.insert(collection_name=COLL, data=rows)
    print("insert_count:", res["insert_count"])

    client.load_collection(COLL)
    hits = client.search(
        collection_name=COLL,
        data=[[1.0] * DIM],
        limit=2,
        output_fields=["text"],
        consistency_level="Strong",
    )
    print("search top2:", [(h["id"], round(h["distance"], 4), h["entity"]["text"]) for h in hits[0]])

    client.drop_collection(COLL)
    print("cleaned up. OK")


if __name__ == "__main__":
    main()
