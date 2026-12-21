# Start CCAT Prep on Windows (PowerShell 5.1 or newer).
# Double-click start.bat, or run:  powershell -ExecutionPolicy Bypass -File .\start.ps1
# Installs uv if needed (uv then installs Python 3.13 and the app's packages), and opens your browser.

$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot

function Say([string]$Message) {
    Write-Host "[ccat-prep] $Message"
}

function Update-PathForUv {
    # Pick up uv right after it is installed, without opening a new window.
    $machine = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $user = [Environment]::GetEnvironmentVariable('Path', 'User')
    $extra = @("$env:USERPROFILE\.local\bin", "$env:USERPROFILE\.cargo\bin")
    $env:Path = (($extra + @($user, $machine, $env:Path)) | Where-Object { $_ }) -join ';'
}

function Test-Uv {
    return [bool](Get-Command uv -ErrorAction SilentlyContinue)
}

if (-not (Test-Uv)) {
    Update-PathForUv
}

if (-not (Test-Uv)) {
    Say 'First time setup: installing uv (a small tool that installs Python for CCAT Prep)...'
    powershell -NoProfile -ExecutionPolicy ByPass -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12; irm https://astral.sh/uv/install.ps1 | iex"
    Update-PathForUv
    if (-not (Test-Uv)) {
        Say 'uv was installed, but this window cannot find it yet.'
        Say 'Close this window, open a new one, and start CCAT Prep again.'
        exit 1
    }
}

Say 'Getting CCAT Prep ready (the first time this downloads Python 3.13 and takes a minute)...'
uv sync --quiet
if ($LASTEXITCODE -ne 0) {
    Say 'CCAT Prep could not install its packages. Check your internet connection and start CCAT Prep again.'
    Say 'If an antivirus is scanning the new files, give it a minute and try once more.'
    exit 1
}

uv run --quiet python -m ccatprep
exit $LASTEXITCODE
