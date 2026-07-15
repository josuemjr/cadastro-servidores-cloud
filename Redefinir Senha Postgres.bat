@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Redefinir Senha PostgreSQL

:: Reabre como Administrador se necessario
net session >nul 2>&1
if errorlevel 1 (
  echo Solicitando permissao de Administrador...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)

if exist venv\Scripts\python.exe (
  set "PY=%~dp0venv\Scripts\python.exe"
) else (
  set "PY=python"
)

"%PY%" "%~dp0scripts\redefinir_senha_postgres.py"
exit /b %ERRORLEVEL%
