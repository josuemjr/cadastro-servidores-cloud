"""Motor de cálculo ATS / Licença-Prêmio (sem I/O — fácil de testar e remover)."""

from __future__ import annotations

from datetime import date, timedelta

from app.core.timeutil import today_br
from typing import Any


def add_years(d: date, years: int) -> date:
    """Soma anos civis; 29/02 vira 28/02 no ano não bissexto."""
    try:
        return d.replace(year=d.year + years)
    except ValueError:
        return d.replace(year=d.year + years, day=28)


def dias_periodo(inicio: date, fim: date) -> int:
    """Dias inclusivos do intervalo."""
    if fim < inicio:
        return 0
    return (fim - inicio).days + 1


def situacao_ats(dias_restantes: int, limiar_proximo: int = 90) -> str:
    if dias_restantes < 0:
        return "Vencido"
    if dias_restantes <= limiar_proximo:
        return "Próximo do vencimento"
    return "Em andamento"


def situacao_lp(dias_restantes: int, limiar_proximo: int = 90) -> str:
    if dias_restantes <= 0:
        return "Adquirida"
    if dias_restantes <= limiar_proximo:
        return "Próxima da aquisição"
    return "Em andamento"


def calcular_previsao(
    data_base: date,
    anos: int,
    dias_impacto: int = 0,
    *,
    hoje: date | None = None,
    limiar_proximo: int = 90,
    tipo: str = "ats",
) -> dict[str, Any]:
    """
    Previsão = data_base + anos + dias de intercorrências que impactam.
    dias_restantes negativo = já passou da data prevista.
    """
    referencia = hoje or today_br()
    original = add_years(data_base, max(0, int(anos)))
    prevista = original + timedelta(days=max(0, int(dias_impacto)))
    dias_restantes = (prevista - referencia).days
    if tipo == "lp":
        situacao = situacao_lp(dias_restantes, limiar_proximo)
    else:
        situacao = situacao_ats(dias_restantes, limiar_proximo)
    return {
        "previsao_original": original.isoformat(),
        "proxima_prevista": prevista.isoformat(),
        "dias_restantes": dias_restantes,
        "dias_impacto": max(0, int(dias_impacto)),
        "situacao": situacao,
    }
