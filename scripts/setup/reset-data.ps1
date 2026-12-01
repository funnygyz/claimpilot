# 危险：清空数据基座。默认拒绝执行，必须显式 -ConfirmDestroy。
# 用法：
#   .\reset-data.ps1 -ConfirmDestroy              # 删容器 + 删数据卷（数据库全没）
#   .\reset-data.ps1 -ConfirmDestroy -KeepVolumes # 只删容器，保留数据
param(
    [switch]$ConfirmDestroy,
    [switch]$KeepVolumes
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

if (-not $ConfirmDestroy) {
    Write-Output ''
    Write-Output '拒绝执行：这是一个销毁性操作。'
    Write-Output '它会删除 cp-postgres / cp-redis / cp-milvus / cp-neo4j 等容器的数据卷，'
    Write-Output '导致：数据库表与数据、Milvus 集合、Neo4j 图全部丢失，且无法恢复。'
    Write-Output ''
    Write-Output '确认要执行，请加 -ConfirmDestroy；只想删容器保留数据，加 -KeepVolumes。'
    Write-Output ''
    exit 2
}

Push-Location (Join-Path $repo 'infra')
try {
    if ($KeepVolumes) {
        Write-Output '== 停止并删除容器（保留数据卷）=='
        docker compose down
    } else {
        Write-Output '== 停止并删除容器 + 数据卷 =='
        docker compose down -v
    }
    Write-Output ''
    docker compose ps
} finally {
    Pop-Location
}

Write-Output ''
if ($KeepVolumes) { Write-Output '完成：容器已删除，数据卷保留。' }
else { Write-Output '完成：容器与数据卷均已删除，下次 up 是全新环境（需重新 migrate）。' }
