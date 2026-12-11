# Installs dependencies and builds the web app. Safe to run again after updates.
. "$PSScriptRoot\common.ps1"

if (-not (Test-Path $Python)) {
    Write-Host 'Creating Python environment...'
    python -m venv (Join-Path $Root 'backend\.venv')
    Assert-Success 'Creating the Python environment'
}

Write-Host 'Installing Python packages...'
& $Python -m pip install --quiet --disable-pip-version-check -r (Join-Path $Root 'backend\requirements-dev.txt')
Assert-Success 'pip install'

Use-SuitableNode
Push-Location (Join-Path $Root 'frontend')
try {
    Write-Host 'Installing web packages...'
    npm install --no-fund
    Assert-Success 'npm install'
    Write-Host 'Building the web app...'
    npm run build
    Assert-Success 'The web build'
} finally {
    Pop-Location
}
Write-Host 'Setup finished.'
