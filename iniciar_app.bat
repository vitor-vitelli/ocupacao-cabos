@echo off
rem Inicia o app de Ocupacao de Cabos e abre o navegador em http://127.0.0.1:8765
cd /d "%~dp0"
set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not exist "%PY%" set "PY=py"
"%PY%" app\servidor.py --abrir
pause
