@echo off
setlocal
cd /d "%~dp0"
powershell -ExecutionPolicy Bypass -Command ^
  "$pidFile='wecom_stack_pids.json';" ^
  "if(Test-Path $pidFile){ try { $pidInfo = Get-Content -Path $pidFile -Raw | ConvertFrom-Json; foreach($pid in @($pidInfo.server_pid, $pidInfo.tunnel_pid)){ if($pid){ Stop-Process -Id $pid -Force -ErrorAction SilentlyContinue } } } catch {}; Remove-Item $pidFile -Force -ErrorAction SilentlyContinue };" ^
  "$procs=Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*app.py*' -or $_.CommandLine -like '*nokey@localhost.run*' }; foreach($p in $procs){ try { Invoke-CimMethod -InputObject $p -MethodName Terminate | Out-Null } catch {} };" ^
  "Write-Host 'Stopped the app service and localhost.run tunnel processes.'"
endlocal
