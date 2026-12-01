# 04 · Redis

> 连接：`redis://:密码@127.0.0.1:6379/0`（容器 `cp-redis`，密码见 `infra/.env`）
> 版本：Redis **7-alpine**（`--appendonly yes`）
> 最后核对：见 §6 变更记录 —— **当前 59 个 key，全部是 embedding 缓存**（`dbsize = 59`）

## 1. 实际用在哪

| 用途 | 状态 | 说明 |
|---|---|---|
| **embedding 向量缓存** | ✅ 已实现 | `ai-service` 调 SiliconFlow 前先查缓存，避免同一文本重复付费 |
| Django 缓存 | ⚠️ 配置了，但没用到 | `settings.py` 配了 `RedisCache`，代码里没有任何 `cache.get/set` |
| Celery broker | ⚠️ 配置了，但没任务 | `CELERY_BROKER_URL` 指向 Redis，项目里没有 `@shared_task` |
| 限流 / 分布式锁 / 判定快照 | ❌ 未实现 | 见 §3 规划表 |

实测：

```text
dbsize = 59
cp:emb:api:BAAI/bge-m3:bec5a1a6…   TTL ≈ 85800s（≈ 24 小时）
```

**Redis 不是判定链路的硬依赖**：`embedder.py` 里连不上 Redis 会自动关闭缓存（`self._redis = None`），检索照常工作，只是变慢、多花 API 费用。

## 2. Key 命名规范

```
cp:{domain}:{biz_key}[:{version}]
```

- 统一 `cp:` 前缀，方便与其它项目共享实例时区分；
- `domain` 用小写单词：`emb` / `verdict` / `rulever` / `rl` / `lock`；
- **所有 key 必须设 TTL**（分布式锁用 `SET NX EX` 自带过期）；
- 值统一 JSON / 字符串，不存二进制大对象。

## 3. Key 清单

| Key 模式 | 类型 | 内容 | TTL | 状态 |
|---|---|---|---|---|
| `cp:emb:{backend}:{model}:{sha1(text)}` | string | 文本向量（JSON 数组） | 86400s | **已实现**（AI 服务） |
| `cp:verdict:{ticket_id}:{rule_version}` | string(JSON) | 判定结果快照 | 300s | 规划（避免重复判定，注意先脱敏） |
| `cp:rulever:{platform}:{country}:{yyyymmdd}` | string | 当日生效规则版本 | 3600s | 规划 |
| `cp:rl:{tenant_id}:{window}` | string(int) | 窗口内调用计数 | 60s | 规划（租户限流） |
| `cp:lock:ticket:{ticket_id}` | string | 随机 token（SET NX EX 30） | 30s | 规划（防并发判定） |

> 新增 key 前先在这张表登记（模式 / TTL / 用途），实现后把状态改成"已实现"。

## 4. 库划分

| DB | 用途 | 现状 |
|---|---|---|
| `0` | 缓存 + Celery broker | 实际都在这里（`REDIS_URL` 指向 `/0`） |
| `1` | 预留给 Celery，避免 `FLUSHDB` 误伤 | 未使用 |

> 如果以后真的启用 Celery，应把 broker 指到 `/1`，与缓存隔离。

## 5. 内存与淘汰

当前容器只有 `--appendonly yes --requirepass …`，**未设 `maxmemory`**，默认 `noeviction`。数据量上来后建议：

| 配置 | 建议值 | 理由 |
|---|---|---|
| `maxmemory` | `512mb` | 缓存不该无上限增长 |
| `maxmemory-policy` | `volatile-lru` | key 都有 TTL，淘汰最久未用的即可 |
| `appendonly` | `yes` | 保留 |

## 6. 调试

```powershell
docker exec cp-redis redis-cli -a <密码> --no-auth-warning dbsize
docker exec cp-redis redis-cli -a <密码> --no-auth-warning --scan --pattern 'cp:*'
docker exec cp-redis redis-cli -a <密码> --no-auth-warning ttl cp:emb:api:BAAI/bge-m3:...
```

清空需谨慎：`FLUSHDB` 只清当前库，`FLUSHALL` 连 Celery 数据一起清，**不要用**。

## 7. 变更记录

| 变更 |
|---|
| 初版：确定 `cp:` 前缀规范与 5 类 key（均未实现，0 key） |
| 实现 embedding 缓存 `cp:emb:{backend}:{model}:{sha1}`，TTL 24h；检索重建后累计 59 个 key |
| 更正库划分描述：Django 缓存与 Celery broker 当前都指向 db 0（而非文档原先写的 db 1） |
