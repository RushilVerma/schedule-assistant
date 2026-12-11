# Runs every automated check.
. "$PSScriptRoot\common.ps1"

Push-Location (Join-Path $Root 'backend')
try {
    & $Python -m pytest -q
    Assert-Success 'Backend tests'
} finally {
    Pop-Location
}

Use-SuitableNode
Push-Location (Join-Path $Root 'frontend')
try {
    npm run typecheck
    Assert-Success 'Type check'
    npm test
    Assert-Success 'Frontend tests'
} finally {
    Pop-Location
}
Write-Host 'All checks passed.'
