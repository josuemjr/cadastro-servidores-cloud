"""Testes — Banco de Horas (módulo isolado)."""

import pytest
from fastapi.testclient import TestClient

from app.core.constants import PerfilUsuario
from app.core.security import create_session_token
from app.main import app
from app.services.banco_horas_service import BancoHorasService
from app.services.banco_horas_tempo import formatar_minutos, parse_horas_para_minutos


def test_parse_format_horas():
    assert parse_horas_para_minutos("42h30") == 42 * 60 + 30
    assert parse_horas_para_minutos("8h") == 480
    assert parse_horas_para_minutos("02:30") == 150
    assert parse_horas_para_minutos("1,5") == 90
    assert formatar_minutos(2550) == "42h30min"
    assert formatar_minutos(480) == "8h00min"


@pytest.fixture
def bh_svc(clean_db, tmp_dirs):
    return BancoHorasService(tmp_dirs)


def test_saldo_credito_debito(bh_svc):
    conta = bh_svc.create_conta({
        "nome": "João da Silva",
        "cpf": "964.191.138-49",
        "cargo_funcao": "PEB-I",
        "saldo_inicial": "42h30",
        "data_referencia": "2026-07-01",
        "observacoes": "Implantação",
    }, usuario="admin")
    assert conta["saldo_atual"] == "42h30min"

    bh_svc.criar_movimento({
        "cpf": "964.191.138-49",
        "tipo": "Crédito",
        "data": "2026-03-05",
        "quantidade": "8h",
        "motivo": "Reunião extraordinária",
        "observacao": "",
    }, usuario="admin")
    assert bh_svc.saldo_minutos("964.191.138-49") == 42 * 60 + 30 + 480

    bh_svc.criar_movimento({
        "cpf": "964.191.138-49",
        "tipo": "Débito",
        "data": "2026-03-20",
        "quantidade": "4h",
        "motivo": "Compensação",
        "observacao": "",
    }, usuario="admin")
    assert bh_svc.saldo_minutos("964.191.138-49") == 42 * 60 + 30 + 480 - 240
    assert bh_svc.get_conta_por_cpf("96419113849")["saldo_atual"] == "46h30min"

    with pytest.raises(ValueError, match="maior que o saldo"):
        bh_svc.criar_movimento({
            "cpf": "964.191.138-49",
            "tipo": "Débito",
            "data": "2026-03-21",
            "quantidade": "100h",
            "motivo": "Excesso",
            "observacao": "",
        }, usuario="admin")


def test_http_banco_horas(bh_svc, monkeypatch):
    monkeypatch.setattr("app.routers.banco_horas.bh", bh_svc)
    client = TestClient(app)
    token = create_session_token({
        "username": "bh_admin",
        "nome": "Admin",
        "perfil": PerfilUsuario.ADMINISTRADOR.value,
    })
    client.cookies.set("session_token", token)
    r = client.get("/banco-de-horas/")
    assert r.status_code == 200
    assert "Banco de Horas" in r.text
    from app.tests.conftest import with_csrf

    r2 = client.post(
        "/banco-de-horas/incluir-conta",
        data=with_csrf(client, {
            "nome": "Servidor BH",
            "cpf": "053.537.728-22",
            "cargo_funcao": "PEB-II",
            "saldo_inicial": "10h",
            "data_referencia": "2026-07-01",
            "observacoes": "",
        }),
        follow_redirects=False,
    )
    assert r2.status_code == 303
    assert len(bh_svc.listar_contas()) == 1
