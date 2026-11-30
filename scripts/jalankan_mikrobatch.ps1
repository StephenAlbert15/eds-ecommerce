# jalankan_mikrobatch.ps1
# Lokasi: eds_project\scripts\jalankan_mikrobatch.ps1
# Dipanggil Windows Task Scheduler. Memakai python di .venv secara langsung,
# jadi tidak perlu mengaktifkan venv dan tidak terkena shortcut Microsoft Store.

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$python = Join-Path $root ".venv\Scripts\python.exe"
$skrip  = Join-Path $root "src\mikrobatch.py"

if (-not (Test-Path $python)) {
    Add-Content -Path (Join-Path $root "logs\mikrobatch.log") -Value "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') [ERROR] python .venv tidak ditemukan: $python"
    exit 1
}

& $python $skrip
exit $LASTEXITCODE
