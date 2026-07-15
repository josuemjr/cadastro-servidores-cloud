@echo off
chcp 65001 >nul
title Iniciar Servico - Cadastro de Servidores
cd /d "%~dp0.."

net session >nul 2>&1
if errorlevel 1 (
    echo Execute como ADMINISTRADOR.
    pause
    exit /b 1
)

if exist "venv\Scripts\python.exe" (
    venv\Scripts\python.exe app\core\windows_service.py start
) else (
    sc start CadastroServidores
)
echo.
pause
