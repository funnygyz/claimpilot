# 一键拉起数据基座（全容器）：PostgreSQL / Redis / Milvus / Neo4j
$ErrorActionPreference = 'Continue'
# 让 Python 的 UTF-8 输出能正确显示在 PowerShell 管道里
$env:PYTHONIOENCODING = 'utf-8'

$infra = Join-Path $PSScriptRoot '..\infra'

Write-Host '== 1. 启动容器 ==' -ForegroundColor Cyan
Push-Location $infra
try {
    if (-not (Test-Path '.env')) { Copy-Item '.env.example' '.env'; Write-Host '  已生成 infra/.env' }
    docker compose up -d
} finally {
    Pop-Location
}

Write-Host '== 2. 等待就绪（最多 3 分钟）==' -ForegroundColor Cyan
$deadline = (Get-Date).AddMinutes(3)
do {
    Start-Sleep -Seconds 5
    $bad = docker ps --filter 'name=cp-' --format '{{.Names}} {{.Status}}' |
        Where-Object { $_ -match 'starting|unhealthy' }
    $running = (docker ps --filter 'name=cp-' --format '{{.Names}}' | Measure-Object).Count
} while (($bad -or $running -lt 6) -and (Get-Date) -lt $deadline)
if ($bad) { Write-Host '  仍有未就绪容器：'; $bad } else { Write-Host "  $running 个容器全部就绪" }

Write-Host '== 3. 端口探测 ==' -ForegroundColor Cyan
foreach ($p in 5432, 6379, 19530, 9091, 7474, 7687) {
    $c = New-Object System.Net.Sockets.TcpClient
    try { $c.Connect('127.0.0.1', $p); "  {0,-6} OPEN" -f $p }
    catch { "  {0,-6} CLOSED" -f $p }
    finally { $c.Close() }
}

Write-Host '== 4. 冒烟 ==' -ForegroundColor Cyan
$py = Join-Path $PSScriptRoot '..\ai-service\.venv\Scripts\python.exe'
if (Test-Path $py) {
    & $py (Join-Path $PSScriptRoot 'check-milvus.py')
    & $py (Join-Path $PSScriptRoot 'check-neo4j.py')
} else {
    Write-Host '  跳过：ai-service/.venv 不存在'
}

Write-Host '== 5. 容器状态 ==' -ForegroundColor Cyan
Push-Location $infra
try { docker compose ps } finally { Pop-Location }
