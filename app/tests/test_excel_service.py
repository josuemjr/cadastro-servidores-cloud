"""Testes do serviço Excel."""

import pytest

from app.services.excel_service import ExcelService


@pytest.fixture
def excel_service():
    return ExcelService()


def test_get_all_servidores(excel_service):
    servidores = excel_service.get_all()
    assert len(servidores) > 0
    assert servidores[0].nome
    assert servidores[0].id_servidor
    assert servidores[0].id_servidor.startswith("SERV-")


def test_todos_servidores_tem_id(excel_service):
    for srv in excel_service.get_all(apenas_ativos=False):
        assert srv.id_servidor, f"Servidor sem ID: {srv.nome} (linha {srv.row_index})"


def test_get_by_id(excel_service):
    servidores = excel_service.get_all()
    if servidores[0].id_servidor:
        srv = excel_service.get_by_id(servidores[0].id_servidor)
        assert srv is not None
        assert srv.id_servidor == servidores[0].id_servidor


def test_search_by_nome(excel_service):
    servidores = excel_service.get_all()
    results = excel_service.search(termo=servidores[0].nome[:5])
    assert len(results) >= 1


def test_get_next_id(excel_service):
    next_id = excel_service.get_next_id()
    assert next_id.startswith("SERV-")
    import re
    assert re.match(r"SERV-\d{4,}$", next_id)


def test_get_listas(excel_service):
    listas = excel_service.get_listas()
    assert "perfil" in listas
    assert len(listas["perfil"]) >= 1
