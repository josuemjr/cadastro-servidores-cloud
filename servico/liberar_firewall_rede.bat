@echo off
chcp 65001 >nul
title Liberar Firewall - Cadastro de Servidores
cd /d "%~dp0.."

net session >nul 2>&1
if errorlevel 1 (
    echo.
    echo  Execute como ADMINISTRADOR ^(botao direito^).
    echo.
    pause
    exit /b 1
)

for /f "tokens=2 delims==" %%P in ('findstr /b /c:"PORT=" ".env" 2^>nul') do set APP_PORT=%%P
if not defined APP_PORT set APP_PORT=8001

echo.
echo  Liberando TCP %APP_PORT% e UDP 38477 no Firewall...
netsh advfirewall firewall delete rule name="Cadastro de Servidores" >nul 2>&1
netsh advfirewall firewall delete rule name="Cadastro de Servidores Discovery" >nul 2>&1
netsh advfirewall firewall add rule name="Cadastro de Servidores" dir=in action=allow protocol=TCP localport=%APP_PORT% profile=private,domain
netsh advfirewall firewall add rule name="Cadastro de Servidores Discovery" dir=in action=allow protocol=UDP localport=38477 profile=private,domain
echo.
echo  Pronto. Use "Acessar Cadastro de Servidores.bat" nos outros PCs.
echo.
pause
