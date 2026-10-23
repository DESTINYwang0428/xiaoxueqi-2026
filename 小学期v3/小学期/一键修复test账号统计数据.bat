@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" "%~dp0fix_test_account_stats.py"
pause
