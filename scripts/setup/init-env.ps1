# 生成三个 .env（backend / ai-service / infra），保证凭据一致。
# 用法：
#   .\init-env.ps1                       # 用开发默认值
#   .\init-env.ps1 -DbPassword 'xxx' -RedisPassword 'xxx' -Neo4jPassword 'xxx'
#   .\init-env.ps1 -DryRun               # 只打印，不写文件
#   .\init-env.ps1 -Force                # 覆盖已存在的 .env（危险）
param(
    [string]$DbUser = 'claimpilot',
    [string]$DbPassword = 'claimpilot',
    [string]$RedisPassword = 'claimpilot',
    [string]$Neo4jPassword = 'claimpilot',
    [switch]$Force,
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$scriptDir = Split-Path -Parent $PSCommandPath
$repo = $scriptDir
for ($i = 0; $i -lt 8; $i++) {
    if (Test-Path (Join-Path $repo 'infra\docker-compose.yml')) { break }
    $parent = Split-Path -Parent $repo
    if (-not $parent) { break }
    $repo = $parent
}
if (-not (Test-Path (Join-Path $repo 'infra\docker-compose.yml'))) {
    throw '没有找到仓库根（infra/docker-compose.yml），请在 ClaimPilot 目录内运行'
}

function New-Secret([int]$len = 50) {
    $chars = [char[]](48..57 + 65..90 + 97..122)
    -join (1..$len | ForEach-Object { $chars | Get-Random })
}
$djangoKey = New-Secret 50

$backendEnv = @"
# 由 claimpilot-setup skill 生成，请勿提交到 Git
DJANGO_SECRET_KEY=$djangoKey
DJANGO_DEBUG=1
DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost,testserver
DJANGO_ENV=dev

POSTGRES_DB=claimpilot
POSTGRES_USER=$DbUser
POSTGRES_PASSWORD=$DbPassword
POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=5432

REDIS_URL=redis://:$RedisPassword@127.0.0.1:6379/0

AI_SERVICE_BASE_URL=http://127.0.0.1:8001
AI_SERVICE_TOKEN=dev-internal-token
AI_SERVICE_TIMEOUT=30
"@

$aiEnv = @"
# 由 claimpilot-setup skill 生成，请勿提交到 Git
APP_ENV=dev
LOG_LEVEL=INFO

# LLM / Embedding：留空也能跑测试，W2 开始需要填
LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
LLM_API_KEY=
LLM_MODEL=qwen-plus
LLM_TEMPERATURE=0.1

EMBEDDING_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
EMBEDDING_API_KEY=
EMBEDDING_MODEL=text-embedding-v3

DATABASE_URL=postgresql+psycopg://${DbUser}:$DbPassword@127.0.0.1:5432/claimpilot
MILVUS_URI=http://127.0.0.1:19530
MILVUS_TOKEN=
NEO4J_URI=bolt://127.0.0.1:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=$Neo4jPassword
REDIS_URL=redis://:$RedisPassword@127.0.0.1:6379/0

LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
LANGFUSE_HOST=https://cloud.langfuse.com

INTERNAL_TOKEN=dev-internal-token
BACKEND_BASE_URL=http://127.0.0.1:8000

AUTO_REFUND_LIMIT=50
MANUAL_REFUND_LIMIT=500
"@

$infraEnv = @"
# 由 claimpilot-setup skill 生成，供 docker compose 读取
POSTGRES_DB=claimpilot
POSTGRES_USER=$DbUser
POSTGRES_PASSWORD=$DbPassword
REDIS_PASSWORD=$RedisPassword
NEO4J_PASSWORD=$Neo4jPassword
MILVUS_IMAGE=milvusdb/milvus:v3.0.2
"@

$targets = @(
    @{ Path = Join-Path $repo 'backend\.env'; Content = $backendEnv },
    @{ Path = Join-Path $repo 'ai-service\.env'; Content = $aiEnv },
    @{ Path = Join-Path $repo 'infra\.env'; Content = $infraEnv }
)

Write-Output ''
Write-Output '== 将写入的凭据（密码已遮挡）=='
Write-Output ("  数据库用户 : {0}" -f $DbUser)
Write-Output ("  数据库密码 : {0}" -f ('*' * $DbPassword.Length))
Write-Output ("  Redis 密码 : {0}" -f ('*' * $RedisPassword.Length))
Write-Output ("  Neo4j 密码 : {0}" -f ('*' * $Neo4jPassword.Length))
Write-Output ''

foreach ($t in $targets) {
    $exists = Test-Path $t.Path
    if ($exists -and -not $Force) {
        Write-Output ('  [SKIP] {0} 已存在（要覆盖请加 -Force）' -f $t.Path)
        continue
    }
    if ($DryRun) {
        Write-Output ('  [DRY ] 将写入 {0}（{1} 行）' -f $t.Path, ($t.Content -split "`n").Count)
        continue
    }
    $dir = Split-Path -Parent $t.Path
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    # .env 用不带 BOM 的 UTF-8，避免 dotenv 解析出多余的 BOM 字符
    [System.IO.File]::WriteAllText($t.Path, $t.Content, (New-Object System.Text.UTF8Encoding($false)))
    Write-Output ('  [ OK ] 已写入 {0}' -f $t.Path)
}

# 校验 .gitignore 是否忽略了 .env
$gi = Join-Path $repo '.gitignore'
if (Test-Path $gi) {
    $lines = Get-Content $gi
    if ($lines -match '^\.env$' -or $lines -match '^\*\.env') {
        Write-Output '  [ OK ] .gitignore 已忽略 .env'
    } else {
        Write-Output '  [WARN] .gitignore 没有忽略 .env，请手动补一行 .env'
    }
} else {
    Write-Output '  [WARN] 没有 .gitignore，请至少加一行 .env'
}

Write-Output ''
Write-Output '下一步：装依赖（需用户确认）→ 起容器 → migrate → verify-all.ps1'
