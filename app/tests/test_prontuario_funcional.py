"""Testes do módulo Prontuário Funcional."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.constants import PerfilUsuario
from app.core.security import create_session_token
from app.main import app
from app.schemas.prontuario_funcional import ProntuarioFuncionalForm
from app.services.prontuario_funcional_service import ProntuarioFuncionalService


@pytest.fixture
def pf_service(clean_db, tmp_dirs):
    return ProntuarioFuncionalService(tmp_dirs)


def test_crud_recebido(pf_service):
    reg = pf_service.create("recebidos", {
        "nome": "Maria Silva",
        "cpf": "964.191.138-49",
        "cargo_funcao": "PEB-I",
        "unidade_escolar": "EE Origem",
        "motivo": "Transferência de sede",
        "a_partir_de": "2026-07-01",
        "observacoes": "Recebido com pasta completa",
    }, usuario="admin")
    assert reg["id"].startswith("PF-RCV-")
    assert reg["nome"] == "MARIA SILVA"
    assert reg["usuario"] == "admin"
    assert reg["status"] == "registrado"
    assert pf_service.get_by_id("recebidos", reg["id"])["motivo"] == "Transferência de sede"

    atualizado = pf_service.update("recebidos", reg["id"], {
        **reg,
        "motivo": "Remoção",
        "observacoes": "Atualizado",
    }, usuario="admin")
    assert atualizado["motivo"] == "Remoção"
    assert atualizado["status"] == "registrado"

    conf = pf_service.confirmar("recebidos", reg["id"], usuario="admin")
    assert conf["status"] == "confirmado"
    assert conf["confirmado_por"] == "admin"
    assert conf["confirmado_em"]

    assert pf_service.delete("recebidos", reg["id"]) is True
    assert pf_service.get_by_id("recebidos", reg["id"]) is None


def test_incluir_somente_nome(pf_service):
    reg = pf_service.create("enviados", {"nome": "Apenas Nome"}, usuario="gestao")
    assert reg["nome"] == "APENAS NOME"
    assert reg["cpf"] == ""
    assert reg["motivo"] == ""
    assert reg["a_partir_de"] == ""
    assert reg["status"] == "registrado"


def test_legado_sem_status_vir_confirmado(pf_service):
    raw = pf_service._load(use_cache=False)
    raw["recebidos"].append({
        "id": "PF-RCV-OLD-0001",
        "nome": "LEGADO",
        "cpf": "",
        "cargo_funcao": "",
        "unidade_escolar": "",
        "motivo": "",
        "a_partir_de": "",
        "observacoes": "",
        "usuario": "admin",
        "criado_em": "01/01/2026 10:00:00",
        "atualizado_em": "01/01/2026 10:00:00",
    })
    pf_service._save(raw)
    pf_service.invalidar_cache()
    item = pf_service.get_by_id("recebidos", "PF-RCV-OLD-0001")
    assert item["status"] == "confirmado"


def test_crud_enviado_e_filtros(pf_service):
    pf_service.create("enviados", {
        "nome": "João Souza",
        "cpf": "05353772822",
        "cargo_funcao": "Diretor",
        "unidade_escolar": "EE Destino Alpha",
        "motivo": "Remoção",
        "a_partir_de": "2026-06-15",
        "observacoes": "Envio concluído",
    }, usuario="gestao")
    pf_service.create("recebidos", {
        "nome": "Ana Costa",
        "cpf": "000.319.073-00",
        "cargo_funcao": "PEB-II",
        "unidade_escolar": "EE Origem Beta",
        "motivo": "Transferência de sede",
        "a_partir_de": "2026-07-10",
        "observacoes": "Ok",
    }, usuario="gestao")

    assert len(pf_service.listar("enviados")) == 1
    assert len(pf_service.listar("historico")) == 2
    assert len(pf_service.listar("historico", q="JOÃO")) == 1
    assert len(pf_service.listar("historico", q="05353772822")) == 1
    assert len(pf_service.listar("historico", motivo="Remoção")) == 1
    assert len(pf_service.listar("historico", unidade="Destino")) == 1
    assert len(pf_service.listar("historico", data_ini="2026-07-01", data_fim="2026-07-31")) == 1
    # Novos registros começam como "registrado"
    assert len(pf_service.listar("historico", status="registrado")) == 2
    assert len(pf_service.listar("historico", status="confirmado")) == 0
    enviados = pf_service.listar("enviados")
    pf_service.confirmar("enviados", enviados[0]["id"], usuario="gestao")
    assert len(pf_service.listar("historico", status="confirmado")) == 1
    assert len(pf_service.listar("historico", status="registrado")) == 1
    assert len(pf_service.listar("historico", status="")) == 2


def test_schema_cpf_invalido():
    with pytest.raises(Exception):
        ProntuarioFuncionalForm(
            nome="X",
            cpf="123",
            cargo_funcao="Y",
            unidade_escolar="Z",
            motivo="Remoção",
            a_partir_de="2026-07-01",
            observacoes="obs",
        )


def test_schema_somente_nome():
    form = ProntuarioFuncionalForm(nome="Servidor Sem Dados")
    assert form.nome == "SERVIDOR SEM DADOS"
    assert form.cpf == ""
    assert form.motivo == ""


def test_exportar_excel(pf_service, tmp_path):
    pf_service.create("recebidos", {
        "nome": "Teste Excel",
        "cpf": "96419113849",
        "cargo_funcao": "PEB-I",
        "unidade_escolar": "EE Teste",
        "motivo": "Remoção",
        "a_partir_de": "2026-07-01",
        "observacoes": "Arquivo",
    }, usuario="admin")
    dest = tmp_path / "pf.xlsx"
    pf_service.exportar_excel(dest, "recebidos")
    assert dest.exists() and dest.stat().st_size > 0


def _login(client, perfil=PerfilUsuario.ADMINISTRADOR):
    token = create_session_token({
        "username": "pf_admin",
        "nome": "Admin PF",
        "perfil": perfil.value,
    })
    client.cookies.set("session_token", token)


def test_http_pagina_e_inclusao(clean_db, tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    backups_dir = tmp_path / "backups"
    data_dir.mkdir()
    backups_dir.mkdir()
    settings = type("S", (), {
        "data_dir": data_dir,
        "backups_dir": backups_dir,
        "backup_retention_days": 90,
        "excel_path": tmp_path / "x.xlsx",
        "app_name": "Cadastro",
        "school_name": "Escola",
        "school_city": "Campinas",
        "is_cloud_runtime": False,
        "database_url": None,
    })()

    from app.services import prontuario_funcional_service as mod
    monkeypatch.setattr(mod, "get_settings", lambda: settings)
    monkeypatch.setattr("app.services.backup_service.get_settings", lambda: settings)
    svc = ProntuarioFuncionalService(settings)
    svc._save({"recebidos": [], "enviados": []})
    monkeypatch.setattr("app.routers.prontuario_funcional.pf", svc)

    client = TestClient(app)
    _login(client)
    r = client.get("/prontuario-funcional/")
    assert r.status_code == 200
    assert "Receber prontuário" in r.text
    assert "Enviar prontuário" in r.text
    assert "Nome do Servidor *" in r.text
    assert "Data de entrada na escola" in r.text

    from app.tests.conftest import with_csrf

    r2 = client.post(
        "/prontuario-funcional/incluir/recebidos",
        data=with_csrf(client, {
            "nome": "Servidor Teste",
            "cpf": "",
            "cargo_funcao": "",
            "unidade_escolar": "",
            "motivo": "",
            "a_partir_de": "",
            "observacoes": "",
        }),
        follow_redirects=False,
    )
    assert r2.status_code == 303
    assert len(svc.listar("recebidos")) == 1
    assert svc.listar("recebidos")[0]["status"] == "registrado"

    id_reg = svc.listar("recebidos")[0]["id"]
    r3 = client.post(
        "/prontuario-funcional/confirmar/recebidos",
        data=with_csrf(client, {"id_reg": id_reg}),
        follow_redirects=False,
    )
    assert r3.status_code == 303
    assert svc.get_by_id("recebidos", id_reg)["status"] == "confirmado"
