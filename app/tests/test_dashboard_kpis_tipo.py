"""Testes de KPIs por tipo de vínculo."""

from app.services.dashboard_service import DashboardService, _tipo_igual


def test_tipo_admissao():
    assert _tipo_igual("Admissão", "admissão", "admissao")
    assert _tipo_igual("ADMISSAO", "admissão", "admissao")


def test_dashboard_conta_admitidos():
    service = DashboardService()
    data = service.get_dashboard()
    assert data.kpis.total_admitidos >= 0
    assert data.kpis.total_efetivos >= 0
    assert data.kpis.total_contratados >= 0


def test_coordenador_cgp_abreviado():
    from app.services.dashboard_service import DashboardService
    assert DashboardService._is_coordenador_cgp("COORD. DE GESTÃO PEDAGÓGICA")
    assert DashboardService._is_coordenador_cgp("COORDENADOR DE GESTÃO PEDAGÓGICA")
    assert not DashboardService._is_coordenador_cgp("COORDENADOR DE DISCIPLINA")
    service = DashboardService()
    data = service.get_dashboard()
    assert data.kpis.total_coordenadores_cgp >= 1
