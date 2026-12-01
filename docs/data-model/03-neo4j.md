# 03 · Neo4j

> 连接：`bolt://127.0.0.1:7687`，Browser `http://127.0.0.1:7474`（容器 `cp-neo4j`）
> 版本：Neo4j **5.26-community**（已装 APOC）
> 最后核对：见 §5 变更记录 —— **88 个节点 / 77 条关系**

## 1. 现状

```cypher
MATCH (n) RETURN count(n)          // 88
MATCH ()-[r]->() RETURN count(r)   // 77
```

| 标签 | 数量 | 说明 |
|---|---|---|
| `Category:Parent` | 14 | 父类目（服饰鞋包、消费电子、食品饮料…） |
| `Category:Leaf` | 73 | Olist 的真实类目（`fashion_roupa_feminina`…） |
| `ComplaintType` | 1 | `changed_mind`（买家反悔） |

## 2. 图模型

```
(:Category:Parent {id, name_zh, level})-[:PARENT_OF]->(:Category:Leaf {id, level})
(:Category:Parent)-[:BLOCKS {source}]->(:ComplaintType {code, name_zh})
```

三条原则：

- **例外只配在父类目**，叶子通过 `PARENT_OF` 继承——新增一个服饰子类目不用再配例外；
- 图只表达"类目 → 不允许的投诉类型"，不存工单/金额/判定结果（这些以 PG 为准）；
- `BLOCKS.source = 'demo_policy'` 标明是示例策略，不是平台原文。

### 2.1 类目树（节选）

```
cat_vestuario（服饰鞋包）
 ├─ fashion_roupa_feminina
 ├─ fashion_roupa_masculina
 ├─ fashion_underwear_e_moda_praia
 └─ …（共 9 个）

cat_eletronicos（消费电子）
 ├─ informatica_acessorios
 ├─ telefonia
 └─ …（共 10 个）

cat_alimentos（食品饮料与生鲜）
 ├─ alimentos
 ├─ bebidas
 └─ flores
```

完整树在 `ai-service/app/category_taxonomy.py`（数据文件，改它不用动代码）。

### 2.2 例外配置（父类目级）

| 父类目 | 不允许的投诉类型 |
|---|---|
| `cat_vestuario` | changed_mind |
| `cat_alimentos` | changed_mind |
| `cat_saude_beleza` | changed_mind |
| `cat_livros_midia` | changed_mind |

### 2.3 约束

```cypher
CREATE CONSTRAINT category_id IF NOT EXISTS
FOR (c:Category) REQUIRE c.id IS UNIQUE;

CREATE CONSTRAINT complaint_type_code IF NOT EXISTS
FOR (t:ComplaintType) REQUIRE t.code IS UNIQUE;
```

## 3. 查询与接入

判定链路只发一条查询：**从叶子向上找 0–2 跳，收集所有祖先上的例外**。

```cypher
MATCH (c:Category {id: $id})
MATCH (anc:Category)-[:PARENT_OF*0..2]->(c)   // 0 跳即自身
WITH collect(DISTINCT anc) AS cats
UNWIND cats AS cat
MATCH (cat)-[:BLOCKS]->(t:ComplaintType)
RETURN collect(DISTINCT t.code) AS blocked
```

接入点：

1. `PgRepo.load_ticket()` 取工单第一个商品的 `product_id → biz_product_attr.category`；
2. `CategoryRepo.blocked_types(category)` 查图（`lru_cache`，进程内缓存）；
3. 写入 Facts：`category.id` / `category.blocked_types`；
4. 规则条件用 DSL 的 `contains` / `not_contains`：

```json
{"all": [
  {"field": "complaint.type", "op": "==", "value": "changed_mind"},
  {"field": "category.blocked_types", "op": "contains", "value": "changed_mind"}
]}
```

对应两条规则：

| 规则 | 作用 |
|---|---|
| `SHOPEE-BR-CAT-NO-REASON` | 命中即 `ineligible/platform`（阻断退款） |
| `RF-2a` 的反悔分支 | 加 `not_contains`，类目被阻断时不成立 |

**降级**：Neo4j 不可用 → 返回空列表 → 按"无类目例外"处理，判定不中断。

## 4. 写入策略

脚本 `ai-service/scripts/seed_neo4j_categories.py`：

- 建立 14 个父节点 + 73 个叶子节点 + `PARENT_OF` 关系；
- 只删除并重建 `source='demo_policy'` 的 `BLOCKS` 关系，不碰其它数据；
- 兼容早期无 `:Leaf` 标签的节点（先归一化标签再 `MERGE`）；
- 幂等：重复执行结果一致。

## 5. 变更记录

| 变更 |
|---|
| 初版：确定节点与关系方向，约束尚未创建 |
| W7：落地 `Category` / `ComplaintType` 与 `BLOCKS`，写入 7 个叶子类目的例外 |
| W7：改造为类目树（14 父 + 73 叶子 + `PARENT_OF`），例外上移到父类目，查询改多跳继承 |
| W7：判定链路接入（Facts `category.*` + DSL `contains/not_contains` + 阻断规则） |

## 6. 待评估项

| 项 | 说明 | 触发条件 |
|---|---|---|
| `Rule` 节点入图 | 图里只有类目与投诉类型 | 需要"规则影响面分析"时 |
| 多商品订单 | 目前只取第一个商品的类目 | 混合购物车需要按商品分别判时 |
| 类目树来源 | 手工归并（Olist 无父子关系），标 `demo_policy` | 接入平台真实类目树后替换 |
| 图 vs 配置表 | 单跳查询用 PG 表更简单，多跳继承才体现图价值 | 若树深度只有 1 层，可退回 PG |
