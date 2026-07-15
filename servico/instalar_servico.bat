@echo off
chcp 65001 >nul
title Instalar Servico - Cadastro de Servidores
color 0B

cd /d "%~dp0.."

net session >nul 2>&1
if errorlevel 1 (
    echo.
    echo  ========================================================
    echo    E necessario executar como ADMINISTRADOR
    echo  ========================================================
    echo.
    echo  Clique com o botao direito neste arquivo e escolha
    echo  "Executar como administrador".
    echo.
    pause
    exit /b 1
)

echo.
echo  ========================================================
echo    INSTALAR SERVICO DO WINDOWS
echo    Cadastro de Servidores
echo  ========================================================
echo.
echo  Isso NAO altera o uso normal via iniciar.bat no seu PC.
echo  O servico e opcional para o computador servidor da escola.
echo.

if not exist "venv\Scripts\python.exe" (
    echo  [ERRO] Ambiente virtual nao encontrado.
    echo  Execute primeiro o iniciar.bat uma vez para criar o venv.
    echo.
    pause
    exit /b 1
)

echo  [1/5] Garantindo pywin32...
venv\Scripts\pip.exe install "pywin32>=306" -q
if errorlevel 1 (
    echo  [ERRO] Falha ao instalar pywin32.
    pause
    exit /b 1
)
venv\Scripts\python.exe venv\Scripts\pywin32_postinstall.py -install >nul 2>&1

echo  [2/5] Removendo instalacao anterior ^(se existir^)...
venv\Scripts\python.exe app\core\windows_service.py stop >nul 2>&1
venv\Scripts\python.exe app\core\windows_service.py remove >nul 2>&1

echo  [3/5] Registrando servico...
venv\Scripts\python.exe app\core\windows_service.py --startup auto install
if errorlevel 1 (
    echo  [ERRO] Falha ao instalar o servico.
    pause
    exit /b 1
)

echo  [4/5] Liberando portas no Firewall...
netsh advfirewall firewall delete rule name="Cadastro de Servidores" >nul 2>&1
netsh advfirewall firewall delete rule name="Cadastro de Servidores Discovery" >nul 2>&1
for /f "tokens=2 delims==" %%P in ('findstr /b /c:"PORT=" ".env" 2^>nul') do set APP_PORT=%%P
if not defined APP_PORT set APP_PORT=8001
netsh advfirewall firewall add rule name="Cadastro de Servidores" dir=in action=allow protocol=TCP localport=%APP_PORT% profile=private,domain >nul
netsh advfirewall firewall add rule name="Cadastro de Servidores Discovery" dir=in action=allow protocol=UDP localport=38477 profile=private,domain >nul
if errorlevel 1 (
    echo  [AVISO] Nao foi possivel criar todas as regras do Firewall automaticamente.
    echo          Libere manualmente TCP %APP_PORT% e UDP 38477 ^(entrada^).
) else (
    echo         Regras criadas: TCP %APP_PORT% e UDP 38477.
)

echo  [5/5] Iniciando servico...
venv\Scripts\python.exe app\core\windows_service.py start
if errorlevel 1 (
    echo  [ERRO] Servico instalado, mas nao iniciou.
    echo  Verifique o Visualizador de Eventos do Windows.
    pause
    exit /b 1
)

echo.
echo  ========================================================
echo    SERVICO INSTALADO E EM EXECUCAO
echo  ========================================================
echo.
echo  Nome do servico: CadastroServidores
echo  Inicio: automatico ^(com o Windows^)
echo.
echo  Neste computador:  http://localhost:%APP_PORT%
echo.

for /f "tokens=2 delims=:" %%A in ('ipconfig ^| findstr /c:"IPv4"') do (
    for /f "tokens=1" %%B in ("%%A") do (
        echo  Na rede da escola:   http://%%B:%APP_PORT%
    )
)

echo.
echo  Os demais computadores NAO precisam anotar o IP.
echo  Copie para eles o arquivo:
echo    "Acessar Cadastro de Servidores.bat"
echo  ^(ou o .vbs^) — ao clicar, o navegador abre sozinho.
echo.
echo  Para gerenciar: pasta servico\ ^(status, parar, remover^)
echo.
pause
