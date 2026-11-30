# daftar_task.ps1
# Lokasi: eds_project\scripts\daftar_task.ps1
# Mendaftarkan tugas "EDS_Mikrobatch" di Windows Task Scheduler: tiap 5 menit.
# Jalankan dari folder proyek:  .\scripts\daftar_task.ps1

$nama   = "EDS_Mikrobatch"
$skrip  = Join-Path $PSScriptRoot "jalankan_mikrobatch.ps1"

$aksi = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$skrip`""

$pemicu = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) `
    -RepetitionInterval (New-TimeSpan -Minutes 5) `
    -RepetitionDuration (New-TimeSpan -Days 3650)

$setelan = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew `
    -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 4)

Register-ScheduledTask -TaskName $nama -Action $aksi -Trigger $pemicu `
    -Settings $setelan -Description "EDS: ETL mikro-batch tiap 5 menit" -Force | Out-Null

Get-ScheduledTask -TaskName $nama | Get-ScheduledTaskInfo |
    Select-Object TaskName, NextRunTime, LastRunTime, LastTaskResult
Write-Host "Tugas '$nama' terdaftar. Berjalan tiap 5 menit selama Anda login."
