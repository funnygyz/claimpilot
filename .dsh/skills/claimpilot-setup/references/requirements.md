# 依赖清单与安装命令

## 版本矩阵

| 工具 | 最低 | 推荐 | 本机实测 | 用途 |
|---|---|---|---|---|
| Python | 3.12 | 3.12.x | 3.12.13（uv 托管） | 两个后端服务 |
| uv | 0.5 | 最新 | 0.9+ | venv 与依赖安装 |
| Node.js | 20 | 20 LTS | 20.13.1 | 前端构建 |
| npm | 10 | 随 Node | 10.5.2 | 前端依赖 |
| Docker Desktop | 24 | 最新 | 29.8.2 | 四个数据服务 |
| Git | 任意 | 最新 | 2.49 | 拉代码 |

Python 3.13 也能装，但部分 AI 轮子（如 `tokenizers`、`grpcio` 的特定版本）可能没有预编译包，容易卡在编译。**优先 3.12**。

## Windows 安装命令（全部需用户确认后再执行）

```powershell
# uv（会顺带管理 Python，推荐）
irm https://astral.sh/uv/install.ps1 | iex

# Node.js LTS
winget install OpenJS.NodeJS.LTS

# Docker Desktop
winget install Docker.DockerDesktop

# Git
winget install Git.Git
```

安装完记得**重开终端**，否则 PATH 不生效。

## 没有 uv 的降级路径

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

cd ..\ai-service
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

`pip install -e .` 读取的是 `pyproject.toml` 里的 `[project.dependencies]`，效果与 `uv sync` 接近，但没有锁文件，版本可能漂移。

## macOS / Linux

```bash
# uv
curl -LsSf https://astral.sh/uv/install.sh | sh

# Node（推荐用 nvm 或 fnm）
brew install node@20        # macOS
sudo apt install nodejs npm # Ubuntu（仓库版本可能偏低，必要时用 NodeSource）

# Docker：macOS 装 Docker Desktop；Ubuntu 装 docker-ce + docker compose plugin

# 依赖
cd backend && uv venv .venv --python 3.12 && uv sync --all-extras
cd ../ai-service && uv venv .venv --python 3.12 && uv sync --extra dev
cd ../web && npm install
```

macOS/Linux 上 `.venv` 的可执行文件在 `.venv/bin/`，不是 `.venv\Scripts\`。

## 体积与耗时参考

| 步骤 | 下载量 | 耗时（100 Mbps） |
|---|---|---|
| `uv sync --all-extras`（backend） | ~90 MB | ~1 分钟 |
| `uv sync --extra dev`（ai-service） | ~550 MB | 1–2 分钟 |
| `npm install`（web） | ~175 MB | ~1 分钟 |
| `docker compose up -d`（首拉） | ~5 GB | 10–30 分钟（取决于网速） |

> Milvus 镜像单独就 2.19 GB，是最大的一块。网络差时优先用镜像站，见 `troubleshooting.md`。

## 不需要装的东西

- **PostgreSQL / Redis / Neo4j / Milvus** 都不用装，全部跑在容器里。
- **sentence-transformers / torch** 不用装：Embedding 走 API（`ai-service` 的 `local-embedding` 是可选项，2 GB+）。
- **中文分词器、OCR** 暂不需要，当前只处理结构化订单数据。
