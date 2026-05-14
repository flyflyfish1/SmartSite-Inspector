param(
    [string]$Mode = "stop"
)

$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonExe = Join-Path $projectRoot ".venv\\Scripts\\python.exe"
if (-not (Test-Path $pythonExe)) {
    $pythonExe = "python"
}

& $pythonExe (Join-Path $projectRoot "scripts\\wecom_stack.py") $Mode
