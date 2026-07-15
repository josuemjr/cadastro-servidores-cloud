"""Monitor de encerramento automático quando o navegador é fechado."""

from __future__ import annotations

import os
import threading
import time

# Tempo sem heartbeat antes de encerrar (aba em segundo plano pode atrasar pings).
HEARTBEAT_TIMEOUT_SECONDS = 60 * 60  # 60 minutos
FIRST_HEARTBEAT_WAIT_SECONDS = 180

_last_heartbeat: float | None = None
_lock = threading.Lock()


def is_enabled() -> bool:
    return os.environ.get("AUTO_SHUTDOWN") == "1"


def record_heartbeat() -> None:
    global _last_heartbeat
    with _lock:
        _last_heartbeat = time.monotonic()


def reset_heartbeat() -> None:
    global _last_heartbeat
    with _lock:
        _last_heartbeat = None


def start_monitor(server) -> None:
    """Encerra o servidor se o navegador parar de enviar sinais de vida."""
    if not is_enabled():
        return

    reset_heartbeat()

    def _monitor() -> None:
        time.sleep(2)
        deadline = time.monotonic() + FIRST_HEARTBEAT_WAIT_SECONDS
        while time.monotonic() < deadline:
            with _lock:
                if _last_heartbeat is not None:
                    break
            time.sleep(0.5)
        else:
            return

        while True:
            time.sleep(5)
            with _lock:
                last = _last_heartbeat
            if last is not None and time.monotonic() - last > HEARTBEAT_TIMEOUT_SECONDS:
                server.should_exit = True
                break

    threading.Thread(target=_monitor, daemon=True).start()
