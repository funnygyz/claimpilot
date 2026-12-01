# 02 · Milvus

> 连接：`http://127.0.0.1:19530`（容器 `cp-milvus`，健康检查 `:9091/healthz`）
> 版本：Milvus **3.0.2** + `pymilvus 3.0.3`
> 最后核对：见 §3 变更记录 —— **1 个集合 `cp_rule_chunks`，24 条真实规则 / 29 个 chunk，bge-m3 真实向量（1024 维）**

## 1. 现状

```json
POST /v2/vectordb/collections/list   →  {"code":0,"data":["cp_rule_chunks"]}
```

集合已按 W2 设计建好，并用 **bge-m3（硅基流动 API）** 灌入 24 条真实 Shopee BR 规则
（切分为 29 个 chunk），验证了"建表 → 切块 → 写入 → 混合检索 → 过滤"整条链路。
检索结果按 `rule_id` 去重（同一规则多 chunk 只保留最高分）。

实测：
- `商家发错货了，退货运费谁承担` → Top1 `RF-5a`、Top2 `RF-5b`、Top3 `RF-5c`（三条运费责任条款全中）；
- `商品质量问题的退款申请时限是多久` → Top1 `RF-1.2a`（30/90 天）；
- 默认排除占位规则 → 只命中真实规则。

## 2. 规划中的集合：`cp_rule_chunks`（W2）

用途：平台规则条款的混合检索源（稠密语义 + 稀疏关键词 + 标量过滤）。

| 字段 | 类型 | 说明 |
|---|---|---|
| `pk` | VARCHAR(128)，主键 | `{rule_id}#{version}#{chunk_no}` |
| `text` | VARCHAR(4096)，`enable_analyzer=True` + 中文分析器 | 标题+条款正文（BM25 的输入） |
| `vector` | FLOAT_VECTOR，dim=**1024** | 稠密向量（选型见 §2.5） |
| `sparse` | SPARSE_FLOAT_VECTOR | 由 BM25 Function 从 `text` 自动生成 |
| `rule_id` | VARCHAR(64) | 如 `R-物流-07`（精确匹配走它） |
| `version` | VARCHAR(32) | 规则版本 |
| `title` | VARCHAR(256) | 规则标题（已并入 `text`，此列用于展示） |
| `platform` | VARCHAR(32) | shopee / lazada / amazon |
| `country` | VARCHAR(8) | BR / MX / TH |
| `category` | VARCHAR(64) | 类目（空 = 全类目） |
| `status` | VARCHAR(16) | draft / active / superseded |
| `effect` | VARCHAR(32) | seller_liable / buyer_liable / carrier_liable / exempt |
| `effective_from` | INT64 | `yyyymmdd`（Milvus 无原生 date，用整数比较） |
| `effective_to` | INT64 | `0` 表示长期有效 |
| `is_placeholder` | BOOL | 占位规则标记，正式检索默认过滤 |
| `chunk_no` | INT16 | 同一条规则内的分块序号 |

### 2.1 索引

| 目标 | 索引类型 | 参数 | 理由 |
|---|---|---|---|
| `vector` | **HNSW** | `M=16, efConstruction=200`，度量 **COSINE** | 在线低延迟；规则量级（万级）用 HNSW 足够 |
| `sparse` | SPARSE_INVERTED_INDEX | 度量 **BM25**（3.x 硬性要求，填 IP 会报错） | BM25 稀疏检索 |
| `rule_id` / `platform` / `country` / `status` / `category` / `version` | **INVERTED** | — | 检索前标量过滤（避免"检索后再筛"导致召回归零） |

> 不用 IVF_PQ / DiskANN：数据量不到百万级，量化索引反而损失精度，属于过度设计。

### 2.2 分区（暂不做，用标量索引替代）

原计划以 `platform` 作 partition key。**W2 实际实现时不加分区**，理由：

- 当前只有 10–100 条规则，标量 INVERTED 索引 + 检索前 `expr` 过滤已经够快；
- partition key 会带来字段约束（不能做主键、索引类型受限），属于过早优化。

数据量到万级以上再评估分区，届时在本文补记录。

### 2.3 检索形态

```python
# 过滤 → 双路召回 → RRF 融合（注意用 hybrid_search）
expr = ('platform == "shopee" and country == "BR" and status == "active" '
        'and is_placeholder == false '
        'and effective_from <= 20260321 and (effective_to == 0 or effective_to >= 20260321)')

client.hybrid_search(
    collection_name="cp_rule_chunks",
    reqs=[
        AnnSearchRequest(data=[dense_vec], anns_field="vector",
                         param={"metric_type": "COSINE", "params": {"ef": 64}}, limit=50, expr=expr),
        AnnSearchRequest(data=[query_text], anns_field="sparse",
                         param={"metric_type": "BM25"}, limit=50, expr=expr),
    ],
    ranker=RRFRanker(k=60),
    limit=5,
    output_fields=["rule_id", "version", "title", "text", "is_placeholder"],
)
```

> 之后接 `bge-reranker` 精排 top5，再交给判定层。实现见 `ai-service/app/retrieval/retriever.py`。

### 2.4 代码位置（已实现）

| 文件 | 职责 |
|---|---|
| `ai-service/app/retrieval/schema.py` | schema、索引、建/删集合、连接 |
| `ai-service/app/retrieval/chunker.py` | 规则切块（标题并入正文，保留可追溯字段） |
| `ai-service/app/retrieval/embedder.py` | 三种后端（api / fastembed / hash）+ 归一化 + Redis 缓存 + 重试 |
| `ai-service/app/retrieval/retriever.py` | 过滤表达式 + 混合检索（dense / sparse / hybrid）+ 按 rule_id 去重 |
| `ai-service/app/retrieval/reranker.py` | 精排（SiliconFlow `/v1/rerank`，`BAAI/bge-reranker-v2-m3`） |
| `ai-service/app/retrieval/ingest.py` | 从 PG 读规则 → 切块 → 向量化 → 写 Milvus |
| `ai-service/scripts/search_demo.py` | 命令行验证召回（`--compare` 一次跑四种模式） |
| `ai-service/scripts/eval_recall.py` | 20 条 query 的 Recall@5 / MRR 评测 |

```powershell
cd ai-service
# 没有 key 时先用假向量跑通（不用于评估）
$env:EMBEDDING_BACKEND='hash'
.\.venv\Scripts\python.exe -m app.retrieval.ingest --drop --include-placeholder
.\.venv\Scripts\python.exe scripts\search_demo.py "商品破损 运费谁承担" --include-placeholder
```

## 2.5 向量模型选型（决策）

规则原文是葡/英，运营查询是中文，**跨语言检索是硬需求**；同时要能离线跑，不被单一厂商绑定。

| 候选 | 维度 | 多语言 | 部署方式 | 成本 | 备注 |
|---|---|---|---|---|---|
| **bge-m3**（BAAI） | 1024 | 100+ 语种，跨语言强 | 本地（sentence-transformers）或 API（SiliconFlow / ModelScope） | 本地免费；API 约 ¥0.0005/千 token | dense / sparse / colbert 三合一，中文社区生态成熟 |
| text-embedding-v3（阿里百炼） | 1024 / 768 / 512 | 多语言 | 仅 API | 便宜、按量计费 | 与通义 LLM 同一套 key，接入最省事 |
| multilingual-e5-large | 1024 | 多语言 | 本地 | 需 torch | 查询/文档要加 `query:` / `passage:` 前缀，容易踩坑 |
| OpenAI text-embedding-3-large | 3072（可降维） | 强 | API | 需外网与代付 | 国内访问不稳定，不作为默认 |

**决定：首选 `bge-m3`，dim=1024，度量 COSINE。**

理由：
1. 跨语言（葡语规则 ↔ 中文查询）是 bge-m3 的强项，换 e5/OpenAI 都需要额外验证；
2. 稠密用它，稀疏交给 Milvus 的 BM25 Function，不依赖模型的 sparse 输出，链路更简单；
3. 可 API 可本地——有 key 用 API（免装 torch），没网/要离线就 `uv sync --extra local-embedding` 本地跑，100 条规则的量级 CPU 也够。

降级路径：只想少装依赖 → 换 `text-embedding-v3`（改 `EMBEDDING_MODEL` 即可），**但维度若变化必须重建集合**。

工程约定：
- 向量统一 **L2 归一化 + COSINE**（bge 系列的推荐用法）；
- **查询与文档必须同一模型、同一版本**，不能混用；
- 集合名或集合描述里记录模型版本（如 `cp_rule_chunks` + `embedding_model=bgem3-v1`），换模型 = 重建集合，不原地覆盖；
- 批量 16–32 条/次，失败重试 3 次；命中缓存 `cp:emb:{sha1(text)}`（TTL 1 天，见 `04-redis.md`）；
- 把 `embedding_model` 一并写进 `ai_retrieval_log`，方便回溯"这条召回是哪版模型出的"。

验证方式（W2 落地时做，不拍脑袋）：准备 20 条中文 query + 30 条真实规则（含葡语原文），跑两套模型的 Recall@5 / MRR 对比，用数据定稿。

> 当前状态：`ai-service/.env` 里 `EMBEDDING_API_KEY` 为空，本地也未装 torch，所以 W2 开工前需要先选定并配一个（API key 或 `--extra local-embedding`）。

## 3. 索引与参数变更记录

| 集合 | 变更 | 原因 |
|---|---|---|
| — | 确定向量模型为 bge-m3（dim=1024, COSINE），记录降级路径与重建约定（§2.5） | 换模型要重建集合，必须先定 |
| `cp_rule_chunks` | 建集合并灌入 10 条占位规则（hash 假向量）；发现两个 3.x 硬约束：① BM25 输出字段索引度量必须是 `BM25`；② 多路检索必须用 `hybrid_search` 而不是 `search(reqs=…)` | 链路验证 |
| `cp_rule_chunks` | 切到真实 `BAAI/bge-m3`（硅基流动），`--drop` 重建并重灌 10 条；10 万 token 级调用耗时 8.9s | 真实向量验证 |
| `cp_rule_chunks` | 换成 21 条真实 Shopee BR 规则（26 chunk）；检索结果按 rule_id 去重，避免同规则多 chunk 占满 top-k | 真实语料验证 |
| `cp_rule_chunks` | 规则增至 24 条（新增超期拦截 ×2、类目例外 ×1），`--drop` 重建后 29 chunk；新增规则可被召回（如“超过90天还能退吗”→`RF-1.2a-EXPIRED`） | 规则演进同步 |

## 4. 待评估项

| 项 | 说明 | 触发条件 |
|---|---|---|
| 分块大小 | 256 / 512 token 谁更好 | W2 用评估集对比 Recall@5 |
| 稀疏字段是否需要 | 条款号精确匹配能否只靠标量 | W2 对比"仅稠密"与"混合"的召回差异 |
| 是否加 `source_doc_id` | 支持"按整份规则文档回溯" | 出现整篇引用需求 |
| 多语言向量 | 葡/西/英条款是否共用同一向量空间 | 出现跨语言检索失败案例 |

## 5. 已知坑（来自实测）

- **不要调 `client.flush()`**：Windows + Docker 下会长时间阻塞（服务端一直 `Flushed=false`）；冒烟测试用 `consistency_level="Strong"` 直接读。
- **不要设置 `COMMON_STORAGETYPE=minio`**：Milvus 3.x 的 StorageV2 不认这个值，会导致写入失败（`Unsupported storage type: minio`）。
- 集合名统一 `cp_` 前缀，便于与其它项目隔离。
