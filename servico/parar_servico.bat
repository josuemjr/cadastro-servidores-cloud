@echo off
chcp 65001 >nul
title Parar Servico - Cadastro de Servidores
cd /d "%~dp0.."

net session >nul 2>&1
if errorlevel 1 (
    echo Execute como ADMINISTRADOR.
    pause
    exit /b 1
)

if exist "venv\Scripts\python.exe" (
    venv\Scripts\python.exe app\core\windows_service.py stop
) else (
    sc stop CadastroServidores
)
echo.
pause
