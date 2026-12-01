---
name: claimpilot-setup
description: 用于刚 clone 了 ClaimPilot 仓库、需要在本机安装依赖、生成 .env 凭据、启动 PostgreSQL/Redis/Milvus/Neo4j 数据基座、跑数据库迁移与自检，或搭建失败后排查的场景。也用于确认"环境是否装好"。任何安装、下载、删除动作都必须先取得用户确认，数据库账号密码必须由用户拍板。
---

# ClaimPilot 环境搭建

目标：让一个没接触过本项目的开发者，在 20 分钟内把项目跑起来；跑不起来时能定位到具体哪一步。

## 0. 动手前先确认三件事

1. **当前目录是 ClaimPilot 根目录**：应能看到 `backend/pyproject.toml`、`ai-service/pyproject.toml`、`infra/docker-compose.yml`、`web/package.json`。不是就先 `cd` 到仓库根。
2. **脚本位置**：环境相关脚本在 `<repo>\scripts\setup\`（`check-env` / `init-env` / `reset-data`），其余工具在 `<repo>\scripts\`。本文件只讲**什么时候跑、跑之前要确认什么**，命令细节以脚本为准。
3. **平台**：Windows 走 PowerShell 脚本；macOS / Linux 按 `references/requirements.md` 里的手动命令执行，逻辑相同。

## 1. 安全规则（硬性，先于一切操作）

| 动作 | 是否必须先确认 | 确认方式 |
|---|---|---|
| 联网下载：`uv sync` / `npm install` / `docker pull` / `winget install` | **必须** | 先展示完整命令 + 预估体积与耗时，再问用户 |
| 删除或覆盖：`docker compose down -v`、删数据卷、覆盖 `.env`、删 `.venv` | **必须**，且要说明会丢什么 | 二次确认，默认选项给"取消" |
| 设定数据库账号密码 | **必须** | 让用户给值，或明确同意使用开发默认值 |
| 只读检查：版本、端口、容器状态、磁盘 | 不需要 | 直接执行 |

- **凭据不能替用户拍板**：`claimpilot/claimpilot` 只是开发默认值，必须让用户确认或替换。
- **不要在回复、日志、命令回显里出现明文密码**，输出时用 `***` 遮挡。
- 用户拒绝某一步时，记为"已跳过"，继续做后面能做的，不要反复追问同一件事。

## 2. 阶段 0：环境体检（只读，先跑）

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "<repo>\scripts\setup\check-env.ps1"
```

脚本会报告：工具是否安装及版本、端口占用、磁盘余量、是否已有 venv / node_modules / 容器。
读结果决定跳过哪些阶段。缺失项按 `references/requirements.md` 给安装建议（**安装前必须确认**）。

判定基线：

| 工具 | 最低版本 | 缺失后果 |
|---|---|---|
| Python | 3.12（3.13 也可，但部分 AI 轮子缺） | 后端/ai-service 依赖装不上 |
| uv | 0.5+ | 可用 venv + pip 替代，只是慢 |
| Node / npm | 20 / 10 | 前端起不来 |
| Docker Desktop | 24+ | 四个数据服务全起不来 |
| Git | 任意 | 只影响拉代码，不影响运行 |

## 3. 阶段 1：确认凭据并生成 .env

先用一次 `ask_user_question` 问清三个密码与一个用户名，选项给「用开发默认值」和「我自己填」。拿到值后：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "<repo>\scripts\setup\init-env.ps1" `
  -DbUser claimpilot -DbPassword '<用户给的值>' -RedisPassword '<...>' -Neo4jPassword '<...>'
```

- 已存在 `.env` 时脚本会**拒绝覆盖**；确实要改先删或加 `-Force`（加之前确认）。
- 只想看会写什么：加 `-DryRun`，只打印不落盘。
- 脚本会校验 `.gitignore` 是否忽略了 `.env`，没忽略要提醒用户补。
- 三个文件必须用同一套密码，字段含义与改密流程见 `references/credentials.md`。

## 4. 阶段 2：安装依赖（需确认）

| 服务 | 命令（在对应目录） | 体积 / 耗时 |
|---|---|---|
| backend | `uv sync --all-extras` | ~90 MB / 1 分钟 |
| ai-service | `uv sync --extra dev` | ~550 MB / 1–2 分钟 |
| web | `npm install` | ~175 MB / 1 分钟 |

- 没有 uv：`irm https://astral.sh/uv/install.ps1 | iex`（需确认），或退回 `python -m venv .venv` + `pip install -e .`。
- ai-service **刻意不装** `local-embedding`：会拖进 2 GB 的 torch，embedding 一律走 API。

## 5. 阶段 3：启动数据基座（需确认，会拉镜像）

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "<repo>\scripts\up-infra.ps1"
```

该脚本会：`infra/.env` 不存在则生成 → `docker compose up -d` → 冒烟检查。**不要绕过它直接敲 `docker compose up -d`**，否则会漏掉 `.env` 生成与冒烟。

六个容器：`cp-postgres` / `cp-redis` / `cp-etcd` / `cp-minio` / `cp-milvus` / `cp-neo4j`，镜像合计约 5 GB。
- 首次会联网拉取；Docker Hub 不通时按 `references/troubleshooting.md` 走镜像站。
- `docker compose ps` 应全部 `healthy`；Milvus 首次启动约 60–90 秒。

## 6. 阶段 4：迁移与自检

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py createsuperuser    # 交互式，建议让用户自己敲
```

再跑一键自检：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "<repo>\scripts\verify-all.ps1"
```

期望 `PASS=17 FAIL=0`。出现 FAIL 时，把对应失败项和 `references/troubleshooting.md` 的条目一起给用户，**不要擅自改配置**。

需要更严格的自检（可选，约 10 秒）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "<repo>\scripts\check-quality.ps1"
```

它会跑双端单测 + 判定评测（门槛 90%），失败会以非零退出码结束。

## 7. 阶段 5：交付信息

| 入口 | 地址 |
|---|---|
| Vue 工作台 | http://127.0.0.1:5173 |
| Django API | http://127.0.0.1:8000/api/health/ |
| Django Admin | http://127.0.0.1:8000/admin/ |
| FastAPI AI 服务 | http://127.0.0.1:8001/ai/health |
| Neo4j Browser | http://127.0.0.1:7474 |

日常开发用 `.\scripts\dev.ps1` 一次起三个服务。下一步导入数据：

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py import_olist `
  --orders ..\data\raw\olist_orders_dataset.csv `
  --reviews ..\data\raw\olist_order_reviews_dataset.csv `
  --items ..\data\raw\olist_order_items_dataset.csv `
  --payments ..\data\raw\olist_order_payments_dataset.csv --limit 5000
```

## 8. 常见失败

按 `references/troubleshooting.md` 查。最高频三条：

1. **端口被占**（5432 / 6379）——本机已有 PostgreSQL / Redis 在跑；
2. **Docker 没启动或镜像拉不下来**——先开 Docker Desktop，或换镜像站再 retag；
3. **`.ps1` 中文乱码、报"字符串缺少终止符"**——脚本必须存成 UTF-8 with BOM。

## 9. 重置环境（危险动作）

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "<repo>\scripts\setup\reset-data.ps1" -ConfirmDestroy
```

会删掉六个容器的数据卷（所有数据库数据 + 向量库集合）。执行前必须向用户复述后果并拿到明确同意；不想删卷就加 `-KeepVolumes`。
