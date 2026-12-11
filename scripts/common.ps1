# Shared by the other scripts.
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root 'backend\.venv\Scripts\python.exe'

function Use-SuitableNode {
    # Prefer a project-local Node in the workspace tools folder, if there is one.
    $local = Get-ChildItem -Path (Join-Path $Root '..\tools') -Directory -Filter 'node-v*-win-x64' -ErrorAction SilentlyContinue |
        Sort-Object Name -Descending | Select-Object -First 1
    if ($local) { $env:PATH = "$($local.FullName);$env:PATH" }
    if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
        throw 'Node.js 22.12 or newer is required.'
    }
    $version = [version]((node --version).TrimStart('v'))
    if ($version -lt [version]'22.12.0') {
        throw "Node $version is too old. DayFlow needs 22.12 or newer."
    }
}

function Assert-Success([string]$step) {
    if ($LASTEXITCODE -ne 0) { throw "$step failed." }
}
