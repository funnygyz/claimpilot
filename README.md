# ClaimPilot · 售后判官

> 跨境电商售后纠纷判定服务 —— 把「责任判定 + 退款金额 + 多语言处置」从依赖老员工经验，变成可复现、可审计的决策系统。

- **状态**：核心链路可运行（检索 → 判定 → 金额 → 编排 → 工作台 → 结果落库）
- **一句话**：输入一条纠纷工单，输出责任判定、依据条款、退款金额（含优惠分摊）、买家母语话术、风险等级与是否需要人工审批

---

## 1. 它解决什么问题

跨境卖家的售后运营，痛的从来不是"回复慢"，而是**判错**：

- 该退的没退 → 纠纷率上升、店铺评分掉；
- 不该退的退了 → 利润被吃掉；
- 同样的问题，老员工和新员工判得不一样 → 无法管理。

系统把这件事拆成两半：**理解人话交给模型，算时间和钱交给代码**。

---

## 2. 目录结构与快速开始

```
ClaimPilot/
├── README.md                    # 本文件：项目索引与阅读路径
├── ClaimPilot-架构图.png        # 系统架构图
├── .gitignore
├── .github/workflows/ci.yml     # CI：双端测试 + 判定评测门禁
├── .dsh/skills/claimpilot-setup/ # 环境搭建 skill（策略 + 参考文档）
├── backend/                     # Django 5 工作台（biz schema）
│   ├── config/                  # settings / urls / wsgi / asgi
│   └── apps/{accounts,tickets,rules,review}/
├── ai-service/                  # FastAPI + LangGraph（ai schema）
│   ├── app/{api,graph,engine,retrieval,llm,security}/
│   └── tests/  scripts/  evals/  # 单测、评测与运维脚本
├── web/                         # Vue 3 + Element Plus 工作台
│   └── src/{api,router,stores,views}/
├── infra/                       # docker-compose：pg / redis / milvus / neo4j
├── scripts/                     # up-infra / dev / verify-all / check-quality / inspect
│   └── setup/                   # check-env / init-env / reset-data
├── docs/
│   ├── 规则来源.md               # 24 条真实规则的出处、映射、译文与缺口
│   ├── 安全治理.md               # 威胁模型与四道控制（注入/PII/鉴权/引用）
│   ├── 审批流.md                 # 转人工规则、状态机与复核 API
│   ├── MCP工具.md                # 把判定能力暴露成 MCP 工具
│   ├── 演示手册.md               # 截图 + 流程图版演示脚本
│   ├── 检索评测.md               # Recall@5 / MRR（四种检索模式）
│   ├── 判定评测.md               # 15 条判定用例与 90% 门禁
│   ├── diagrams/                # 判定流水线 / 审批状态机 / MCP 拓扑
│   ├── data-model/              # PG / Milvus / Neo4j / Redis 结构
│   └── screenshots/             # 工作台截图
└── tools/                       # 架构图、演示流程图生成脚本
```

**快速开始**：

```powershell
.\scripts\up-infra.ps1        # 0. 数据基座：docker compose 起 6 个容器 + 自动冒烟
cd backend
.\.venv\Scripts\Activate.ps1
python manage.py migrate      # 1. 建表（写入 biz schema）
cd ..
.\scripts\dev.ps1             # 2. 一键起 Django :8000 / FastAPI :8001 / Vue :5173
```

**数据基座现状**（全部在 Docker，`infra/docker-compose.yml`）：

| 服务 | 版本 | 容器 | 连接 |
|---|---|---|---|
| PostgreSQL | 16.16-alpine | `cp-postgres` | `claimpilot/claimpilot`，schema `biz` / `ai` |
| Redis | 7-alpine | `cp-redis` | 密码 `claimpilot` |
| Milvus | 3.0.2 | `cp-milvus`（+ `cp-etcd` / `cp-minio`） | http://127.0.0.1:19530 |
| Neo4j | 5.26-community | `cp-neo4j` | bolt://127.0.0.1:7687，`neo4j/claimpilot` |

| 入口 | 地址 |
|---|---|
| 工作台 | http://127.0.0.1:5173 |
| Django API | http://127.0.0.1:8000/api/health/ |
| Admin（复核队列/规则维护） | http://127.0.0.1:8000/admin/ |
| AI 服务 | http://127.0.0.1:8001/ai/health |
| Neo4j Browser | http://127.0.0.1:7474 |

### 第一次跑这个项目？（新手通道）

仓库内置了 DSH skill **`claimpilot-setup`**（`.dsh/skills/claimpilot-setup/`）：在 DSH 里打开本仓库，直接说"帮我把环境装起来"或"为什么起不来"，agent 会自动加载它。

- 先跑**只读体检**（`scripts/setup/check-env.ps1`）：工具版本、端口占用、磁盘、已有依赖，一项项报给你；
- 装依赖、拉镜像、删数据这类动作，**都会先给你看命令并等你确认**才执行；
- 数据库账号密码**由你确认**（默认 `claimpilot/claimpilot` 只是开发值）；
- 清空数据必须显式 `-ConfirmDestroy`，否则脚本直接拒绝。

> 用 Cursor / Claude Code 等其他工具？让它读 `.dsh/skills/claimpilot-setup/SKILL.md` 即可，规则写在里面。
> 项目根目录按**最近的 `.git` 目录**识别；本仓库自带 `.git`，克隆下来即可用。

---

## 3. 怎么读（10 分钟版）

| 顺序 | 看哪里 | 你会得到 |
|---|---|---|
| 1 | §1 它解决什么问题 | 用户是谁、为什么"判错"比"回复慢"更痛 |
| 2 | 架构图 + §4 技术栈 | 分层设计与关键取舍 |
| 3 | [docs/规则来源.md](docs/规则来源.md) | 规则从哪来、怎样变成可执行条件 |
| 4 | [docs/data-model](docs/data-model/README.md) | 每类存储的真实结构（表/索引/约束/集合/节点/key） |
| 5 | `ai-service/app/engine/` | 判定、金额、Facts 的纯函数实现（可单测） |

---

## 4. 技术栈速览

| 层 | 技术 |
|---|---|
| 前端 | Vue 3 + Vite + TypeScript + Element Plus + Pinia |
| 工作台后端 | **Django 5 + DRF**（Admin 管理规则与基础数据） |
| AI 服务 | **FastAPI** + Pydantic v2（内网 token 调用） |
| AI 编排 | **LangGraph**（8 节点状态机：加载 → 抽取 → Facts → 检索 → 判定 → 金额 → 话术 → 分流） |
| 检索 | **Milvus 3.x**（稠密 + BM25 + RRF + 精排 + 检索前过滤）、**Neo4j**（类目例外，支持父类目继承） |
| 协议 | **FastMCP 4**（5 个工具：判定 / 工单 / 检索 / 规则 / 复核队列） |
| 评估 | 15 条确定性判定用例 + 检索 Recall@5 / MRR + 90% 门禁 |
| 部署 | Docker Compose 六容器（PG 16 / Redis 7 / Milvus 3.0 / Neo4j 5.26）+ Nginx 配置 + GitHub Actions |

---

## 5. 四个"一句话"设计判断

1. **LLM 只占 8 个节点里的 2 个**——投诉理解与话术生成；时间线、判定、金额全是纯代码。
2. **退款金额不能由模型决定**——规则引擎算，且每笔可展开计算式、可对账。
3. **买家留言是不可信输入**——指令隔离 + 注入检测 + 工具白名单（金额参数只能由引擎产出）。
4. **高风险单强制人工**——三档分流：自动 / 建议 / 强制审批，全部留审计。

---

## 6. 文档与图表

- 架构图可用 `python tools/draw_claim_arch.py` 重新生成；演示流程图用 `python tools/draw_demo_diagrams.py`；
- 规则条款与出处见 [`docs/规则来源.md`](docs/规则来源.md)，数据结构见 [`docs/data-model/`](docs/data-model/)；
- 安全边界、检测项与已知局限见 [`docs/安全治理.md`](docs/安全治理.md)；
- 转人工规则与复核状态机见 [`docs/审批流.md`](docs/审批流.md)；
- 给 AI 客户端调用的工具见 [`docs/MCP工具.md`](docs/MCP工具.md)；
- 检索与判定评测结果见 [`docs/检索评测.md`](docs/检索评测.md)、[`docs/判定评测.md`](docs/判定评测.md)；
- 演示脚本与素材清单见 [`docs/演示手册.md`](docs/演示手册.md)。
