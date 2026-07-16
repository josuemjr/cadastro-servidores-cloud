"""Testes do serviço de servidores (PostgreSQL)."""

from datetime import date

import pytest

from app.services.excel_service import ExcelService
from app.services.servidor_service import ServidorService, get_servidor_service


@pytest.fixture
def servidor_service(clean_db, tmp_dirs):
    return ServidorService(tmp_dirs)


def test_get_all_servidores():
    servidores = get_servidor_service().get_all()
    assert len(servidores) > 0
    assert servidores[0].nome
    assert servidores[0].id_servidor
    assert servidores[0].id_servidor.startswith("SERV-")


def test_todos_servidores_tem_id():
    for srv in get_servidor_service().get_all(apenas_ativos=False):
        assert srv.id_servidor, f"Servidor sem ID: {srv.nome}"


def test_get_by_id():
    svc = get_servidor_service()
    servidores = svc.get_all()
    if servidores[0].id_servidor:
        found = svc.get_by_id(servidores[0].id_servidor)
        assert found is not None
        assert found.id_servidor == servidores[0].id_servidor


def test_search_by_nome():
    svc = get_servidor_service()
    servidores = svc.get_all()
    results = svc.search(termo=servidores[0].nome[:5])
    assert len(results) >= 1


def test_busca_rapida_carrega_dados_da_contagem(servidor_service, monkeypatch):
    monkeypatch.setattr(servidor_service, "_backup_antes_escrita", lambda: None)
    servidor_service.create({
        "nome": "SERVIDORA PARA CONTAGEM",
        "perfil": "Servidor",
        "cpf": "16845476870",
        "cargo_funcao": "PEFM",
        "cat": "O",
        "quadro": "QM",
        "nascimento": "1985-06-12",
        "escola_sede": "EE TESTE",
    })

    encontrado = servidor_service.busca_rapida("SERVIDORA PARA CONTAGEM")[0]

    assert encontrado.quadro == "QM"
    assert encontrado.nascimento == date(1985, 6, 12)
    assert encontrado.escola_sede == "EE TESTE"


def test_get_next_id():
    next_id = get_servidor_service().get_next_id()
    assert next_id.startswith("SERV-")


def test_get_listas(clean_db):
    from app.services.lista_service import get_lista_service

    get_lista_service().incluir("perfil", "Servidor")
    listas = get_servidor_service().get_listas()
    assert "perfil" in listas
    assert len(listas["perfil"]) >= 1
    assert "disciplina" in listas
    assert len(listas["disciplina"]) >= 1
    assert "cargo" in listas


def test_crud_servidor(servidor_service):
    data = {
        "nome": "TESTE AUTOMATIZADO",
        "perfil": "Servidor",
        "sexo": "Masculino",
        "cargo_funcao": "AGENTE DE SERV. ESCOLARES",
    }
    srv = servidor_service.create(data)
    assert srv.id_servidor
    assert srv.nome == "TESTE AUTOMATIZADO"

    updated = servidor_service.update(srv.id_servidor, {"observacoes": "ok"})
    assert updated.observacoes == "ok"

    servidor_service.delete_logical(srv.id_servidor)
    inativo = servidor_service.get_by_id(srv.id_servidor)
    assert inativo is not None
    assert inativo.ativo is False


def test_salvar_segundo_contato_emergencia(servidor_service):
    srv = servidor_service.create({
        "nome": "TESTE CONTATO DOIS",
        "perfil": "Servidor",
        "contato": "PRIMEIRO",
        "parentesco": "Pai",
        "telefone": "19911111111",
        "contato2": "SEGUNDO CONTATO",
        "parentesco2": "Mãe",
        "telefone2": "19922222222",
    })
    assert srv.contato == "PRIMEIRO"
    assert srv.contato2 == "SEGUNDO CONTATO"
    assert srv.parentesco2 == "Mãe"
    assert srv.telefone2 is not None

    updated = servidor_service.update(srv.id_servidor, {
        "contato2": "SEGUNDO ATUALIZADO",
        "parentesco2": "Cônjuge",
        "telefone2": "(19) 98888-7777",
    })
    assert updated.contato2 == "SEGUNDO ATUALIZADO"
    assert updated.parentesco2 == "Cônjuge"
    assert updated.telefone2 == "(19) 98888-7777"
    assert updated.contato == "PRIMEIRO"

    reloaded = servidor_service.get_by_id(srv.id_servidor)
    assert reloaded is not None
    assert reloaded.contato2 == "SEGUNDO ATUALIZADO"
    assert reloaded.telefone2 == "(19) 98888-7777"


def test_importar_do_excel(clean_db):
    excel = ExcelService()
    total = ServidorService().importar_do_excel(excel, confirmar=True)
    assert total > 0
