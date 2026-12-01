# Local quality gate: tests + judgment eval. Mirrors .github/workflows/ci.yml
# Usage: .\scripts\check-quality.ps1
$ErrorActionPreference = 'Continue'
$root = Split-Path $PSScriptRoot -Parent
$fail = 0

function Step($name, $scriptBlock) {
    Write-Host "`n== $name ==" -ForegroundColor Cyan
    & $scriptBlock
    if ($LASTEXITCODE -ne 0) {
        Write-Host "FAIL: $name" -ForegroundColor Red
        $script:fail++
    } else {
        Write-Host "PASS: $name" -ForegroundColor Green
    }
}

Step 'backend tests' {
    Push-Location (Join-Path $root 'backend')
    & '.\.venv\Scripts\python.exe' -m pytest -q
    Pop-Location
}

Step 'ai-service tests' {
    Push-Location (Join-Path $root 'ai-service')
    & '.\.venv\Scripts\python.exe' -m pytest -q
    Pop-Location
}

Step 'judgment eval (gate 90%)' {
    Push-Location (Join-Path $root 'ai-service')
    & '.\.venv\Scripts\python.exe' scripts\eval_judgment.py --source file --min-accuracy 0.9
    Pop-Location
}

Write-Host ''
if ($fail -gt 0) {
    Write-Host "QUALITY GATE FAILED ($fail step(s))" -ForegroundColor Red
    exit 1
}
Write-Host 'QUALITY GATE PASSED' -ForegroundColor Green
exit 0
