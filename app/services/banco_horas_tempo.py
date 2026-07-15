"""Utilitários de tempo para Banco de Horas (sem I/O)."""

from __future__ import annotations

import re
from typing import Any


def parse_horas_para_minutos(valor: Any) -> int:
    """
    Converte texto/número em minutos totais.
    Aceita: 42h30, 42h30min, 42:30, 2h, 30min, 2,5 (horas decimais), 150 (minutos se int puro >= 0).
    """
    if valor is None or str(valor).strip() == "":
        raise ValueError("Informe a quantidade de horas")
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        # número puro: interpreta como horas decimais
        minutos = int(round(float(valor) * 60))
        if minutos < 0:
            raise ValueError("Quantidade de horas não pode ser negativa")
        return minutos

    s = str(valor).strip().lower().replace(",", ".")
    s = re.sub(r"\s+", "", s)

    m = re.fullmatch(r"(\d+):([0-5]?\d)", s)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2))

    m = re.fullmatch(r"(\d+)h(?:([0-5]?\d)(?:min)?)?", s)
    if m:
        h = int(m.group(1))
        mi = int(m.group(2) or 0)
        return h * 60 + mi

    m = re.fullmatch(r"(\d+)min", s)
    if m:
        return int(m.group(1))

    m = re.fullmatch(r"(\d+(?:\.\d+)?)", s)
    if m:
        return int(round(float(m.group(1)) * 60))

    raise ValueError("Formato de horas inválido. Use ex.: 8h, 2h30, 02:30 ou 1,5")


def formatar_minutos(minutos: int | None) -> str:
    if minutos is None:
        return "0h00min"
    sinal = "-" if minutos < 0 else ""
    m = abs(int(minutos))
    h, mi = divmod(m, 60)
    return f"{sinal}{h}h{mi:02d}min"
