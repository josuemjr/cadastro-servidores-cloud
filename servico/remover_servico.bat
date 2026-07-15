@echo off
chcp 65001 >nul
title Remover Servico - Cadastro de Servidores
color 0C

cd /d "%~dp0.."

net session >nul 2>&1
if errorlevel 1 (
    echo.
    echo  Execute como ADMINISTRADOR ^(botao direito^).
    echo.
    pause
    exit /b 1
)

echo.
echo  Removendo servico CadastroServidores...
echo.

if exist "venv\Scripts\python.exe" (
    venv\Scripts\python.exe app\core\windows_service.py stop >nul 2>&1
    venv\Scripts\python.exe app\core\windows_service.py remove
) else (
    sc stop CadastroServidores >nul 2>&1
    sc delete CadastroServidores >nul 2>&1
)

netsh advfirewall firewall delete rule name="Cadastro de Servidores" >nul 2>&1
netsh advfirewall firewall delete rule name="Cadastro de Servidores Discovery" >nul 2>&1

echo.
echo  Servico removido. O uso via iniciar.bat continua normal.
echo.
pause
