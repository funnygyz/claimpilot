# 数据模型文档（data-model）

记录数据基座里**每一类存储的数据结构**：PostgreSQL 的 schema / 表 / 字段 / 索引 / 约束，Milvus 的集合与索引，Neo4j 的节点与关系，Redis 的 key 规范。

目的只有一个：**结构变更时，改这里 + 改迁移，两处必须同步**，避免"代码改了、库没改、文档还是旧的"。

## 当前状态

| 存储 | 结构现状 | 数据现状 | 详情 |
|---|---|---|---|
| PostgreSQL | `biz` 20 张表，`ai` 0 张表 | `biz_ticket` 5,000 / `biz_rule` 34 / `biz_order_item` 5,631 / `biz_payment` 5,199 / `biz_product_attr` 32,951 / `biz_verdict` 9 | [01-postgres.md](01-postgres.md) |
| Milvus | `cp_rule_chunks`：HNSW/COSINE + BM25 稀疏 + INVERTED | 24 条规则 / 29 chunk（bge-m3，1024 维） | [02-milvus.md](02-milvus.md) |
| Neo4j | `Category:Parent` 14 / `Category:Leaf` 73 / `ComplaintType` 1 / `PARENT_OF` 73 / `BLOCKS` 4 | 4 组父类目例外（示例策略） | [03-neo4j.md](03-neo4j.md) |
| Redis | `cp:` 前缀；已用 `cp:emb:*` | 59 个 key（embedding 缓存，TTL 24h） | [04-redis.md](04-redis.md) |

## 目录约定

| 文件 | 内容 |
|---|---|
| `01-postgres.md` | schema 划分、表清单、业务表逐字段、索引、约束、迁移记录、待建索引候选 |
| `02-milvus.md` | 集合设计（字段 / 索引 / 度量 / 分区）、混合检索的稀疏字段、建集合示例 |
| `03-neo4j.md` | 节点标签、关系类型、唯一约束、索引、多跳查询示例 |
| `04-redis.md` | key 命名规范、各用途 key 表、TTL、淘汰策略 |

## 三条维护规则

1. **结构变更流程**：改 `models.py` → `makemigrations` → `migrate` → 更新对应 md 的字段/索引表 → 在文末"变更记录"写一行（日期 + 改了什么）。
2. **索引不是随手加的**：先在对应文档的「待建索引候选」里登记（为什么加、预期收益），验证后再建，建完从候选表移到正式表。
3. **文档只写"库里的真实状态"**，规划中的结构必须标 `规划中（Wx）`，不能和已存在的混在一起。

## 怎么核对文档和真实库是否一致

```powershell
# 打印当前库结构（只读）
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\inspect-data-model.ps1

# 只导 PostgreSQL 部分
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\inspect-data-model.ps1 -Only pg
```

脚本输出与本文档的表结构一一对应；发现不一致时，以**脚本输出的真实库**为准，先修库/迁移，再修文档。

## 与其他文档的关系

- 为什么这么设计：见项目 [`README.md`](../../README.md) 的「架构」与「数据基座」两节；
- 怎么起这些存储：见 [`../../infra/docker-compose.yml`](../../infra/docker-compose.yml) 与 [`../../scripts/up-infra.ps1`](../../scripts/up-infra.ps1)；
- 领域约定的时间处理：所有时间字段存 **UTC**（`timestamptz`），展示层再转本地/买家时区。
