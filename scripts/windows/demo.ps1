# Start the Demo Day dashboard on Windows: one command, on x64 or ARM.
#
#   powershell -ExecutionPolicy Bypass -File scripts\windows\demo.ps1 [demo options]
#   (or double-click demo.cmd in the repo root)
#
# On Windows ARM it uses an x64 Python, which Windows runs under emulation. tiktoken
# (pulled in by litellm) publishes no Windows ARM64 wheel, and building it needs Rust.
# uv downloads that Python into its own folder. The system Python is not touched.
$ErrorActionPreference = "Stop"
Set-Location (Resolve-Path "$PSScriptRoot\..\..")

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "uv is not installed. Install it, open a new terminal, and run this again:"
    Write-Host "  winget install --id=astral-sh.uv -e"
    exit 1
}

$arch = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE }
if ($arch -eq "ARM64") {
    $env:UV_PYTHON = "cpython-3.12-windows-x86_64-none"
    Write-Host "Windows ARM64: using an x64 Python ($env:UV_PYTHON)."
}

uv sync --frozen
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
uv run --frozen python -m agentgate.demo @args
exit $LASTEXITCODE
