@echo off
chcp 65001 >nul
title O Capitao - ligar o site
set DJANGO_SETTINGS_MODULE=config.settings.local
set PYTHONUTF8=1
cd /d "%~dp0backend"
"%~dp0.venv\Scripts\python.exe" manage.py migrate website
if errorlevel 1 goto fim
"%~dp0.venv\Scripts\python.exe" manage.py ligar_site %*
:fim
pause
