# Register ZB2 (migu) auto-update tasks. Run as Administrator.
# Kept ASCII-only: PowerShell 5 misparses UTF-8 without BOM.
$bat = Join-Path $PSScriptRoot 'run_update_zb2.cmd'
$log = Join-Path $PSScriptRoot 'register_task_zb2.log'
"$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') start, bat=$bat exists=$(Test-Path $bat)" |
    Out-File -FilePath $log -Encoding utf8

$out1 = schtasks.exe /Create /TN ZBTV_ZB2_AutoUpdate /TR $bat /SC DAILY /ST 06:10 /F 2>&1
"DAILY rc=$LASTEXITCODE out=$out1" | Out-File -FilePath $log -Encoding utf8 -Append
$out2 = schtasks.exe /Create /TN ZBTV_ZB2_OnLogon /TR $bat /SC ONLOGON /DELAY 0000:07 /F 2>&1
"ONLOGON rc=$LASTEXITCODE out=$out2" | Out-File -FilePath $log -Encoding utf8 -Append

Get-ScheduledTask -TaskName 'ZBTV_ZB2_*' -ErrorAction SilentlyContinue |
    Select-Object TaskName, State | Format-Table -AutoSize |
    Out-File -FilePath $log -Encoding utf8 -Append
