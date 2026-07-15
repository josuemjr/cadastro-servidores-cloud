"""Descoberta automática do servidor na rede local (UDP).

Protocolo:
  Cliente envia broadcast: CADASTRO_SERVIDORES_DISCOVER
  Servidor responde:       CADASTRO_SERVIDORES_OK|<porta>|<hostname>|<ip>
"""

from __future__ import annotations

import socket
import threading

from loguru import logger

DISCOVERY_PORT = 38477
DISCOVER_MSG = b"CADASTRO_SERVIDORES_DISCOVER"
OK_PREFIX = "CADASTRO_SERVIDORES_OK|"

_stop = threading.Event()
_thread: threading.Thread | None = None


def _ip_local() -> str:
    """Obtém o IPv4 da interface usada para sair na LAN."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def _montar_resposta(porta: int) -> bytes:
    host = socket.gethostname()
    ip = _ip_local()
    return f"{OK_PREFIX}{porta}|{host}|{ip}".encode("utf-8")


def start_discovery_responder(porta: int = 8001) -> None:
    """Inicia thread que responde a pedidos de descoberta na LAN."""
    global _thread
    if _thread and _thread.is_alive():
        return

    _stop.clear()
    resposta = _montar_resposta(porta)

    def _loop() -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.bind(("", DISCOVERY_PORT))
            sock.settimeout(1.0)
            logger.info(
                f"Descoberta de rede ativa (UDP {DISCOVERY_PORT}) — "
                f"resposta: {resposta.decode('utf-8', errors='replace')}"
            )
            while not _stop.is_set():
                try:
                    data, addr = sock.recvfrom(1024)
                except socket.timeout:
                    continue
                except OSError:
                    break
                if data.strip() == DISCOVER_MSG:
                    try:
                        sock.sendto(_montar_resposta(porta), addr)
                    except OSError as exc:
                        logger.warning(f"Falha ao responder descoberta para {addr}: {exc}")
        except OSError as exc:
            logger.warning(f"Descoberta de rede indisponível (UDP {DISCOVERY_PORT}): {exc}")
        finally:
            sock.close()

    _thread = threading.Thread(target=_loop, name="network-discovery", daemon=True)
    _thread.start()


def stop_discovery_responder() -> None:
    _stop.set()


def discover_server(timeout: float = 3.0) -> dict[str, str] | None:
    """Cliente: localiza o servidor na LAN. Retorna dict com port, host, ip."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.settimeout(timeout)
        sock.sendto(DISCOVER_MSG, ("255.255.255.255", DISCOVERY_PORT))
        while True:
            data, _addr = sock.recvfrom(1024)
            texto = data.decode("utf-8", errors="replace").strip()
            if not texto.startswith(OK_PREFIX):
                continue
            partes = texto[len(OK_PREFIX):].split("|")
            if len(partes) < 3:
                continue
            return {"port": partes[0], "host": partes[1], "ip": partes[2]}
    except (socket.timeout, OSError):
        return None
    finally:
        sock.close()


def url_do_servidor(info: dict[str, str], preferir_ip: bool = True) -> str:
    porta = info.get("port") or "8001"
    alvo = info.get("ip") if preferir_ip else info.get("host")
    if not alvo:
        alvo = info.get("host") or info.get("ip") or "localhost"
    return f"http://{alvo}:{porta}"
