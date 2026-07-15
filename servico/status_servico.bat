@echo off
chcp 65001 >nul
title Status do Servico - Cadastro de Servidores
color 0B

cd /d "%~dp0.."

echo.
echo  ========================================================
echo    STATUS — Cadastro de Servidores
echo  ========================================================
echo.

sc query CadastroServidores 2>nul | findstr /i "SERVICE_NAME STATE"
if errorlevel 1 (
    echo  Servico NAO instalado neste computador.
    echo  Use servico\instalar_servico.bat ^(como Administrador^).
) else (
    echo.
)

for /f "tokens=2 delims==" %%P in ('findstr /b /c:"PORT=" ".env" 2^>nul') do set APP_PORT=%%P
if not defined APP_PORT set APP_PORT=8001

echo  Porta: %APP_PORT%
echo  Local: http://localhost:%APP_PORT%
echo.

for /f "tokens=2 delims=:" %%A in ('ipconfig ^| findstr /c:"IPv4"') do (
    for /f "tokens=1" %%B in ("%%A") do (
        echo  Rede:  http://%%B:%APP_PORT%
    )
)

echo.
pause
