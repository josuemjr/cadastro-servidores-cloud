"""Testes do dashboard."""

from datetime import date

import pytest

from app.services.dashboard_service import DashboardService
from app.services.idade_service import calcular_idades


def test_dashboard_kpis():
    service = DashboardService()
    data = service.get_dashboard()
    assert data.kpis.total_servidores > 0
    assert len(data.por_sexo) > 0
    assert len(data.por_categoria) > 0
    assert len(data.por_raca_cor) > 0
    assert len(data.por_escolaridade) > 0
    assert len(data.por_deficiencia) > 0
    assert len(data.por_turno) > 0
    assert not hasattr(data, "por_disciplina") or "por_disciplina" not in data.model_fields


def test_aniversariantes():
    service = DashboardService()
    dados = service.get_aniversariantes(0)
    assert isinstance(dados, list)
    for item in dados:
        assert item["idade_completar"] >= item["idade_atual"]


def test_idade_completar_todos_servidores():
    """Todos os aniversariantes: completará = idade no próximo aniversário."""
    from app.services.idade_service import calcular_idades

    service = DashboardService()
    ref = date.today()
    dados = service.get_aniversariantes(-1)
    for item in dados:
        assert item["idade_completar"] >= item["idade_atual"]
        assert item["idade_completar"] - item["idade_atual"] in (0, 1)
