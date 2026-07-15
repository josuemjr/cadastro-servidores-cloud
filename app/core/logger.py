"""Configuração de logging estruturado com Loguru."""

import sys
from pathlib import Path

from loguru import logger

from app.core.config import get_settings


def setup_logger() -> None:
    """Configura handlers de log para console e arquivo."""
    settings = get_settings()
    settings.logs_dir.mkdir(parents=True, exist_ok=True)

    logger.remove()
    logger.add(
        sys.stderr,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan> - <level>{message}</level>",
        level="DEBUG" if settings.debug else "INFO",
    )
    logger.add(
        settings.logs_dir / "app_{time:YYYY-MM-DD}.log",
        rotation="00:00",
        retention="30 days",
        compression="zip",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level} | {name}:{function} | {message}",
        level="INFO",
    )
    logger.add(
        settings.logs_dir / "security_{time:YYYY-MM-DD}.log",
        rotation="00:00",
        retention="90 days",
        filter=lambda record: "security" in record["extra"],
        format="{time:YYYY-MM-DD HH:mm:ss} | {level} | {message}",
        level="INFO",
    )


def get_security_logger():
    """Retorna logger com tag de segurança."""
    return logger.bind(security=True)
