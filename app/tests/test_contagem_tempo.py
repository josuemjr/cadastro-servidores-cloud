"""Testes — Contagem de Tempo (motor v1_excel_2024 + HTTP)."""

from __future__ import annotations

from datetime import date
from io import BytesIO

import openpyxl
import pytest
from fastapi.testclient import TestClient

from app.core.constants import PerfilUsuario
from app.core.security import create_session_token
from app.main import app
from app.services.contagem_tempo_calculo import (
    VERSAO_REGRA,
    calcular_contagem,
    dias_inclusivos,
    dias_para_anos_meses_dias,
    formatar_anos_meses_dias,
    saldo_periodo,
)
from app.services.contagem_tempo_import import importar_planilha_contagem
from app.services.contagem_tempo_service import ContagemTempoService


def test_dias_inclusivos_e_saldo():
    assert dias_inclusivos(date(2020, 1, 1), date(2020, 1, 1)) == 1
    assert dias_inclusivos(date(2020, 1, 1), date(2020, 1, 31)) == 31
    assert dias_inclusivos(date(2020, 1, 10), date(2020, 1, 9)) is None
    assert saldo_periodo(100, {"FM": 5, "LS": 10, "J": 0}) == 85
    assert saldo_periodo(None, {"FM": 1}) is None


def test_conversao_tempo_tabela_excel():
    assert dias_para_anos_meses_dias(1) == (0, 0, 1)
    assert dias_para_anos_meses_dias(30) == (0, 0, 30)
    assert dias_para_anos_meses_dias(31) == (0, 1, 0)
    assert dias_para_anos_meses_dias(59) == (0, 2, 0)
    assert dias_para_anos_meses_dias(90) == (0, 3, 0)
    assert dias_para_anos_meses_dias(365) == (1, 0, 0)
    assert dias_para_anos_meses_dias(396) == (1, 1, 0)
    assert "ANO(S)" in formatar_anos_meses_dias(396)


def test_calculo_consolidados_e_aposentadoria():
    ficha = {
        "nome": "Teste",
        "cpf": "96419113849",
        "cargo_funcao": "PEB-I / PROF I",
        "cat": "A",
        "quadro": "QM",
        "nascimento": "1980-05-10",
        "unidade_atual": "EE Teste",
        "periodos": [
            {
                "origem": "comum",
                "cargo_funcao": "PEB-I / PROF I",
                "unidade_escolar": "EE Teste",
                "cat": "A",
                "quadro": "QM",
                "campo": "CLASSE",
                "inicio": "2010-01-01",
                "fim": "2010-12-31",
                "deducoes": {"FM": 2, "LS": 3, "J": 1},
            },
            {
                "origem": "comum",
                "cargo_funcao": "PEB-I / PROF I",
                "unidade_escolar": "Outra",
                "cat": "O",
                "quadro": "QAE",
                "campo": "",
                "inicio": "2011-01-01",
                "fim": "2011-01-10",
                "deducoes": {},
            },
            {
                "origem": "eventual",
                "cargo_funcao": "PEB-I / PROF I",
                "unidade_escolar": "EE Teste",
                "cat": "V",
                "quadro": "QM",
                "campo": "CLASSE",
                "inicio": "2012-01-01",
                "fim": "2012-01-05",
                "dias_informados": 20,
                "deducoes": {},
            },
        ],
    }
    r = calcular_contagem(ficha, hoje=date(2026, 7, 16))
    assert r["versao_regra"] == VERSAO_REGRA
    # 2010: 365 dias (não bissexto) - 6 deduções = 359
    assert r["periodos"][0]["dias_brutos"] == 365
    assert r["periodos"][0]["saldo"] == 359
    assert r["periodos"][1]["saldo"] == 10
    assert r["totais"]["total_saldo_comum"] == 369
    assert r["totais"]["total_eventual"] == 20
    # Cargo: CAT A + mesmo cargo → 359
    assert r["totais"]["cargo"] == 359
    # Função: CAT ≠ A (10) + eventual CLASSE para PEB-I (20)
    assert r["totais"]["funcao"] == 30
    # Eventual V/S
    assert r["totais"]["prof_eventual"] == 20
    assert r["totais"]["cargo_funcao"] == 359 + 30 + 20
    assert r["totais"]["magisterio"] == 359 + 20
    assert r["totais"]["lc_1093"] == 10 + 20  # O comum + V eventual
    assert r["totais"]["ua_ue"] == 359 + 20
    # ATS = saldo comum + eventual
    assert r["totais"]["adicional_ats"] == 369 + 20
    # Aposentadoria reinclui FM+LS
    assert r["totais"]["aposentadoria"] == 369 + 20 + 2 + 3
    assert r["totais"]["aposentadoria_especial"] == r["totais"]["aposentadoria"]


def test_cat_fora_afp_zera_aposentadoria():
    ficha = {
        "cargo_funcao": "SEC DE ESCOLA",
        "cat": "L",
        "periodos": [
            {
                "origem": "comum",
                "cargo_funcao": "SEC DE ESCOLA",
                "cat": "L",
                "quadro": "QAE",
                "inicio": "2020-01-01",
                "fim": "2020-01-10",
                "deducoes": {"FM": 1},
            }
        ],
    }
    r = calcular_contagem(ficha, hoje=date(2026, 1, 1))
    assert r["totais"]["adicional_ats"] == 0
    assert r["totais"]["aposentadoria"] == 0


@pytest.fixture
def ct_svc(clean_db, tmp_dirs):
    return ContagemTempoService(tmp_dirs)


def test_service_create_update_recalcular(ct_svc):
    reg = ct_svc.create(
        {
            "nome": "Maria Silva",
            "cpf": "964.191.138-49",
            "cargo_funcao": "PEB-II / PROF II",
            "cat": "A",
            "quadro": "QM",
            "nascimento": "1990-01-15",
            "unidade_atual": "EE Centro",
            "periodos": [
                {
                    "origem": "comum",
                    "cargo_funcao": "PEB-II / PROF II",
                    "unidade_escolar": "EE Centro",
                    "cat": "A",
                    "quadro": "QM",
                    "inicio": "2015-03-01",
                    "fim": "2015-03-31",
                    "deducoes": {"J": 2},
                }
            ],
        },
        usuario="admin",
    )
    assert reg["id"].startswith("CT-")
    assert reg["resultado"]["totais"]["cargo"] == 29  # 31 - 2
    hist = ct_svc.listar_historico(reg["id"])
    assert len(hist) >= 1

    upd = ct_svc.update(
        reg["id"],
        {
            **reg,
            "periodos": [
                {
                    "origem": "comum",
                    "cargo_funcao": "PEB-II / PROF II",
                    "unidade_escolar": "EE Centro",
                    "cat": "A",
                    "quadro": "QM",
                    "inicio": "2015-03-01",
                    "fim": "2015-03-31",
                    "deducoes": {"J": 0},
                }
            ],
        },
        usuario="admin",
    )
    assert upd["resultado"]["totais"]["cargo"] == 31

    rec = ct_svc.recalcular(reg["id"], usuario="admin", hoje=date(2026, 7, 16))
    assert rec["resultado"]["versao_regra"] == VERSAO_REGRA


def _xlsx_minimo() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "CONTAGEM"
    ws["B3"] = "Servidor Importado"
    ws["D3"] = "053.537.728-22"
    ws["G3"] = "PEB-I / PROF I"
    ws["K3"] = "A"
    ws["M3"] = "QM"
    ws["O3"] = date(1985, 6, 1)
    ws["B7"] = "PEB-I / PROF I"
    ws["C7"] = "EE Alpha"
    ws["D7"] = "A"
    ws["E7"] = "QM"
    ws["F7"] = "CLASSE"
    ws["G7"] = date(2018, 1, 1)
    ws["H7"] = date(2018, 1, 10)
    ws["J7"] = 1  # FM
    ws["C83"] = "EE Alpha"
    bio = BytesIO()
    wb.save(bio)
    return bio.getvalue()


def test_importar_planilha_minima():
    dados = importar_planilha_contagem(_xlsx_minimo())
    assert dados["nome"] == "Servidor Importado"
    assert "05353772822" in (dados["cpf"] or "")
    assert len(dados["periodos"]) == 1
    assert dados["periodos"][0]["deducoes"]["FM"] == 1
    assert dados["unidade_atual"] == "EE Alpha"


def test_service_import_e_export(ct_svc, tmp_path):
    reg = ct_svc.importar_excel(_xlsx_minimo(), usuario="admin")
    assert reg["resultado"]["totais"]["total_saldo_comum"] == 9  # 10 - 1 FM
    path = tmp_path / "out.xlsx"
    ct_svc.exportar_excel(path, reg["id"])
    assert path.exists() and path.stat().st_size > 500
    pdf = ct_svc.exportar_pdf_bytes(reg["id"])
    assert pdf[:4] == b"%PDF"


def test_http_contagem_tempo(ct_svc, monkeypatch):
    monkeypatch.setattr("app.routers.contagem_tempo.ct", ct_svc)
    client = TestClient(app)
    token = create_session_token(
        {
            "username": "ct_admin",
            "nome": "Admin",
            "perfil": PerfilUsuario.ADMINISTRADOR.value,
        }
    )
    client.cookies.set("session_token", token)
    from app.tests.conftest import with_csrf

    r = client.get("/contagem-tempo/")
    assert r.status_code == 200
    assert "Contagem de Tempo" in r.text
    assert "Importar planilha" in r.text
    assert "ct-indicadores" in r.text or "fichas" in r.text.lower()

    r2 = client.post(
        "/contagem-tempo/incluir",
        data=with_csrf(
            client,
            {
                "nome": "HTTP Servidor",
                "cpf": "964.191.138-49",
                "cargo_funcao": "PEB-I / PROF I",
                "cat": "A",
                "quadro": "QM",
                "nascimento": "1990-01-01",
                "unidade_atual": "EE X",
                "id_servidor": "",
                "observacoes": "",
                "periodos_json": (
                    '[{"origem":"comum","cargo_funcao":"PEB-I / PROF I",'
                    '"unidade_escolar":"EE X","cat":"A","quadro":"QM","campo":"CLASSE",'
                    '"inicio":"2019-01-01","fim":"2019-01-05",'
                    '"deducoes":{"FM":0,"J":0,"LF":0,"LS":0,"I":0,"LSV":0,"IE":0,'
                    '"OUTROS_1":0,"OUTROS_2":0,"CONC":0}}]'
                ),
            },
        ),
        follow_redirects=False,
    )
    assert r2.status_code == 303
    assert len(ct_svc.listar()) == 1
    ficha_id = ct_svc.listar()[0]["id"]

    r3 = client.get(f"/contagem-tempo/ficha/{ficha_id}")
    assert r3.status_code == 200
    assert "HTTP Servidor" in r3.text
    assert "ctPeriodoModal" in r3.text
    assert "periodos-body" in r3.text
    assert "contagem_tempo.js" in r3.text
    assert "Ver memória de cálculo" in r3.text

    r4 = client.get(f"/contagem-tempo/pdf/{ficha_id}")
    assert r4.status_code == 200
    assert r4.content[:4] == b"%PDF"
