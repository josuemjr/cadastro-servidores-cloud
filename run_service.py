"""Ponto de entrada do servidor em modo serviço / rede (sem navegador e sem auto-shutdown)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Garante o diretório do projeto no path e como CWD
ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Modo serviço: nunca encerra por inatividade do navegador
os.environ.pop("AUTO_SHUTDOWN", None)
os.environ["CADASTRO_SERVICE_MODE"] = "1"


def main() -> None:
    import uvicorn

    from app.core.config import get_settings

    settings = get_settings()
    config = uvicorn.Config(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=False,
    )
    server = uvicorn.Server(config)
    server.run()


if __name__ == "__main__":
    main()
