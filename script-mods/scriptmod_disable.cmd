@echo off
setlocal
set PY=D:\WarThunderOffline\WarThunderOffline\runtime\python\python.exe
set TARGET=%~1
if %TARGET%==" set /p TARGET=Enter mod id to disable: 
%PY% -X utf8 %~dp0scriptmod.py disable %TARGET%
exit /b %errorlevel%
