# Register migu-live refresh tasks. Run as Administrator.
# ASCII-only on purpose: PowerShell 5 misparses UTF-8 without BOM.
$bat = Join-Path $PSScriptRoot 'run_update_migulive.cmd'
$log = Join-Path $PSScriptRoot 'register_task_migulive.log'
"$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') start, bat=$bat exists=$(Test-Path $bat)" |
    Out-File -FilePath $log -Encoding utf8

$out1 = schtasks.exe /Create /TN ZBTV_MiguLive_AutoUpdate /TR $bat /SC DAILY /ST 06:20 /F 2>&1
"DAILY rc=$LASTEXITCODE out=$out1" | Out-File -FilePath $log -Encoding utf8 -Append
$out2 = schtasks.exe /Create /TN ZBTV_MiguLive_OnLogon /TR $bat /SC ONLOGON /DELAY 0000:09 /F 2>&1
"ONLOGON rc=$LASTEXITCODE out=$out2" | Out-File -FilePath $log -Encoding utf8 -Append

Get-ScheduledTask -TaskName 'ZBTV_MiguLive_*' -ErrorAction SilentlyContinue |
    Select-Object TaskName, State | Format-Table -AutoSize |
    Out-File -FilePath $log -Encoding utf8 -Append
