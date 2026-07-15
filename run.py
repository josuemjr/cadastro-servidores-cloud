"""Script de inicialização do servidor (modo escola estável)."""



import json

import os

import socket

import sys

import threading

import time

import urllib.error

import urllib.request

import webbrowser



import uvicorn



from app.core.auto_shutdown import start_monitor

from app.core.config import get_settings





def _abrir_navegador(porta: int) -> None:

    """Abre o navegador após o servidor iniciar."""

    if os.environ.get("OPEN_BROWSER", "1") == "0":

        return

    time.sleep(1.5)

    webbrowser.open(f"http://localhost:{porta}/auth/login")





def _porta_em_uso(porta: int) -> bool:

    """True se a porta já estiver ocupada em IPv4."""

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:

        sock.settimeout(0.5)

        try:

            sock.bind(("0.0.0.0", porta))

            return False

        except OSError:

            return True





def _titulo_openapi(porta: int) -> str | None:

    """Lê o título do OpenAPI em localhost (se houver API FastAPI)."""

    url = f"http://127.0.0.1:{porta}/openapi.json"

    try:

        with urllib.request.urlopen(url, timeout=1.5) as resp:

            data = json.loads(resp.read().decode("utf-8", errors="replace"))

            return str((data.get("info") or {}).get("title") or "").strip() or None

    except (urllib.error.URLError, TimeoutError, OSError, ValueError):

        return None





def _usar_reload() -> bool:

    """

    Reload desligado por padrão (escola / OneDrive).

    Só ativa com CADASTRO_RELOAD=1 (uso de desenvolvimento explícito).

    """

    return os.environ.get("CADASTRO_RELOAD", "0").strip() == "1"





def _resolver_porta(settings) -> int:

    """

    Usa SEMPRE a porta do .env (padrão 8001).

    Se o próprio Cadastro já estiver rodando, só abre o navegador.

    Se outro processo ocupar a porta, encerra com instrução clara

    (não muda para 8002 — evita quebrar atalhos e clientes na rede).

    """

    porta = int(settings.port)

    esperado = (settings.app_name or "Cadastro de Servidores").strip()



    if not _porta_em_uso(porta):

        return porta



    titulo = _titulo_openapi(porta)

    if titulo and esperado.lower() in titulo.lower():

        print()

        print(f"  O sistema já está em execução em http://localhost:{porta}")

        print("  Abrindo o navegador...")

        print()

        webbrowser.open(f"http://localhost:{porta}/auth/login")

        sys.exit(0)



    print()

    print(f"  [ERRO] A porta {porta} já está em uso.")

    if titulo:

        print(f"  Sistema detectado nessa porta: {titulo}")

    else:

        print("  Há outro programa usando essa porta.")

    print()

    print("  Na escola a porta do Cadastro DEVE ser 8001.")

    print("  Use:  Reiniciar Cadastro.bat  (na pasta do sistema)")

    print("  Ou encerre o processo antigo no Gerenciador de Tarefas.")

    print("  Nao altere PORT no .env sem atualizar firewall e atalhos.")

    print()

    sys.exit(1)





if __name__ == "__main__":

    settings = get_settings()

    porta = _resolver_porta(settings)



    # Garante que descoberta de rede / settings usem a porta efetiva

    os.environ["PORT"] = str(porta)

    get_settings.cache_clear()

    settings = get_settings()



    usar_reload = _usar_reload()

    if settings.debug and not usar_reload:

        print("  [INFO] DEBUG=true no .env, mas reload continua DESLIGADO.")

        print("         (Escola estável. Para reload: CADASTRO_RELOAD=1)")

        print()



    threading.Thread(

        target=_abrir_navegador,

        args=(porta,),

        daemon=True,

    ).start()



    print(f"  Cadastro de Servidores em http://0.0.0.0:{porta}")

    print(f"  Login local: http://127.0.0.1:{porta}/auth/login")

    print(f"  Reload: {'ligado' if usar_reload else 'desligado'}")

    print()



    config = uvicorn.Config(

        "app.main:app",

        host=settings.host,

        port=porta,

        reload=usar_reload,

    )

    server = uvicorn.Server(config)

    start_monitor(server)

    server.run()


