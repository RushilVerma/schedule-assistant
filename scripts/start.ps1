# Starts DayFlow on this computer and opens it in the browser.
param([switch]$NoBrowser)
. "$PSScriptRoot\common.ps1"

if (-not (Test-Path $Python) -or -not (Test-Path (Join-Path $Root 'frontend\dist\index.html'))) {
    Write-Host 'First run: setting up. This takes a few minutes.'
    & "$PSScriptRoot\setup.ps1"
}

Push-Location (Join-Path $Root 'backend')
try {
    $port = & $Python -c "from app.core.config import AppConfig; print(AppConfig().port)"
    Assert-Success 'Reading the configuration'
    $url = "http://127.0.0.1:$port"

    if (-not $NoBrowser) {
        # Open the browser once the server answers.
        Start-Job -ArgumentList $url -ScriptBlock {
            param($url)
            foreach ($attempt in 1..60) {
                try {
                    Invoke-RestMethod "$url/api/v1/health" -TimeoutSec 1 | Out-Null
                    Start-Process $url
                    return
                } catch { Start-Sleep -Milliseconds 500 }
            }
        } | Out-Null
    }

    Write-Host "DayFlow is starting at $url  (press Ctrl+C to stop)"
    & $Python -m app
} finally {
    Pop-Location
}
