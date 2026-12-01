@echo off
setlocal
set "WOP_SCRIPTMOD_MANAGER_PS1=%~dp0ScriptModManager.ps1"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$manager = $env:WOP_SCRIPTMOD_MANAGER_PS1; $quote = [char]34; Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList ('-NoProfile -STA -ExecutionPolicy Bypass -File ' + $quote + $manager + $quote)"
