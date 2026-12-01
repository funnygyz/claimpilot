# 凭据与 .env 说明

## 三份 .env，一套密码

| 文件 | 谁读 | 作用 |
|---|---|---|
| `infra/.env` | `docker compose` | 决定容器**创建时**的数据库/Redis/Neo4j 密码 |
| `backend/.env` | Django | 连 PG、连 Redis、调 AI 服务 |
| `ai-service/.env` | FastAPI | 连 PG（ai schema）、Milvus、Neo4j、Redis、LLM |

**三份必须用同一套值**，否则会出现"Django 能连、AI 服务连不上"这种诡异问题。

## 字段对照

| 变量 | 出现在 | 说明 |
|---|---|---|
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | infra、backend | 容器初始化时创建；`POSTGRES_DB=claimpilot` 固定 |
| `DATABASE_URL` | ai-service | `postgresql+psycopg://用户:密码@127.0.0.1:5432/claimpilot` |
| `REDIS_PASSWORD` | infra | 传给 `redis-server --requirepass` |
| `REDIS_URL` | backend、ai-service | `redis://:密码@127.0.0.1:6379/0`（注意冒号前为空用户名） |
| `NEO4J_PASSWORD` | infra | `NEO4J_AUTH=neo4j/密码` |
| `NEO4J_URI` / `NEO4J_USER` | ai-service | `bolt://127.0.0.1:7687`，用户固定 `neo4j` |
| `MILVUS_URI` | ai-service | 开发环境无鉴权，`http://127.0.0.1:19530` |
| `DJANGO_SECRET_KEY` | backend | 脚本随机生成 50 位，不要复用别人的 |
| `LLM_API_KEY` / `EMBEDDING_API_KEY` | ai-service | 可留空；需要真实模型时必须填（本地 hash embedding 不需要） |

## 开发默认值（仅本机）

```
用户: claimpilot
密码: claimpilot      # PG / Redis 共用
Neo4j: neo4j / claimpilot
```

> 这是开发默认值，**必须由用户确认**才能使用。端口只监听本机，但仍不该带到任何线上环境。

## 改密码为什么要重建数据卷

PostgreSQL、Neo4j 的密码**只在数据卷首次初始化时写入**。改了 `infra/.env` 再 `docker compose up -d` 不会生效，会一直用旧密码。

两条路：

**A. 改密码 + 重建（推荐，干净的开发环境）**

```powershell
cd infra
docker compose down -v          # 必须用户确认：数据会清空
# 改 infra/.env、backend/.env、ai-service/.env 三处
cd ..
.\scripts\up-infra.ps1
cd backend
.\.venv\Scripts\python.exe manage.py migrate
```

**B. 不删数据，进容器改**

```powershell
# PostgreSQL
docker exec -it cp-postgres psql -U claimpilot -c "ALTER USER claimpilot WITH PASSWORD '新密码';"

# Redis（改配置文件后重启）
docker exec -it cp-redis redis-cli -a 旧密码 CONFIG SET requirepass 新密码

# Neo4j
docker exec -it cp-neo4j cypher-shell -u neo4j -p 旧密码 "ALTER CURRENT USER SET PASSWORD FROM '旧密码' TO '新密码';"
```

改完记得同步三份 `.env`，并重启对应服务。

## 安全约定

- `.env` 已在 `.gitignore` 里，**不要** `git add -f`。
- 回复里展示密码一律用 `***`；需要用户核对时只说"长度 N 位"。
- 不要把 `.env` 内容贴进 issue / 截图 / 聊天记录。
- 上线前换成强密码，并且不要让容器端口直接暴露到公网（本项目 dev 阶段绑 `0.0.0.0` 只是为了宿主机访问）。
