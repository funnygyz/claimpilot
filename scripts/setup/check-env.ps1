# ClaimPilot 环境体检（只读：不安装、不删除、不启动任何东西）
# 用法：powershell -NoProfile -ExecutionPolicy Bypass -File .\check-env.ps1
$ErrorActionPreference = 'Continue'
$scriptDir = Split-Path -Parent $PSCommandPath

# ---- 向上定位仓库根（含 infra/docker-compose.yml 的那层）----
$repo = $scriptDir
for ($i = 0; $i -lt 8; $i++) {
    if (Test-Path (Join-Path $repo 'infra\docker-compose.yml')) { break }
    $parent = Split-Path -Parent $repo
    if (-not $parent) { break }
    $repo = $parent
}
$repoOk = Test-Path (Join-Path $repo 'infra\docker-compose.yml')

$missing = New-Object System.Collections.ArrayList
$warn = New-Object System.Collections.ArrayList

function Row($name, $ok, $detail) {
    if ($ok) { $tag = '[ OK ]' } else { $tag = '[MISS]' }
    Write-Output ('  {0} {1,-12} {2}' -f $tag, $name, $detail)
}

function VersionOf($exe, $argList) {
    try { return ((& $exe @argList 2>&1) | Select-Object -First 1).ToString().Trim() } catch { return '' }
}

Write-Output ''
Write-Output '== 0. 仓库定位 =='
if ($repoOk) { Write-Output ('  [ OK ] repo root    ' + $repo) }
else { Write-Output '  [FAIL] 没找到 infra/docker-compose.yml，请在仓库根目录运行'; }
Write-Output ('  python          ' + (Get-Command python -ErrorAction SilentlyContinue).Source)

Write-Output ''
Write-Output '== 1. 工具链 =='

# Python
$py = Get-Command python -ErrorAction SilentlyContinue
$pyVer = if ($py) { VersionOf 'python' @('--version') } else { '' }
$pyOk = $pyVer -match '3\.(12|13)'
Row 'python' $pyOk $pyVer
if (-not $pyOk) { [void]$missing.Add('Python 3.12+（推荐用 uv 管理，见 references/requirements.md）') }

# uv
$uv = Get-Command uv -ErrorAction SilentlyContinue
$uvVer = if ($uv) { VersionOf 'uv' @('--version') } else { '' }
Row 'uv' ([bool]$uv) $uvVer
if (-not $uv) { [void]$warn.Add('没有 uv：可退回 python -m venv + pip，或按 references/requirements.md 安装') }

# Node / npm
$nodeVer = if (Get-Command node -ErrorAction SilentlyContinue) { VersionOf 'node' @('-v') } else { '' }
$nodeMajor = 0
if ($nodeVer -match 'v(\d+)') { $nodeMajor = [int]$Matches[1] }
Row 'node' ($nodeMajor -ge 20) $nodeVer
if ($nodeMajor -lt 20) { [void]$missing.Add('Node.js 20+') }

$npmVer = if (Get-Command npm -ErrorAction SilentlyContinue) { VersionOf 'npm' @('-v') } else { '' }
Row 'npm' ([bool]$npmVer) $npmVer

# Docker
$dockerVer = if (Get-Command docker -ErrorAction SilentlyContinue) { VersionOf 'docker' @('--version') } else { '' }
Row 'docker' ([bool]$dockerVer) $dockerVer
$daemonOk = $false
if ($dockerVer) {
    & docker info *> $null
    $daemonOk = ($LASTEXITCODE -eq 0)
    Row 'docker 引擎' $daemonOk $(if ($daemonOk) { 'running' } else { '未启动（先打开 Docker Desktop）' })
    if (-not $daemonOk) { [void]$missing.Add('Docker Desktop 未启动') }
} else {
    [void]$missing.Add('Docker Desktop')
}

# git / wsl
$gitVer = if (Get-Command git -ErrorAction SilentlyContinue) { VersionOf 'git' @('--version') } else { '' }
Row 'git' ([bool]$gitVer) $gitVer

$wslOk = $false
if (Get-Command wsl -ErrorAction SilentlyContinue) {
    # wsl -l 输出是 UTF-16，必须去掉 \0 才能匹配
    $wslList = (((wsl -l -q 2>&1) -join ' ') -replace "`0", '')
    $wslOk = $wslList -match 'Ubuntu|docker-desktop'
}
Row 'wsl' $wslOk $(if ($wslOk) { '已安装发行版' } else { '未检测到（Windows 上 Docker 需要 WSL2）' })

Write-Output ''
Write-Output '== 2. 项目文件 =='
foreach ($f in @('backend\pyproject.toml', 'ai-service\pyproject.toml', 'web\package.json', 'infra\docker-compose.yml', 'scripts\verify-all.ps1')) {
    $p = Join-Path $repo $f
    Row $f (Test-Path $p) ''
}

Write-Output ''
Write-Output '== 3. 依赖与配置状态 =='
$checks = @(
    @('backend/.venv', 'backend\.venv\Scripts\python.exe'),
    @('ai-service/.venv', 'ai-service\.venv\Scripts\python.exe'),
    @('web/node_modules', 'web\node_modules'),
    @('backend/.env', 'backend\.env'),
    @('ai-service/.env', 'ai-service\.env'),
    @('infra/.env', 'infra\.env')
)
foreach ($c in $checks) {
    $exists = Test-Path (Join-Path $repo $c[1])
    Row $c[0] $exists $(if ($exists) { '' } else { '未创建' })
}

Write-Output ''
Write-Output '== 4. 端口占用 =='
foreach ($port in 5432, 6379, 19530, 9091, 7474, 7687) {
    $conn = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($conn) {
        $proc = (Get-Process -Id $conn.OwningProcess -ErrorAction SilentlyContinue).ProcessName
        Row ("port $port") $true ("占用中 → " + $proc)
        # Docker Desktop 的端口由 wslrelay 转发，属正常情况
        if ($proc -notmatch 'wslrelay|docker|vpnkit|com\.docker') { [void]$warn.Add("端口 $port 被 $proc 占用，可能与本机旧服务冲突") }
    } else {
        Row ("port $port") $true '空闲'
    }
}

Write-Output ''
Write-Output '== 5. 容器状态 =='
if ($daemonOk) {
    $ps = docker ps -a --filter 'name=cp-' --format '{{.Names}}  {{.Status}}' 2>&1
    if ($ps) { $ps | ForEach-Object { Write-Output ('  ' + $_) } }
    else { Write-Output '  （还没有 cp-* 容器，属于全新环境）' }
} else {
    Write-Output '  Docker 未运行，跳过'
}

Write-Output ''
Write-Output '== 6. 磁盘 =='
foreach ($d in 'C', 'D') {
    $free = [math]::Round((Get-PSDrive $d -ErrorAction SilentlyContinue).Free / 1GB, 1)
    Row ("{0}: 可用" -f $d) ($free -gt 5) "$free GB"
    if ($free -le 5) { [void]$warn.Add("$d 盘可用空间不足 5 GB，Docker 镜像可能建不起来") }
}

Write-Output ''
Write-Output '== 结论 =='
if ($missing.Count -eq 0) {
    Write-Output '  必需工具齐全，可以直接进入阶段 1（生成 .env）'
} else {
    Write-Output '  缺失项（安装前请先确认）：'
    $missing | ForEach-Object { Write-Output ('   - ' + $_) }
}
if ($warn.Count -eq 0) { Write-Output '  无其他风险提示' }
else {
    Write-Output '  风险提示：'
    $warn | ForEach-Object { Write-Output ('   - ' + $_) }
}
Write-Output ''
exit 0
