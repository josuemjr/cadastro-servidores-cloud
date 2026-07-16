"""Testes — regras versionadas da Contagem de Tempo (v2)."""

from __future__ import annotations

from copy import deepcopy
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.core.constants import PerfilUsuario
from app.core.security import create_session_token
from app.main import app
from app.schemas.contagem_regras import ConfiguracaoRegra, config_clone_v1_planilha
from app.services.contagem_regras_service import (
    VERSAO_RASCUNHO_SEED,
    ContagemRegrasService,
    get_contagem_regras_service,
)
from app.services.contagem_tempo_calculo import VERSAO_REGRA, calcular_contagem
from app.services.contagem_tempo_service import ContagemTempoService


@pytest.fixture
def regras_svc(clean_db, tmp_dirs):
    return ContagemRegrasService(tmp_dirs)


def test_seed_rascunho_nao_ativo(regras_svc):
    regras_svc.ensure_seed()
    lista = regras_svc.listar()
    assert any(r["versao"] == VERSAO_RASCUNHO_SEED for r in lista)
    assert regras_svc.get_ativa() is None
    snap = regras_svc.snapshot_ativa_ou_v1()
    assert snap["motor"] == "v1"
    assert snap["versao_regra"] == "v1_excel_2024"


def test_config_clone_v1_valida():
    cfg = config_clone_v1_planilha()
    assert cfg.motor == "v2"
    fm = cfg.efeito_por_codigo("FM")
    assert fm.desconta_liquido is True
    assert fm.conta_aposentadoria is True
    assert fm.conta_ats is False
    j = cfg.efeito_por_codigo("J")
    assert j.conta_aposentadoria is False
    ConfiguracaoRegra.model_validate(cfg.as_dict())


def test_ciclo_vida_unica_ativa(regras_svc):
    seed = regras_svc.get_por_versao(VERSAO_RASCUNHO_SEED)
    assert seed and seed["status"] == "rascunho"

    a = regras_svc.ativar(seed["id"], usuario="admin")
    assert a["status"] == "ativa"
    assert regras_svc.get_ativa()["id"] == seed["id"]

    b = regras_svc.criar_rascunho(
        versao="v2_teste_b",
        base_id=seed["id"],
        usuario="admin",
    )
    assert b["status"] == "rascunho"
    ativada = regras_svc.ativar(b["id"], usuario="admin")
    assert ativada["status"] == "ativa"
    antiga = regras_svc.get(seed["id"])
    assert antiga["status"] == "arquivada"
    ativas = [r for r in regras_svc.listar() if r["status"] == "ativa"]
    assert len(ativas) == 1


def test_rascunho_editavel_ativa_imutavel(regras_svc):
    seed = regras_svc.get_por_versao(VERSAO_RASCUNHO_SEED)
    cfg = deepcopy(seed["configuracao"])
    for s in cfg["situacoes"]:
        if s["codigo"] == "J":
            s["efeitos"]["conta_ats"] = True
    regras_svc.salvar_rascunho(
        seed["id"],
        {"versao": seed["versao"], "observacoes": "ok", "configuracao": cfg},
        usuario="admin",
    )
    regras_svc.ativar(seed["id"], usuario="admin")
    with pytest.raises(ValueError, match="rascunhos"):
        regras_svc.salvar_rascunho(
            seed["id"],
            {"versao": seed["versao"], "observacoes": "x", "configuracao": cfg},
            usuario="admin",
        )


def test_calculo_v2_efeitos_e_memoria(regras_svc):
    seed = regras_svc.get_por_versao(VERSAO_RASCUNHO_SEED)
    regras_svc.ativar(seed["id"], usuario="admin")
    snap = regras_svc.snapshot_ativa_ou_v1()
    assert snap["motor"] == "v2"

    ficha = {
        "nome": "V2",
        "cpf": "96419113849",
        "cargo_funcao": "PEB-I / PROF I",
        "cat": "A",
        "periodos": [
            {
                "origem": "comum",
                "cargo_funcao": "PEB-I / PROF I",
                "cat": "A",
                "quadro": "QM",
                "inicio": "2010-01-01",
                "fim": "2010-12-31",
                "deducoes": {"FM": 2, "LS": 3, "J": 1},
            }
        ],
    }
    r1 = calcular_contagem(ficha, hoje=date(2026, 7, 16))  # legado v1
    r2 = calcular_contagem(ficha, hoje=date(2026, 7, 16), regra_snapshot=snap)
    assert r2["motor"] == "v2"
    assert r2["totais"]["adicional_ats"] == r1["totais"]["adicional_ats"]
    assert r2["totais"]["aposentadoria"] == r1["totais"]["aposentadoria"]
    assert r2["memoria"]["situacoes"]
    assert any(s["codigo"] == "FM" and s["dias"] == 2 for s in r2["memoria"]["situacoes"])

    # Altera efeito: J reinclui em ATS
    cfg = deepcopy(snap["configuracao"])
    for s in cfg["situacoes"]:
        if s["codigo"] == "J":
            s["efeitos"]["conta_ats"] = True
    draft = regras_svc.criar_rascunho(versao="v2_j_ats", base_id=seed["id"], usuario="admin")
    regras_svc.salvar_rascunho(
        draft["id"],
        {"versao": "v2_j_ats", "observacoes": "", "configuracao": cfg},
        usuario="admin",
    )
    regras_svc.ativar(draft["id"], usuario="admin")
    snap2 = regras_svc.snapshot_ativa_ou_v1()
    r3 = calcular_contagem(ficha, hoje=date(2026, 7, 16), regra_snapshot=snap2)
    assert r3["totais"]["adicional_ats"] == r2["totais"]["adicional_ats"] + 1


def test_ficha_legada_sem_snapshot_usa_v1():
    ficha = {
        "cat": "A",
        "cargo_funcao": "PEB-I / PROF I",
        "periodos": [
            {
                "origem": "comum",
                "cargo_funcao": "PEB-I / PROF I",
                "cat": "A",
                "inicio": "2020-01-01",
                "fim": "2020-01-10",
                "deducoes": {"FM": 1},
            }
        ],
    }
    r = calcular_contagem(ficha, hoje=date(2026, 1, 1))
    assert r["versao_regra"] == VERSAO_REGRA
    assert r["motor"] == "v1"


def test_service_nao_recalcula_ao_ativar(regras_svc, clean_db, tmp_dirs):
    ct = ContagemTempoService(tmp_dirs)
    reg = ct.create(
        {
            "nome": "Legado",
            "cpf": "964.191.138-49",
            "cargo_funcao": "PEB-I / PROF I",
            "cat": "A",
            "periodos": [
                {
                    "origem": "comum",
                    "cargo_funcao": "PEB-I / PROF I",
                    "cat": "A",
                    "inicio": "2015-01-01",
                    "fim": "2015-01-31",
                    "deducoes": {"FM": 1},
                }
            ],
        },
        usuario="admin",
    )
    assert reg["resultado"]["versao_regra"] == VERSAO_REGRA
    seed = regras_svc.get_por_versao(VERSAO_RASCUNHO_SEED)
    regras_svc.ativar(seed["id"], usuario="admin")
    mesma = ct.get(reg["id"])
    assert mesma["resultado"]["versao_regra"] == VERSAO_REGRA
    nova = ct.recalcular(reg["id"], usuario="admin")
    assert nova["resultado"]["motor"] == "v2"
    assert nova["regra_id"] == seed["id"]
    assert nova["resultado"]["memoria"]["situacoes"]


def test_http_regras_requer_configuracoes(regras_svc, monkeypatch):
    monkeypatch.setattr("app.routers.contagem_tempo.regras", regras_svc)
    client = TestClient(app)
    from app.tests.conftest import with_csrf

    # Consulta sem configuracoes → bloqueado
    token_user = create_session_token(
        {
            "username": "ct_user",
            "nome": "User",
            "perfil": PerfilUsuario.CONSULTA.value,
        }
    )
    client.cookies.set("session_token", token_user)
    r = client.get("/contagem-tempo/regras", follow_redirects=False)
    assert r.status_code in (303, 403, 302)

    token_admin = create_session_token(
        {
            "username": "ct_admin",
            "nome": "Admin",
            "perfil": PerfilUsuario.ADMINISTRADOR.value,
        }
    )
    client.cookies.set("session_token", token_admin)
    r2 = client.get("/contagem-tempo/regras")
    assert r2.status_code == 200
    assert "Regras da Contagem" in r2.text
    assert VERSAO_RASCUNHO_SEED in r2.text

    seed = regras_svc.get_por_versao(VERSAO_RASCUNHO_SEED)
    r3 = client.post(
        f"/contagem-tempo/regras/ativar/{seed['id']}",
        data=with_csrf(client, {}),
        follow_redirects=False,
    )
    assert r3.status_code == 303
    assert regras_svc.get_ativa()["id"] == seed["id"]


def test_singleton_helper(clean_db):
    a = get_contagem_regras_service()
    b = get_contagem_regras_service()
    assert a is b
