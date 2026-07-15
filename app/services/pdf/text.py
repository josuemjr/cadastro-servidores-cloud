"""Helpers de texto plano para células PDF."""

from __future__ import annotations

import re
from typing import Any


def _texto_plano(valor: Any) -> str:
    t = re.sub(r"[\s\r\n]+", " ", str(valor or "").strip())
    return t or "—"


def _texto_lista_plano(valores: list[str], separador: str = "; ") -> str:
    partes = [_texto_plano(v) for v in valores if _texto_plano(v) != "—"]
    return separador.join(partes) if partes else "—"
