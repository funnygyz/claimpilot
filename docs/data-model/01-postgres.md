# 01 · PostgreSQL

> 连接：`127.0.0.1:5432`，库 `claimpilot`，用户 `claimpilot`（密码见 `backend/.env`）
> 版本：PostgreSQL 16.16（容器 `cp-postgres`）
> 最后核对：见 §9 变更记录（20 张表 / `biz_ticket` 5,000 · `biz_timeline_event` 19,890 · `biz_rule` 34 · `biz_order_item` 5,631 · `biz_payment` 5,199 · `biz_product_attr` 32,951 / 30 个索引 / 20 个约束）

## 1. Schema 划分

| schema | 归属 | 谁写 | 用途 |
|---|---|---|---|
| `biz` | Django（工作台） | **只有 Django 写** | 工单、时间线、判定结果、规则库、复核队列、Django 自身表 |
| `ai` | FastAPI（AI 服务） | **只有 FastAPI 写** | trace 关联、评估集、检索日志（W5 建表） |
| `public` | — | 不使用 | 保留给扩展/工具 |

约定：
- Django 连接串带 `search_path=biz,public`（`backend/config/settings.py`），所以模型建表默认落在 `biz`。
- 表名统一 `biz_` 前缀（模型 `Meta.db_table` 显式指定），避免与 `ai` 或框架表混淆。
- **禁止跨 schema 双写**：需要对方数据时走 HTTP（内网 token），不直接读写对方表。

## 2. 表清单

### 2.1 业务表（5 张）

| 表 | 说明 | 行数 | 对应模型 |
|---|---|---|---|
| `biz_ticket` | 纠纷工单主体 | 5,000（W1 Olist 导入） | `apps.tickets.models.Ticket` |
| `biz_timeline_event` | 订单/物流事件（时间线） | 19,890 | `apps.tickets.models.TimelineEvent` |
| `biz_verdict` | 判定结果（1 工单 1 条） | 3 | `apps.tickets.models.Verdict` |
| `biz_rule` | 规则条款（带版本与生效期） | 34（24 真实 + 10 占位） | `apps.rules.models.Rule` |
| `biz_review_task` | 人工复核任务 | 2（1 待复核 / 1 已完成） | `apps.review.models.ReviewTask` |
| `biz_order_item` | 订单行项目（金额分摊基数） | 5,631 | `apps.tickets.models.OrderItem` |
| `biz_payment` | 支付流水（实付/优惠口径） | 5,199 | `apps.tickets.models.Payment` |
| `biz_product_attr` | 商品属性（耐用品标记，窗口规则的输入） | 32,951 | `apps.tickets.models.ProductAttr` |

### 2.2 框架表（12 张，Django 自带，勿手改）

`auth_user`、`auth_group`、`auth_permission`、`auth_user_groups`、`auth_group_permissions`、`auth_user_user_permissions`、`django_admin_log`、`django_content_type`、`django_migrations`、`django_session`、`guardian_userobjectpermission`、`guardian_groupobjectpermission`。

## 3. 业务表字段

### 3.1 `biz_ticket`（工单）

| 字段 | 类型 | 可空 | 默认 | 说明 |
|---|---|---|---|---|
| `id` | bigint | NO | 自增 | 主键 |
| `ticket_no` | varchar(64) | NO | — | 工单号，全局唯一 |
| `tenant_id` | varchar(64) | NO | — | 店铺/租户，行级隔离依据 |
| `platform` | varchar(32) | NO | — | shopee / lazada / amazon / tiktok |
| `country` | varchar(8) | NO | — | BR / MX / TH / US |
| `order_no` | varchar(64) | NO | — | 平台订单号 |
| `buyer_message` | text | NO | — | 买家留言原文（**视为不可信输入**，入库前做注入检测标记） |
| `buyer_message_source` | varchar(12) | NO | `none` | `real` 真实评论 / `synthetic` 示例（合成，用于演示） / `none` 无留言 |
| `buyer_lang` | varchar(8) | NO | `pt` | pt / es / en / zh |
| `status` | varchar(16) | NO | `pending` | pending / judging / auto / suggest / manual / closed |
| `opened_at` | timestamptz | NO | — | 纠纷发生时间，**决定取哪一版规则** |
| `created_at` | timestamptz | NO | now() | — |
| `updated_at` | timestamptz | NO | now() | — |

### 3.2 `biz_timeline_event`（时间线）

| 字段 | 类型 | 可空 | 默认 | 说明 |
|---|---|---|---|---|
| `id` | bigint | NO | 自增 | 主键 |
| `ticket_id` | bigint | NO | — | FK → `biz_ticket.id` |
| `event_type` | varchar(32) | NO | — | created / paid / shipped / picked / delivered / dispute_opened / evidence |
| `occurred_at` | timestamptz | NO | — | 事件发生时间（UTC） |
| `source` | varchar(32) | NO | `order` | order / logistics / platform / manual |
| `payload` | jsonb | NO | `{}` | 原始载荷（保留平台字段，便于回溯） |

> 缺失事件必须显式标记（`payload.missing=true`），判定时缺失即 `unknown` 转人工，**不允许猜**。

### 3.3 `biz_verdict`（判定结果）

| 字段 | 类型 | 可空 | 默认 | 说明 |
|---|---|---|---|---|
| `id` | bigint | NO | 自增 | 主键 |
| `ticket_id` | bigint | NO | — | FK → `biz_ticket.id`，**唯一**（1:1） |
| `status` | varchar(16) | NO | `unknown` | eligible / ineligible / unknown（三态判定） |
| `liability` | varchar(16) | NO | `unknown` | seller / buyer / carrier / platform / unknown |
| `refund_amount` | numeric(12,2) | NO | 0 | 应退金额（仅 eligible 时非 0） |
| `currency` | varchar(8) | NO | `BRL` | 币种 |
| `calc_breakdown` | jsonb | NO | `{}` | 计算式：`mode/goods/freight/gross_total/cash_paid/fair_share` 等 |
| `citations` | jsonb | NO | `[]` | 条款引用 `[{rule_id, version, title, effect, source_url}]` |
| `actions` | jsonb | NO | `[]` | 处置动作（如 `seller_bears_return_freight`） |
| `advice` | jsonb | NO | `[]` | 过程性建议（举证/催寄回/运费裁定） |
| `complaint` | jsonb | NO | `{}` | 投诉抽取结果（type/demand/evidence/confidence/method） |
| `reply` | text | NO | `''` | 给买家的母语话术 |
| `facts_missing` | jsonb | NO | `[]` | 缺失事实键（转人工依据） |
| `trace` | jsonb | NO | `{}` | 判定轨迹 `{rule_id: [条件判定过程]}` |
| `risk` | varchar(8) | NO | `medium` | low / medium / high |
| `route` | varchar(8) | NO | `manual` | auto / suggest / manual |
| `rule_version` | varchar(32) | NO | `''` | 本次判定使用的规则版本快照 |
| `created_at` | timestamptz | NO | now() | — |
| `updated_at` | timestamptz | NO | now() | 重复判定时刷新（幂等覆盖） |

### 3.4 `biz_rule`（规则条款）

| 字段 | 类型 | 可空 | 默认 | 说明 |
|---|---|---|---|---|
| `id` | bigint | NO | 自增 | 主键 |
| `rule_id` | varchar(64) | NO | — | 条款编号，如 `R-物流-07` |
| `version` | varchar(32) | NO | `v1` | 版本号 |
| `platform` | varchar(32) | NO | — | 适用平台 |
| `country` | varchar(8) | NO | — | 适用国家 |
| `category` | varchar(64) | NO | `''` | 适用类目（空 = 全类目） |
| `title` | varchar(200) | NO | — | 标题 |
| `text` | text | NO | — | 条款原文（引用校验的比对源） |
| `effect` | varchar(32) | NO | — | seller_liable / buyer_liable / carrier_liable / exempt |
| `status` | varchar(16) | NO | `draft` | draft / active / superseded |
| `effective_from` | date | YES | NULL | 生效日 |
| `effective_to` | date | YES | NULL | 失效日（NULL = 长期有效） |
| `source_url` | varchar(200) | NO | `''` | 来源链接 |
| `is_placeholder` | boolean | NO | false | **占位规则标记**：按常识编写、无原文依据的规则置 true，生产检索应过滤 |
| `condition` | jsonb | NO | `{}` | DSL 条件（`all/any/not` + `field/op/value`），`{}` 表示未结构化 |
| `priority` | integer | NO | 100 | 冲突消解优先级（越小越优先） |
| `action` | varchar(64) | NO | `''` | 命中后的处置动作 |
| `kind` | varchar(16) | NO | `judge` | judge 判定 / procedure 过程建议 / metric 指标说明 |
| `grants_refund` | boolean | NO | true | **是否构成退款依据**：只有它为真且命中，才允许判「符合退款」；提醒类规则置 false |
| `critical` | boolean | NO | false | **关键资格规则**：它 unknown 且可能适用时，整体状态降级为「信息不足」转人工 |
| `blocks_refund` | boolean | NO | false | **阻断退款**：命中即判「不符合退款」，责任按 `effect` 归属（超期、多次未寄回） |
| `created_at` | timestamptz | NO | now() | — |
| `updated_at` | timestamptz | NO | now() | — |

> 取版本规则：按工单的 `opened_at` 落在 `[effective_from, effective_to]` 的版本；**禁止用最新版本判历史工单**。

### 3.5 `biz_review_task`（人工复核）

| 字段 | 类型 | 可空 | 默认 | 说明 |
|---|---|---|---|---|
| `id` | bigint | NO | 自增 | 主键 |
| `ticket_id` | bigint | NO | — | FK → `biz_ticket.id` |
| `reason` | varchar(32) | NO | — | amount_threshold / low_confidence / unknown / category_exception / injection_suspected |
| `status` | varchar(16) | NO | `pending` | pending / in_progress / done |
| `decision` | varchar(16) | NO | `''` | approved / rejected / modified |
| `note` | text | NO | `''` | 复核备注 |
| `assignee_id` | integer | YES | NULL | FK → `auth_user.id` |
| `created_at` | timestamptz | NO | now() | — |
| `updated_at` | timestamptz | NO | now() | 最后更新时间 |
| `decided_at` | timestamptz | YES | NULL | 完成时间 |

### 3.6 `biz_order_item`（订单行项目）

| 字段 | 类型 | 可空 | 默认 | 说明 |
|---|---|---|---|---|
| `id` | bigint | NO | 自增 | 主键 |
| `ticket_id` | bigint | NO | — | FK → `biz_ticket.id` |
| `order_item_id` | integer | NO | — | 行号（同一订单内唯一） |
| `product_id` | varchar(64) | NO | — | 商品 ID |
| `seller_id` | varchar(64) | NO | `''` | 卖家 ID（多卖家订单会混排） |
| `price` | numeric(12,2) | NO | — | 商品金额 |
| `freight_value` | numeric(12,2) | NO | 0 | 该行运费 |
| `shipping_limit_at` | timestamptz | YES | NULL | 平台要求的最晚发货时间 |

> 金额分摊的分母来自这里：`商品总额 = Σ price`、`运费总额 = Σ freight_value`。

### 3.7 `biz_payment`（支付流水）

| 字段 | 类型 | 可空 | 默认 | 说明 |
|---|---|---|---|---|
| `id` | bigint | NO | 自增 | 主键 |
| `ticket_id` | bigint | NO | — | FK → `biz_ticket.id` |
| `seq` | integer | NO | — | 支付序号（同一订单内唯一） |
| `payment_type` | varchar(32) | NO | — | credit_card / boleto / voucher / debit_card / not_defined |
| `installments` | integer | NO | 1 | 分期数 |
| `payment_value` | numeric(12,2) | NO | — | 该笔支付金额 |

**金额口径（重要）**：

- `订单实付 = Σ payment_value WHERE payment_type <> 'voucher'`
- `订单优惠 = Σ payment_value WHERE payment_type = 'voucher'`
- `Σ 全部支付 = Σ price + Σ freight_value`（已抽 200 单核对，平均差异 **0.00**，无单笔差异 > 1.00）

> 也就是说 Olist 的 `voucher` 行就是平台优惠，不需要额外的优惠表；这正是 W3 优惠分摊的真实数据来源。

### 3.8 `biz_product_attr`（商品属性）

| 字段 | 类型 | 可空 | 默认 | 说明 |
|---|---|---|---|---|
| `id` | bigint | NO | 自增 | 主键 |
| `product_id` | varchar(64) | NO | — | 商品 ID，**唯一** |
| `category` | varchar(64) | NO | `''` | Olist 葡语类目原名（如 `informatica_acessorios`） |
| `is_durable` | boolean | YES | NULL | 耐用品 True / 非耐用品 False / **未知 NULL** |
| `source` | varchar(16) | NO | `category_rule` | category_rule / manual / default |
| `updated_at` | timestamptz | NO | now() | — |

用途：条款 RF-1.2a 的窗口是「非耐用品 30 天 / 耐用品 90 天」，这个字段就是窗口的输入。
映射规则在 `apps/tickets/services/durability.py`（显式类目集合，改映射不用动判定引擎）。
当前：32,951 个商品里 **24,243 耐用品 / 6,212 非耐用品 / 2,496 未知**，覆盖 4,659 / 5,000 工单。

> 未知的（母婴、宠物、市场代发、服务类、无类目）保持 NULL，判定层会因此转人工，**不会默认成某个值**。

## 4. 索引（业务表，共 12 个）

| 表 | 索引名 | 定义 | 用途 |
|---|---|---|---|
| `biz_ticket` | `biz_ticket_pkey` | UNIQUE btree(id) | 主键 |
| `biz_ticket` | `biz_ticket_ticket_no_key` | UNIQUE btree(ticket_no) | 工单号唯一 |
| `biz_ticket` | `biz_ticket_order_no_02ffc0e7` | btree(order_no) | 按订单查工单 |
| `biz_ticket` | `biz_ticket_tenant_id_7da3bf0a` | btree(tenant_id) | 租户过滤 |
| `biz_ticket` | `idx_ticket_tenant_status` | btree(tenant_id, status) | 工作台列表默认查询 |
| `biz_ticket` | `idx_ticket_platform_country` | btree(platform, country) | 按平台/国家统计 |
| `biz_timeline_event` | `biz_timeline_event_ticket_id_f69bba85` | btree(ticket_id) | 取某工单时间线 |
| `biz_verdict` | `biz_verdict_ticket_id_key` | UNIQUE btree(ticket_id) | 1:1 保证 |
| `biz_rule` | `uniq_rule_id_version` | UNIQUE btree(rule_id, version) | 条款+版本唯一 |
| `biz_rule` | `biz_rule_rule_id_3035b704` | btree(rule_id) | 按条款查版本 |
| `biz_rule` | `idx_rule_scope` | btree(platform, country, status) | 规则检索的范围过滤 |
| `biz_review_task` | `idx_review_status` | btree(status, reason) | 复核队列按状态+原因筛 |
| `biz_order_item` | `uniq_item_per_ticket` | UNIQUE btree(ticket_id, order_item_id) | 同一订单行号唯一（幂等导入） |
| `biz_order_item` | `biz_order_item_ticket_id_536ccecd` | btree(ticket_id) | 按工单取行项目 |
| `biz_payment` | `uniq_payment_per_ticket` | UNIQUE btree(ticket_id, seq) | 同一订单支付序号唯一 |
| `biz_payment` | `biz_payment_ticket_id_9e39eded` | btree(ticket_id) | 按工单取支付流水 |

> 另有 Django 为 `CharField` 自动建的 `*_like` 索引（`varchar_pattern_ops`），共 5 个，服务于 `LIKE 'x%'` 查询，属框架行为。

## 5. 约束（12 个）

| 表 | 约束名 | 类型 | 定义 |
|---|---|---|---|
| `biz_ticket` | `biz_ticket_pkey` | PK | PRIMARY KEY (id) |
| `biz_ticket` | `biz_ticket_ticket_no_key` | UNIQUE | UNIQUE (ticket_no) |
| `biz_timeline_event` | `biz_timeline_event_ticket_id_f69bba85_fk_biz_ticket_id` | FK | ticket_id → `biz_ticket(id)`，DEFERRABLE INITIALLY DEFERRED |
| `biz_verdict` | `biz_verdict_ticket_id_3f2f421d_fk_biz_ticket_id` | FK | ticket_id → `biz_ticket(id)` |
| `biz_verdict` | `biz_verdict_ticket_id_key` | UNIQUE | UNIQUE (ticket_id) |
| `biz_rule` | `uniq_rule_id_version` | UNIQUE | UNIQUE (rule_id, version) |
| `biz_review_task` | `biz_review_task_ticket_id_af2df626_fk_biz_ticket_id` | FK | ticket_id → `biz_ticket(id)` |
| `biz_review_task` | `biz_review_task_assignee_id_470c855b_fk_auth_user_id` | FK | assignee_id → `auth_user(id)`（ON DELETE SET NULL） |
| `biz_order_item` | `uniq_item_per_ticket` | UNIQUE | UNIQUE (ticket_id, order_item_id) |
| `biz_order_item` | `biz_order_item_ticket_id_536ccecd_fk_biz_ticket_id` | FK | ticket_id → `biz_ticket(id)` |
| `biz_payment` | `uniq_payment_per_ticket` | UNIQUE | UNIQUE (ticket_id, seq) |
| `biz_payment` | `biz_payment_ticket_id_9e39eded_fk_biz_ticket_id` | FK | ticket_id → `biz_ticket(id)` |

> 其余 6 个为主键约束（`biz_timeline_event` / `biz_verdict` / `biz_rule` / `biz_review_task` / `biz_order_item` / `biz_payment`）。
> 注意：`status` / `liability` / `risk` 等枚举目前**只做应用层校验**（Django `TextChoices`），库层没有 CHECK 约束。要不要加 CHECK 见 §8 候选。

## 6. 迁移记录（`biz.django_migrations`，共 24 条）

| app | 迁移数 | 说明 |
|---|---|---|
| `tickets` | 3 | 建 Ticket / TimelineEvent / Verdict；补 OrderItem / Payment；补判定明细字段（status/actions/reply/trace…） |
| `rules` | 5 | 建 Rule；补 `is_placeholder`；补 `condition/priority/action/kind`；补 `grants_refund/critical`；补 `blocks_refund` |
| `tickets` | 5 | 建 Ticket/Timeline/Verdict；补 OrderItem/Payment；补判定字段；建 `ProductAttr`（商品耐用品属性） |
| `review` | 1 | 建 ReviewTask |
| `auth` | 12 | 框架 |
| `admin` | 3 | 框架 |
| `guardian` | 3 | 框架 |
| `contenttypes` | 2 | 框架 |
| `sessions` | 1 | 框架 |

迁移文件位置：`backend/apps/{tickets,rules,review}/migrations/0001_initial.py`。

## 7. `ai` schema（规划中，W5）

| 表 | 规划字段 | 用途 |
|---|---|---|
| `ai_eval_run` | id / started_at / model / prompt_version / metrics jsonb | 一次评估运行 |
| `ai_eval_case` | id / run_id / ticket_id / expected jsonb / actual jsonb / passed bool | 单条评估结果 |
| `ai_retrieval_log` | id / ticket_id / query / candidates jsonb / chosen jsonb / latency_ms | 检索可追溯 |

> 建表方式：FastAPI 侧用 SQLAlchemy + Alembic，`version_table_schema='ai'`，避免与 Django 的迁移历史冲突。

## 8. 待建索引 / 约束候选

| 候选 | 目的 | 触发条件 | 状态 |
|---|---|---|---|
| `biz_ticket(opened_at)` | 按时间范围查工单（月度报表、批量回放） | W1 导入后数据量 > 10 万 | 待评估 |
| `biz_rule(effective_from, effective_to)` | 取"某日生效"的规则版本 | W2 规则检索上量 | 待评估 |
| `biz_timeline_event(occurred_at)` | 时间线按时间排序/范围过滤 | 同上 | 待评估 |
| `biz_ticket` 部分索引 `WHERE status='manual'` | 复核队列只查待办 | 队列扫描变慢时 | 待评估 |
| `payload` / `calc_breakdown` 的 GIN 索引 | 按 JSON 字段查 | 出现实际查询需求再建 | 不着急 |
| `status` 等枚举的 CHECK 约束 | 库层兜底，防脏数据 | 出现一次写入脏值后 | 待讨论 |
| `biz_verdict.refund_amount` 索引 | 金额区间统计 | 报表需要时 | 待评估 |

> 规则：**先登记、再验证、后创建**；创建后把 SQL 和建它的迁移号一并补到 §4/§5，并加一行变更记录。

## 9. 变更记录

| 变更 |
|---|
| 初版：17 张表建成，5 张业务表全空；补记 12 个业务索引、12 个约束 |
| `seed_rules` 写入 10 条示例规则（`biz_rule` 10 行）；工单/时间线仍为空，等真实 Olist 导入 |
| 导入 Olist 5,000 单，`biz_ticket` 5,000 / `biz_timeline_event` 19,890；实测 116 条/秒 |
| 迁移 `rules.0002`：`biz_rule` 增加 `is_placeholder` 字段；10 条示例规则全部标记为占位（`active_real` = 0） |
| `import_rules` 导入 Shopee BR 公开政策 21 条真实规则（带 `source_url`，`is_placeholder=false`）；`no_source` 校验为 0 |
| 迁移 `tickets.0002`：新增 `biz_order_item`（5,631 行）与 `biz_payment`（5,199 行）；核对 200 单 `Σ(price+freight) == Σ支付`，平均差异 0.00 |
| 迁移 `rules.0003`：`biz_rule` 增加 `condition/priority/action/kind`；21 条真实规则全部结构化（14 judge / 3 procedure / 4 metric） |
| 迁移 `rules.0004`：`biz_rule` 增加 `grants_refund/critical`；5 条规则标为退款依据（RF-1.2a / 2a / 4b / 4c / 6a），RF-1.2a / RF-4a 标为关键资格规则；RF-4a 属期限规则，最终不构成退款依据 |
| 迁移 `tickets.0003`：`biz_verdict` 增加 `status/actions/advice/complaint/reply/facts_missing/trace/updated_at`；写入 3 条真实判定结果 |
| 迁移 `tickets.0004`：`biz_ticket` 增加 `buyer_message_source`；Olist 评论原文标 `real`（2,010 单），空留言工单补演示文本并标 `synthetic`（2,990 单） |
| 迁移 `tickets.0005`：新增 `biz_product_attr`（32,951 个商品，耐用品 24,243 / 非耐用品 6,212 / 未知 2,496），窗口规则改用商品属性作输入 |
| 新增规则 `SHOPEE-BR-RF-1.2a-EXPIRED`（超期拦截，effect=exempt、critical=true）；`RF-5b/RF-6b/RF-6c` 改为 procedure，不再被误判成"不符合退款"；规则总数 32（22 真实） |
| 迁移 `rules.0005`：`biz_rule` 增加 `blocks_refund`；新增 `RF-4a-EXPIRED`（未收到货超 30 天），并把 `RF-2d`（5 次未寄回）、`RF-1.2a-EXPIRED` 标为阻断规则；规则总数 33（23 真实） |
| 新增 `SHOPEE-BR-CAT-NO-REASON`（类目例外阻断，条件依赖 Neo4j 的 `category.blocked_types`）；规则总数 34（24 真实） |
| 迁移 `review.0002`：`biz_review_task` 增加 `updated_at`，状态扩展为 pending / in_progress / done；判定为 manual 时自动建任务 |
