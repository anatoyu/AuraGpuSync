@echo off
set "APPDIR=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$app='%APPDIR%'; $python=(Get-Command pythonw.exe -ErrorAction SilentlyContinue).Source; if(-not $python){ Write-Error 'pythonw.exe not found in PATH. Install Python 3 and add it to PATH.'; exit 1 }; $ws=New-Object -ComObject WScript.Shell; $shortcut=Join-Path ([Environment]::GetFolderPath('Startup')) 'AuraGpuSync.lnk'; $lnk=$ws.CreateShortcut($shortcut); $lnk.TargetPath=$python; $lnk.Arguments='\"' + (Join-Path $app 'aura_gpu_sync.py') + '\"'; $lnk.WorkingDirectory=$app; $lnk.WindowStyle=7; $lnk.Description='Aura main color to Colorful GPU RGB'; $lnk.Save(); Write-Output ('Startup shortcut created: ' + $shortcut)"
pause
