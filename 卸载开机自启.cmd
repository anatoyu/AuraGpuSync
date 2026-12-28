@echo off
powershell -NoProfile -ExecutionPolicy Bypass -Command "$p=Join-Path ([Environment]::GetFolderPath('Startup')) 'AuraGpuSync.lnk'; if(Test-Path $p){ Remove-Item $p -Force; Write-Output 'Startup shortcut removed' } else { Write-Output 'No startup shortcut found' }"
pause
