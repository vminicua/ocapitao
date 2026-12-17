@echo off
title O Capitao
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start_ocapitao.ps1"
if errorlevel 1 pause
