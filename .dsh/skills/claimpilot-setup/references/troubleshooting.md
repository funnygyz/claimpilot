# 排错手册

按"现象 → 原因 → 处理"查。处理命令凡是涉及删除或联网，执行前都要向用户确认。

## 1. 端口被占用（5432 / 6379）

**现象**：`docker compose up -d` 报 `port is already allocated`，或容器起来又退出。

**原因**：本机原本装过 PostgreSQL / Redis（例如 WSL 里 `apt install postgresql`）。

**处理**：

```powershell
# 看谁占了
Get-NetTCPConnection -State Listen -LocalPort 5432 | Select-Object OwningProcess
Get-Process -Id <pid>

# WSL 里的旧服务
wsl -u root systemctl stop postgresql redis-server
wsl -u root systemctl disable postgresql redis-server
```

## 2. Docker 引擎没启动

**现象**：`docker info` 报 `failed to connect to the docker API`。

**处理**：打开 Docker Desktop，等托盘图标变绿（约 30–60 秒），再重跑。

## 3. Docker Hub 拉不动

**现象**：`failed to resolve reference "docker.io/library/xxx"`，或长时间卡在 `Pulling fs layer`。

**原因**：`registry-1.docker.io` 被 DNS 污染（曾解析到 `31.13.95.18`）。

**处理**：走镜像站拉取后 retag，容器配置不用改。

```powershell
# 以 postgres 为例
docker pull docker.m.daocloud.io/library/postgres:16-alpine
docker tag  docker.m.daocloud.io/library/postgres:16-alpine postgres:16-alpine

# 备选镜像站：docker.1ms.run / hub.rat.dev / docker.1panel.live
```

Milvus / minio 同理，前缀换成镜像站域名即可（`milvusdb/milvus:v3.0.2` → `docker.m.daocloud.io/milvusdb/milvus:v3.0.2`）。

## 4. Milvus 起来但写不进去

**现象**：插入返回成功，但 `flush` 永远不返回；日志出现 `Unsupported storage type: minio`。

**原因**：给 `milvus:3.x` 加了 `COMMON_STORAGETYPE=minio`，3.x 的 StorageV2 不认这个值。

**处理**：删掉该环境变量，清空三个卷后重启（数据会丢，开发环境可接受）。

```powershell
cd <repo>\infra
docker compose down
docker volume rm claimpilot_milvus_data claimpilot_etcd_data claimpilot_minio_data
cd <repo>
.\scripts\up-infra.ps1
```

## 5. `.ps1` 报"字符串缺少终止符"

**原因**：PowerShell 5.1 按 GBK 解析无 BOM 的 UTF-8 脚本，中文把引号吃掉了。

**处理**：脚本另存为 **UTF-8 with BOM**。

```powershell
$f = '.\script.ps1'
$t = [System.IO.File]::ReadAllText($f, [System.Text.Encoding]::UTF8)
[System.IO.File]::WriteAllText($f, $t, (New-Object System.Text.UTF8Encoding($true)))
```

## 6. `uv sync` 卡在下载 Python

**现象**：`Downloading cpython-3.12.x ...` 很慢。

**处理**：用本机已有的 3.12，避免再下：

```powershell
uv venv .venv --python 3.12
# 或直接指定本机解释器路径
uv venv .venv --python C:\path\to\python.exe
```

也可以用 `UV_PYTHON_INSTALL_MIRROR` 指向国内镜像。

## 7. `npm install` 很慢

```powershell
npm config set registry https://registry.npmmirror.com
npm install
```

## 8. Django 连的不是 PostgreSQL

**现象**：`manage.py migrate` 很快，但 `docker exec cp-postgres psql -c '\dt biz.*'` 里没表。

**原因**：`backend/.env` 不存在或缺 `POSTGRES_DB`，settings 自动回退 SQLite。

**处理**：确认 `backend/.env` 存在且有三项 `POSTGRES_*`，然后重跑 migrate；旧 `db.sqlite3` 可以删（先确认）。

## 9. 认证失败

| 报错 | 原因 | 处理 |
|---|---|---|
| `password authentication failed for user "claimpilot"` | 容器用旧密码初始化过，或三份 .env 不一致 | 按 `credentials.md` 重建卷，或进容器 ALTER USER |
| `NOAUTH Authentication required`（Redis） | `REDIS_URL` 少了密码段 | 格式必须是 `redis://:密码@host:6379/0` |
| `Neo.ClientError.Security.Unauthorized` | `NEO4J_PASSWORD` 与容器初始化值不一致 | 同上，重建卷或改密码 |

## 10. `verify-all.ps1` 有 FAIL

按输出里的检查项名对照：

- `PostgreSQL biz|N` → 迁移没跑或 schema 没建：`manage.py migrate`、检查 `infra/init/01_schemas.sql` 是否挂载；
- `Milvus healthz` → 容器没起或端口不对：`docker logs cp-milvus`；
- `Django→PG/Redis` → `.env` 没生效，注意要在 `backend/` 目录下执行；
- `LangGraph 图` → `ai-service` 依赖没装全：`uv sync --extra dev`。

## 11. 前端起不来

| 现象 | 处理 |
|---|---|
| `vite: not found` | `npm install` 没跑完 |
| 页面空白、控制台 404 | 后端没起，或 `vite.config.ts` 的 proxy 没生效 |
| 端口 5173 被占 | `npm run dev -- --port 5174` |
