# 注册 ZBTV 自动更新计划任务（需管理员权限运行）
# 用法：右键此文件 -> 使用 PowerShell 运行
# 任务：每天 06:00 运行；错过时间（关机/休眠）会在恢复后补跑；插电池也照跑
$bat = Join-Path $PSScriptRoot 'run_update.cmd'

$xml = @"
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>每天 06:00 或登录后 5 分钟拉取 kakaxi 直播源，剔除失效线路后推送 ZBTV 仓库；每天最多跑一次</Description>
  </RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>2026-12-21T06:00:00</StartBoundary>
      <Enabled>true</Enabled>
      <ScheduleByDay>
        <DaysInterval>1</DaysInterval>
      </ScheduleByDay>
    </CalendarTrigger>
    <LogonTrigger>
      <Enabled>true</Enabled>
      <Delay>PT5M</Delay>
    </LogonTrigger>
  </Triggers>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable>
    <ExecutionTimeLimit>PT2H</ExecutionTimeLimit>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>$bat</Command>
    </Exec>
  </Actions>
</Task>
"@

Register-ScheduledTask -TaskName 'ZBTV_ZB1_AutoUpdate' -Xml $xml -Force | Out-Null

$t = Get-ScheduledTask -TaskName 'ZBTV_ZB1_AutoUpdate'
$log = Join-Path $PSScriptRoot 'register_task.log'
"$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') 注册完成 State=$($t.State) StartWhenAvailable=$($t.Settings.StartWhenAvailable) Action=$($t.Actions.Execute)" |
    Out-File -FilePath $log -Encoding utf8 -Append
