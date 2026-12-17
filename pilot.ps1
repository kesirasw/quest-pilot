[CmdletBinding()]
param(
    [ValidateSet("Native","Docker","DockerCopilot")]
    [string]$Mode="Native",
    [switch]$UseCli
)
$ErrorActionPreference="Stop"
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) { throw "Create the Python environment as described in README.md." }
if (-not (Test-Path -LiteralPath ".questpilot\users.json")) {
    & $python access.py pilot local admin --key-file .questpilot/pilot.key
    if ($LASTEXITCODE) { throw "Pilot identity creation failed." }
}
if ($Mode -eq "Native") {
    $env:QP_EMBED_WORKER = "1"
    if ($UseCli) { $env:QP_COPILOT_AUTH="cli"; $env:QP_PROVIDER="copilot" }
    & $python -m uvicorn app:app --host 127.0.0.1 --port 8017 --no-proxy-headers --no-access-log
    exit $LASTEXITCODE
}
if ($UseCli) { throw "The signed-in Windows CLI is available in Native mode only." }
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw "Docker Desktop with Compose is required for Docker mode." }
$files = @("-f","compose.yaml")
if ($Mode -eq "DockerCopilot") {
    if (-not (Test-Path -LiteralPath ".questpilot\copilot.key")) { throw "Missing private Copilot key file." }
    $files += @("-f","compose.copilot.yaml")
}
docker compose @files config --quiet
if ($LASTEXITCODE) { throw "Docker Compose validation failed." }
docker compose @files up --build --wait --wait-timeout 120
if ($LASTEXITCODE) { throw "Pilot failed to become ready." }
Write-Output "QuestPilot is available at http://127.0.0.1:8017"
