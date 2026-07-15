@echo off
chcp 65001 >nul
title Cadastro de Servidores
color 0B

cd /d "%~dp0"

echo.
echo  ========================================================
echo    CADASTRO DE SERVIDORES - Sistema Escolar
echo    Secretaria da Educacao do Estado de Sao Paulo
echo  ========================================================
echo.

REM Verifica Python
where python >nul 2>&1
if errorlevel 1 (
    echo  [ERRO] Python nao encontrado.
    echo  Instale Python 3.12 ou superior em: https://www.python.org/downloads/
    echo  Marque a opcao "Add Python to PATH" durante a instalacao.
    echo.
    pause
    exit /b 1
)

REM Cria ambiente virtual na primeira execucao
if not exist "venv\Scripts\python.exe" (
    echo  [1/3] Criando ambiente virtual...
    python -m venv venv
    if errorlevel 1 (
        echo  [ERRO] Falha ao criar ambiente virtual.
        pause
        exit /b 1
    )
)

call venv\Scripts\activate.bat

REM Instala dependencias se necessario
if not exist "venv\.deps_ok" (
    echo  [2/3] Instalando dependencias ^(primeira vez^)...
    pip install -r requirements.txt -q
    if errorlevel 1 (
        echo  [ERRO] Falha ao instalar dependencias.
        pause
        exit /b 1
    )
    echo ok > venv\.deps_ok
)

REM Cria arquivo de configuracao se nao existir
if not exist ".env" (
    copy .env.example .env >nul
    echo  [3/3] Arquivo de configuracao criado.
) else (
    echo  [3/3] Configuracao OK.
)

echo.
echo  Iniciando o sistema...
echo  Endereco FIXO: http://localhost:8001
echo  ^(A porta 8000 fica reservada ao Registro de Matriculas.^)
echo  Reload automatico: DESLIGADO ^(escola estavel^).
echo.
echo  Se a porta 8001 estiver ocupada por processo antigo:
echo    use  Reiniciar Cadastro.bat  ^(pasta acima^)
echo.
echo  Ao fechar o navegador, o sistema sera encerrado apos cerca de 60 minutos
echo  sem sinal de uso ^(ou imediatamente: Ctrl+C nesta janela^).
echo.
echo  PC servidor na rede: Iniciar Ambos os Sistemas.vbs
echo  Firewall: servico\liberar_firewall_rede.bat ^(como Administrador^)
echo.
echo  --------------------------------------------------------
echo.

set AUTO_SHUTDOWN=1
set CADASTRO_RELOAD=0
venv\Scripts\python.exe run.py
set EXITCODE=%ERRORLEVEL%

echo.
if %EXITCODE% EQU 0 (
    echo  Sistema encerrado.
    timeout /t 2 >nul
    exit /b 0
)

echo  Sistema encerrado com erro.
pause
exit /b %EXITCODE%
