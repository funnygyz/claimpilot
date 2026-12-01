# ClaimPilot 环境自检：依赖 / 数据基座 / 应用连通 / 测试
# 用法：.\scripts\verify-all.ps1
$ErrorActionPreference = 'Continue'
$env:PYTHONIOENCODING = 'utf-8'

$root = Split-Path $PSScriptRoot -Parent
$script:pass = 0
$script:fail = 0
$script:warn = 0

function Norm($d) {
    if ($null -eq $d) { return '' }
    if ($d -is [array]) { return (($d | ForEach-Object { "$_" }) -join ' ').Trim() }
    return "$d".Trim()
}
function Pass($name, $detail = '') {
    $script:pass++
    Write-Host ('  [PASS] {0,-26} {1}' -f $name, (Norm $detail)) -ForegroundColor Green
}
function Fail($name, $detail = '') {
    $script:fail++
    Write-Host ('  [FAIL] {0,-26} {1}' -f $name, (Norm $detail)) -ForegroundColor Red
}
function Warn($name, $detail = '') {
    $script:warn++
    Write-Host ('  [WARN] {0,-26} {1}' -f $name, (Norm $detail)) -ForegroundColor Yellow
}
function Section($t) { Write-Host "`n== $t ==" -ForegroundColor Cyan }

# ---------------------------------------------------------------- 1. 目录与配置
Section '1. 目录与配置'
$dirs = 'backend', 'ai-service', 'web', 'infra', 'scripts', 'docs'
$missing = $dirs | Where-Object { -not (Test-Path (Join-Path $root $_)) }
if (-not $missing) { Pass '项目目录' ($dirs -join ' / ') } else { Fail '项目目录' ("缺: " + ($missing -join ',')) }

foreach ($f in @('backend\.env', 'ai-service\.env', 'infra\.env')) {
    $p = Join-Path $root $f
    if (Test-Path $p) { Pass $f ('{0} B' -f (Get-Item $p).Length) } else { Fail $f '不存在' }
}

# ---------------------------------------------------------------- 2. 依赖
Section '2. 依赖库'
$bpy = Join-Path $root 'backend\.venv\Scripts\python.exe'
$apy = Join-Path $root 'ai-service\.venv\Scripts\python.exe'

if (Test-Path $bpy) {
    $v = & $bpy -c "import django,rest_framework,guardian,drf_spectacular,psycopg,celery,redis;print('django',django.get_version(),'drf',rest_framework.VERSION,'psycopg',psycopg.__version__)" 2>&1
    if ($LASTEXITCODE -eq 0) { Pass 'backend venv' $v } else { Fail 'backend venv' $v }
} else { Fail 'backend venv' '不存在' }

if (Test-Path $apy) {
    $v = & $apy -c "from importlib.metadata import version as v; print('lc', v('langchain'), '| lg', v('langgraph'), '| ragas', v('ragas'), '| milvus', v('pymilvus'), '| fastapi', v('fastapi'))" 2>&1
    if ($LASTEXITCODE -eq 0) { Pass 'ai-service venv' $v } else { Fail 'ai-service venv' $v }
} else { Fail 'ai-service venv' '不存在' }

$nm = Join-Path $root 'web\node_modules'
if (Test-Path $nm) {
    $pkgs = (Get-ChildItem $nm -Directory | Measure-Object).Count
    Pass 'web node_modules' ("$pkgs dirs")
} else { Fail 'web node_modules' '不存在' }

# ---------------------------------------------------------------- 3. 数据基座
Section '3. 数据基座'
Push-Location (Join-Path $root 'infra')
$ps = docker compose ps --format '{{.Name}} {{.State}}' 2>&1
Pop-Location
$healthy = ($ps | Where-Object { $_ -match 'running' } | Measure-Object).Count
if ($healthy -eq 6) { Pass '6 个容器' 'running' } else { Fail '6 个容器' "running=$healthy" }

# PostgreSQL
& docker exec cp-postgres pg_isready -U claimpilot -d claimpilot *> $null
if ($LASTEXITCODE -eq 0) {
    $q = "select table_schema, count(1) from information_schema.tables where table_schema in ('biz','ai') group by table_schema order by table_schema"
    $rows = (& docker exec -e PGPASSWORD=claimpilot cp-postgres psql -U claimpilot -d claimpilot -tAc $q 2>&1)
    $flat = (($rows | ForEach-Object { $_.Trim() }) -join ' | ')
    Pass 'PostgreSQL' $flat
} else { Fail 'PostgreSQL' 'pg_isready 失败' }

# Django 迁移是否真的应用到了 PG
if (Test-Path $bpy) {
    Push-Location (Join-Path $root 'backend')
    $pending = (& $bpy manage.py showmigrations --plan 2>&1 | Select-String '\[ \]' | Measure-Object).Count
    Pop-Location
    if ($pending -eq 0) { Pass '迁移已全部应用' 'pending=0' } else { Fail '迁移' "pending=$pending" }
}

# Redis
$r = & docker exec cp-redis redis-cli -a claimpilot ping 2>&1 | Select-Object -Last 1
if ($r -match 'PONG') { Pass 'Redis' 'PONG' } else { Fail 'Redis' $r }

# Milvus
try {
    $h = Invoke-WebRequest 'http://127.0.0.1:9091/healthz' -TimeoutSec 5 -UseBasicParsing
    if ($h.StatusCode -eq 200) { Pass 'Milvus healthz' '200' } else { Fail 'Milvus healthz' $h.StatusCode }
} catch { Fail 'Milvus healthz' $_.Exception.Message }

# Neo4j + APOC
$cy = & docker exec cp-neo4j cypher-shell -u neo4j -p claimpilot "RETURN apoc.version() AS v" 2>&1
$cyText = (($cy | ForEach-Object { "$_" }) -join ' ')
if ($cyText -match '\d+\.\d+') { Pass 'Neo4j + APOC' ('apoc ' + ($cyText -replace '[^0-9\.]', '')) }
else { Warn 'Neo4j APOC' $cyText }

# ---------------------------------------------------------------- 4. 应用连通
Section '4. 应用连通'
if (Test-Path $bpy) {
    Push-Location (Join-Path $root 'backend')
    $out = & $bpy manage.py shell -c "from django.db import connection;c=connection.cursor();c.execute('select current_schema(),version()');r=c.fetchone();from django.core.cache import cache;cache.set('k','v',10);print('SCHEMA=',r[0],'PG=',r[1][:22],'REDIS=',cache.get('k'))" 2>&1
    Pop-Location
    $line = ($out | Where-Object { $_ -match 'SCHEMA=' })
    if ($line) { Pass 'Django→PG/Redis' $line } else { Fail 'Django→PG/Redis' ($out | Select-Object -Last 2) }
}

if (Test-Path $apy) {
    Push-Location (Join-Path $root 'ai-service')
    $out = & $apy -c "from app.graph.build import judge_graph;g=judge_graph.get_graph();print('NODES=',len(g.nodes),'ROUTE=',judge_graph.invoke({'ticket_id':'T','refund_amount':800}).get('route'))" 2>&1
    Pop-Location
    $line = ($out | Where-Object { $_ -match 'NODES=' })
    if ($line) { Pass 'LangGraph 图' $line } else { Fail 'LangGraph 图' ($out | Select-Object -Last 2) }
}

# ---------------------------------------------------------------- 5. 测试
Section '5. 测试'
if (Test-Path $bpy) {
    Push-Location (Join-Path $root 'backend')
    $t = & $bpy -m pytest -q 2>&1 | Select-Object -Last 1
    if ($LASTEXITCODE -eq 0) { Pass 'backend pytest' $t } else { Fail 'backend pytest' $t }
    Pop-Location
}
if (Test-Path $apy) {
    Push-Location (Join-Path $root 'ai-service')
    $t = & $apy -m pytest -q 2>&1 | Select-Object -Last 1
    if ($LASTEXITCODE -eq 0) { Pass 'ai pytest' $t } else { Fail 'ai pytest' $t }
    Pop-Location
}

# ---------------------------------------------------------------- 6. 待办
Section '6. 待补齐（不阻塞开发）'
$envFile = Join-Path $root 'ai-service\.env'
if (Test-Path $envFile) {
    $keys = Get-Content $envFile | Where-Object { $_ -match '^(LLM_API_KEY|EMBEDDING_API_KEY|LANGFUSE_PUBLIC_KEY)=' -and $_ -match '=$' }
    if ($keys) { Warn 'LLM/Embedding Key' '为空，W2 前需填' } else { Pass 'LLM/Embedding Key' '已配置' }
}

Section '汇总'
Write-Host ("  PASS={0}  FAIL={1}  WARN={2}" -f $script:pass, $script:fail, $script:warn)
if ($script:fail -gt 0) { exit 1 } else { exit 0 }
