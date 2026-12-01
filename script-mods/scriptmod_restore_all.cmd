@echo off
setlocal
set PY=D:\WarThunderOffline\WarThunderOffline\runtime\python\python.exe
%PY% -X utf8 %~dp0scriptmod.py restore-all
if errorlevel 1 exit /b %errorlevel%
%PY% -X utf8 %~dp0scriptmod.py verify
exit /b %errorlevel%
