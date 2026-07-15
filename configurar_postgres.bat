@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Configurar PostgreSQL - Cadastro de Servidores

if exist venv\Scripts\python.exe (
  set "PY=%~dp0venv\Scripts\python.exe"
) else (
  set "PY=python"
)

echo.
echo Se a senha nao aparecer ao digitar, continue digitando e pressione Enter.
echo.
"%PY%" -m scripts.configurar_postgres
set "ERR=%ERRORLEVEL%"
echo.
if not "%ERR%"=="0" (
  echo Configuracao falhou. Codigo: %ERR%
) else (
  echo Configuracao finalizada.
)
echo.
pause
exit /b %ERR%
