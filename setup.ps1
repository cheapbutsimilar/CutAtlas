[CmdletBinding()]
param(
    [switch]$Dev,
    [switch]$RebuildWeb
)
$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
$env:PIP_DISABLE_PIP_VERSION_CHECK = '1'

function Invoke-CutAtlasCommand {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed (exit $LASTEXITCODE)." }
}

Push-Location -LiteralPath $PSScriptRoot
try {
    foreach ($exe in @('ffmpeg.exe','ffprobe.exe','node.exe')) {
        if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) {
            throw "$exe was not found on PATH. Install prerequisites from README.md and reopen PowerShell."
        }
    }
    Invoke-CutAtlasCommand 'node.exe' @('-e', "const [v,m] = process.versions.node.split('.').map(Number); if (v < 22 || (v === 22 && m < 13)) throw Error('Install Node.js 22.13+ or a current LTS version.')")
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
        if (Get-Command 'py.exe' -ErrorAction SilentlyContinue) {
            Invoke-CutAtlasCommand 'py.exe' @('-3.12','-m','venv','.venv')
        } else {
            Invoke-CutAtlasCommand 'python.exe' @('-m','venv','.venv')
        }
    }
    Invoke-CutAtlasCommand $python @('-c', "import sys,sqlite3; assert sys.version_info>=(3,12) and sqlite3.sqlite_version_info>=(3,38),'Python 3.12+ with SQLite 3.38+ required'")
    & $python -c "import importlib.util,sys; sys.exit(0 if importlib.util.find_spec('pip') else 1)"
    if ($LASTEXITCODE -ne 0) { Invoke-CutAtlasCommand $python @('-m','ensurepip','--upgrade') }
    $requirements = if ($Dev) { 'requirements-dev.txt' } else { 'requirements.txt' }
    Invoke-CutAtlasCommand $python @('-m','pip','install','-r',$requirements)
    Invoke-CutAtlasCommand $python @('-m','pip','check')
    if ($Dev -or $RebuildWeb -or -not (Test-Path -LiteralPath 'web\dist\index.html')) {
        Push-Location -LiteralPath 'web'
        try {
            Invoke-CutAtlasCommand 'npm.cmd' @('ci','--no-audit','--no-fund')
            Invoke-CutAtlasCommand 'npm.cmd' @('run','build')
        } finally {
            Pop-Location
        }
    }
    Invoke-CutAtlasCommand $python @('-m','cutatlas','init')
    Write-Host 'Setup finished. Run CutAtlas.cmd to open the archive.' -ForegroundColor Green
} finally {
    Pop-Location
}
