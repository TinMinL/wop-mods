@echo off
setlocal
set PY=D:\WarThunderOffline\WarThunderOffline\runtime\python\python.exe
set TARGET=%~1
if %TARGET%==" set /p TARGET=Enter mod id, folder path, or zip path: 
if exist %TARGET% (
  %PY% -X utf8 %~dp0scriptmod.py install %TARGET% --enable
) else (
  %PY% -X utf8 %~dp0scriptmod.py enable %TARGET%
)
exit /b %errorlevel%
