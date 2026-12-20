# Equivalente al Makefile para Windows PowerShell 5.1 o posterior. Uso: ./make.ps1 <objetivo>
# Sin tildes en este fichero: PowerShell 5.1 lee los .ps1 sin BOM como ANSI.
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('install', 'lint', 'test', 'build', 'seed', 'dev', 'e2e', 'up', 'down')]
    [string]$Target
)

$ErrorActionPreference = 'Stop'

$venv = Join-Path $PSScriptRoot 'backend\.venv\Scripts\python.exe'
if ($env:PYTHON) { $python = $env:PYTHON }
elseif (Test-Path $venv) { $python = $venv }
else { $python = 'python' }

# Ejecuta los comandos en una carpeta y se detiene en el primero que falle.
function Invoke-In([string]$Folder, [scriptblock[]]$Commands) {
    Push-Location (Join-Path $PSScriptRoot $Folder)
    try {
        foreach ($command in $Commands) {
            & $command
            if ($LASTEXITCODE -ne 0) { throw "Ha fallado en ${Folder}: $command" }
        }
    }
    finally { Pop-Location }
}

switch ($Target) {
    'install' {
        if (-not $env:PYTHON -and -not (Test-Path $venv)) {
            # En Windows puede existir solo el lanzador py
            $base = if (Get-Command py -ErrorAction SilentlyContinue) { 'py' } else { 'python' }
            Invoke-In 'backend' { & $base -m venv .venv }
            $python = $venv
        }
        Invoke-In 'backend' { & $python -m pip install -e '.[dev]' }
        Invoke-In 'frontend' { npm ci }
        Invoke-In 'e2e' { npm ci }, { npx playwright install chromium }
    }
    'lint' {
        Invoke-In 'backend' { & $python -m ruff check . }, { & $python -m ruff format --check . }
        Invoke-In 'frontend' { npm run typecheck }
        Invoke-In 'e2e' { npm run typecheck }
    }
    'test' {
        Invoke-In 'backend' { & $python -m pytest -q }
        Invoke-In 'frontend' { npm run test }
    }
    'build' { Invoke-In 'frontend' { npm run build }, { npm run build:demo } }
    'seed' { Invoke-In 'backend' { & $python -m app.seed } }
    'dev' {
        $api = Start-Process $python -ArgumentList '-m', 'uvicorn', 'app.main:app', '--reload', '--port', '8000' `
            -WorkingDirectory (Join-Path $PSScriptRoot 'backend') -NoNewWindow -PassThru
        try { Invoke-In 'frontend' { npm run dev } }
        finally {
            # /T: tambien el proceso hijo de --reload
            if (-not $api.HasExited) { taskkill /PID $api.Id /T /F | Out-Null }
        }
    }
    'e2e' { Invoke-In 'e2e' { npm test } }
    'up' { Invoke-In '.' { docker compose up -d --build --wait } }
    'down' { Invoke-In '.' { docker compose down } }
}
