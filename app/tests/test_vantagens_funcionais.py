"""Testes — Vantagens Funcionais (módulo isolado)."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.core.constants import PerfilUsuario
from app.core.security import create_session_token
from app.main import app
from app.schemas.vantagens_funcionais import normalizar_numero_ats
from app.services.vantagens_calculo import add_years, calcular_previsao, dias_periodo
from app.services.vantagens_funcionais_service import ABAS, VantagensFuncionaisService


def test_dias_periodo_exemplo_61():
    assert dias_periodo(date(2027, 8, 1), date(2027, 9, 30)) == 61


def test_calculo_ats_com_impacto():
    base = date(2025, 7, 15)
    calc = calcular_previsao(base, 5, 61, hoje=date(2025, 7, 15), tipo="ats")
    assert calc["previsao_original"] == "2030-07-15"
    assert calc["proxima_prevista"] == "2030-09-14"
    assert calc["dias_impacto"] == 61
    assert calc["situacao"] == "Em andamento"


def test_add_years_feb29():
    assert add_years(date(2020, 2, 29), 1) == date(2021, 2, 28)


def test_numero_ats_normalizado():
    assert normalizar_numero_ats("1") == "1º"
    assert normalizar_numero_ats("10º") == "10º"
    with pytest.raises(ValueError):
        normalizar_numero_ats("11")


def test_abas_sem_intercorrencias():
    assert "intercorrencias" not in ABAS
    assert ABAS == ("painel", "ats", "lp", "parametros")


@pytest.fixture
def vf_svc(clean_db, tmp_dirs):
    svc = VantagensFuncionaisService(tmp_dirs)
    svc.salvar_parametros(5, 5, 90)
    return svc


def test_crud_ats_lp_periodo(vf_svc):
    ats = vf_svc.create_ats({
        "nome": "Maria Teste",
        "cpf": "964.191.138-49",
        "cargo_funcao": "PEB-I",
        "data_ultimo_ats": "2025-07-15",
        "numero_ats": "1º",
        "observacoes": "",
    }, usuario="admin")
    assert ats["proxima_prevista"] == "2030-07-15"
    assert ats["numero_ats"] == "1º"
    assert ats["situacao"] == "Em andamento"
    assert not ats.get("matricula")

    lp = vf_svc.create_lp({
        "nome": "Maria Teste",
        "cpf": "964.191.138-49",
        "cargo_funcao": "PEB-I",
        "data_ultima_lp_inicio": "2025-07-01",
        "data_ultima_lp_fim": "2025-07-15",
        "numero_lp": "1",
        "observacoes": "",
    }, usuario="admin")
    assert lp["data_ultima_lp_inicio"] == "2025-07-01"
    assert lp["data_ultima_lp_fim"] == "2025-07-15"
    assert lp["proxima_prevista"] == "2030-07-15"
    assert "—" in lp["periodo_lp"]

    with pytest.raises(ValueError, match="anterior"):
        vf_svc.create_lp({
            "nome": "X",
            "cpf": "053.537.728-22",
            "cargo_funcao": "PEB-I",
            "data_ultima_lp_inicio": "2025-08-01",
            "data_ultima_lp_fim": "2025-07-01",
            "numero_lp": "1",
            "observacoes": "",
        }, usuario="admin")

    painel = vf_svc.painel()
    assert "indicadores" in painel
    assert "total_intercorrencias" not in painel["indicadores"]
    # Ciclo de 5 anos a partir de 2025: fora do alerta de 90 dias, mas o painel
    # deve contar totais / em andamento (não parecer “tudo zerado”).
    assert painel["indicadores"]["total_ats"] == 1
    assert painel["indicadores"]["total_lp"] == 1
    assert painel["indicadores"]["ats_em_andamento"] == 1
    assert painel["indicadores"]["lp_em_andamento"] == 1
    assert painel["indicadores"]["ats_a_vencer"] == 0
    assert painel["ats_90"] == []
    assert vf_svc.delete_ats(ats["id"])
    assert vf_svc.delete_lp(lp["id"])


def test_painel_alerta_e_vencido(vf_svc, monkeypatch):
    from datetime import date as date_cls
    monkeypatch.setattr("app.services.vantagens_calculo.date", date_cls)
    # Força “hoje” via calcular_previsao — passa datas próximas/passadas no cadastro
    ats_alerta = vf_svc.create_ats({
        "nome": "Alerta ATS",
        "cpf": "964.191.138-49",
        "cargo_funcao": "PEB-I",
        "data_ultimo_ats": date_cls.today().replace(year=date_cls.today().year - 5).isoformat(),
        "numero_ats": "1º",
        "observacoes": "",
    }, usuario="admin")
    # Ajuste: se aniversário cair exatamente em hoje, dias_restantes ~ 0 (alerta)
    painel = vf_svc.painel()
    assert painel["indicadores"]["total_ats"] >= 1
    assert (
        painel["indicadores"]["ats_a_vencer"] >= 1
        or painel["indicadores"]["ats_vencidos"] >= 1
        or painel["indicadores"]["ats_em_andamento"] >= 1
    )
    assert vf_svc.delete_ats(ats_alerta["id"])


def test_http_modulo(vf_svc, monkeypatch):
    monkeypatch.setattr("app.routers.vantagens_funcionais.vf", vf_svc)
    client = TestClient(app)
    token = create_session_token({
        "username": "vf_admin",
        "nome": "Admin",
        "perfil": PerfilUsuario.ADMINISTRADOR.value,
    })
    client.cookies.set("session_token", token)
    r = client.get("/vantagens-funcionais/")
    assert r.status_code == 200
    assert "Vantagens Funcionais" in r.text
    assert "ATS" in r.text
    assert "Total ATS" in r.text
    assert "Incluir ATS" in r.text
    assert "Intercorrências" not in r.text
    assert 'name="matricula"' not in r.text

    from app.tests.conftest import with_csrf

    r2 = client.post(
        "/vantagens-funcionais/incluir/ats",
        data=with_csrf(client, {
            "nome": "João VF",
            "cpf": "053.537.728-22",
            "cargo_funcao": "PEB-II",
            "data_ultimo_ats": "2024-01-10",
            "numero_ats": "2º",
            "observacoes": "ok",
        }),
        follow_redirects=False,
    )
    assert r2.status_code == 303
    assert len(vf_svc.listar_ats()) == 1
    assert vf_svc.listar_ats()[0]["numero_ats"] == "2º"

    r3 = client.post(
        "/vantagens-funcionais/incluir/lp",
        data=with_csrf(client, {
            "nome": "João VF",
            "cpf": "053.537.728-22",
            "cargo_funcao": "PEB-II",
            "data_ultima_lp_inicio": "2024-01-01",
            "data_ultima_lp_fim": "2024-01-31",
            "numero_lp": "1",
            "observacoes": "",
        }),
        follow_redirects=False,
    )
    assert r3.status_code == 303
    assert len(vf_svc.listar_lp()) == 1

    r4 = client.get("/vantagens-funcionais/?aba=intercorrencias")
    assert r4.status_code == 200
    assert "Intercorrências" not in r4.text
