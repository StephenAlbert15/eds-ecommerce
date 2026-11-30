# hapus_task.ps1  -> melepas tugas mikro-batch dari Task Scheduler
Unregister-ScheduledTask -TaskName "EDS_Mikrobatch" -Confirm:$false
Write-Host "Tugas EDS_Mikrobatch dihapus."
