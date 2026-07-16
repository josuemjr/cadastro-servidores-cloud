"""Fuso horário oficial do sistema: America/Sao_Paulo (Campinas/SP).

Local (Windows) e nuvem (Render/UTC) passam a usar o mesmo relógio de negócio.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

APP_TZ = ZoneInfo("America/Sao_Paulo")
APP_TZ_NAME = "America/Sao_Paulo"


def now_utc() -> datetime:
    """Agora em UTC (aware) — preferido para colunas timestamptz."""
    return datetime.now(timezone.utc)


def now_br() -> datetime:
    """Agora no fuso de São Paulo/Campinas (aware)."""
    return datetime.now(APP_TZ)


def today_br() -> date:
    """Data civil de hoje em São Paulo/Campinas."""
    return now_br().date()


def to_br(dt: datetime | None) -> datetime | None:
    """Converte datetime para America/Sao_Paulo.

    Naive é tratado como horário de Brasília (legado local).
    """
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=APP_TZ)
    return dt.astimezone(APP_TZ)


def format_br(dt: datetime | date | None, fmt: str = "%d/%m/%Y %H:%M:%S") -> str:
    """Formata data/hora para exibição no fuso de Brasília."""
    if dt is None:
        return ""
    if isinstance(dt, datetime):
        local = to_br(dt)
        return local.strftime(fmt) if local else ""
    return dt.strftime(fmt if "%H" not in fmt else "%d/%m/%Y")


def stamp_br(fmt: str = "%d/%m/%Y %H:%M:%S") -> str:
    """Carimbo de data/hora atual em Brasília."""
    return now_br().strftime(fmt)
