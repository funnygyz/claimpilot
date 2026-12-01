# MCP 工具

> MCP（Model Context Protocol）是一套让 AI 客户端调用外部工具的协议。
> 这个项目把「判定 / 查工单 / 查条款 / 看复核队列」暴露成 5 个工具，
> 任何支持 MCP 的客户端（Claude Desktop、DSH、Cursor…）都能直接调用。

## 1. 工具清单

| 工具 | 参数 | 返回 |
|---|---|---|
| `judge_ticket` | `ticket_id`、可选 `assume` | 判定状态、责任、应退金额、引用条款、话术、trace_id |
| `get_ticket` | `ticket_id` | 买家留言、时间线、行项目、支付、商品类目 |
| `search_rules` | `query`、`top_k` | 混合检索命中的条款（含片段与分数） |
| `get_rule` | `rule_id`、可选 `version` | 规则全文、DSL 条件、效果标记、来源链接 |
| `list_review_tasks` | `status`、`limit` | 人工复核队列 |

## 2. 启动

```powershell
cd <repo>/ai-service

# stdio（客户端拉起的标准方式）
.\.venv\Scripts\python.exe -m app.mcp_server

# 本地 HTTP（调试用，默认 127.0.0.1:8002）
.\.venv\Scripts\python.exe -m app.mcp_server --http --port 8002
```

依赖：`fastmcp>=2.0`（已写入 `ai-service/pyproject.toml`）。

## 3. 客户端配置

Claude Desktop 的 `claude_desktop_config.json`：

```json
{
  "mcpServers": {
    "claimpilot": {
      "command": "<repo>/ai-service/.venv/Scripts/python.exe",
      "args": ["-m", "app.mcp_server"],
      "cwd": "<repo>/ai-service"
    }
  }
}
```

> `cwd` 必须是 `ai-service`，否则读不到 `.env`（数据库、Milvus、LLM 的配置都在里面）。

## 4. 可以这样问

```
帮我判断工单 91 该不该退，依据是哪一条？
5000 单里有没有待人工复核的？
"发错货运费谁承担" 对应哪条规则？把原文给我看。
工单 11 的买家说了什么？时间线是什么样？
```

## 5. 安全边界

| 项 | 说明 |
|---|---|
| **不写业务库** | `judge_ticket` 只计算并返回结果，不写 `biz_verdict`；写库由 Django 工作台负责 |
| **只读队列** | `list_review_tasks` 只查，不改状态；领取/结论走工作台 API |
| **无鉴权** | MCP 服务本身不做鉴权，靠客户端在本机拉起；HTTP 模式只绑 `127.0.0.1` |
| **有成本** | 每次 `judge_ticket` 会调用两次 LLM（抽取 + 话术），会产生 token 费用 |

## 6. 实现与测试

- 服务：`ai-service/app/mcp_server.py`
- 测试：`ai-service/tests/test_mcp.py`（工具注册、规则查询、检索截断），4 条
- 冒烟结果（真实调用）：工单 11 → `eligible / seller / 35.95 BRL / auto`，检索命中 `RF-5a/RF-5b`，复核队列 1 条待处理
