"""Testes do serviço de listas."""

import pytest

from app.core.constants import LISTAS_GERENCIADAS, LISTAS_MODULOS, modulo_da_lista
from app.services.servidor_service import get_servidor_service
from app.services.lista_service import ListaService, header_para_chave


@pytest.fixture
def excel_service():
    from app.services.excel_service import ExcelService
    return ExcelService()


@pytest.fixture
def servidor_service():
    return get_servidor_service()


@pytest.fixture
def lista_service(clean_db, tmp_dirs):
    svc = ListaService()
    svc.invalidar_cache()
    return svc


def test_header_para_chave_normaliza_acentos():
    assert header_para_chave("Tipo de Atribuição") == "tipo_atribuicao"
    assert header_para_chave("Cargo/Função") == "cargo"
    assert header_para_chave("Disciplina") is None


def test_listas_modulos_cobrem_todas_gerenciadas():
    chaves_modulos = []
    for mod in LISTAS_MODULOS:
        assert mod["id"]
        assert mod["rotulo"]
        assert isinstance(mod["listas"], dict)
        assert mod["listas"]
        chaves_modulos.extend(mod["listas"].keys())
    assert sorted(chaves_modulos) == sorted(LISTAS_GERENCIADAS.keys())
    assert len(chaves_modulos) == len(set(chaves_modulos))
    assert modulo_da_lista("perfil") == "pessoais"
    assert modulo_da_lista("jornada") == "jornada"
    assert modulo_da_lista("sim_nao") == "gerais"
    assert modulo_da_lista("inexistente") is None


def test_crud_lista(lista_service):
    lista_service.incluir("perfil", "Professor")
    lista_service.incluir("perfil", "Servidor")
    assert lista_service.get_lista("perfil") == ["Professor", "Servidor"]

    lista_service.alterar("perfil", "Professor", "Docente")
    assert "Docente" in lista_service.get_lista("perfil")

    lista_service.excluir("perfil", "Servidor")
    assert lista_service.get_lista("perfil") == ["Docente"]


def test_incluir_duplicado_rejeita(lista_service):
    lista_service.incluir("sexo", "Feminino")
    with pytest.raises(ValueError, match="já cadastrado"):
        lista_service.incluir("sexo", "feminino")


def test_importar_do_excel(lista_service, excel_service):
    from pathlib import Path

    caminho = Path(getattr(excel_service.settings, "excel_path", "") or "")
    if not caminho.exists():
        pytest.skip(f"Planilha Excel ausente no ambiente de teste: {caminho}")
    total = lista_service.importar_do_excel(excel_service)
    assert total > 0
    data = lista_service.get_all()
    assert "perfil" in data
    assert len(data["perfil"]) >= 1
    assert "tipo_atribuicao" in data
    for chave in LISTAS_GERENCIADAS:
        assert chave in data


def test_montar_listas_formulario_disciplina_do_pedagogico(lista_service, servidor_service):
    lista_service.incluir("perfil", "Professor")
    listas = lista_service.montar_listas_formulario(servidor_service=servidor_service)
    assert "disciplina" in listas
    assert "turma" in listas
    assert len(listas["disciplina"]) > 0
    assert listas.get("tipo_atribuicao") or listas.get("perfil")


def test_montar_listas_cargo_leve_e_cache(lista_service, servidor_service):
    lista_service.incluir("cargo", "PEB-I / PROF I")
    a = lista_service.montar_listas_cargo()
    b = lista_service.montar_listas_cargo()
    assert "cargo" in a
    assert "PEB-I / PROF I" in a["cargo"]
    assert a["cargo"] == b["cargo"]
    # Mutação do retorno não corrompe o cache
    a["cargo"].append("__MUT__")
    c = lista_service.montar_listas_cargo()
    assert "__MUT__" not in c["cargo"]

    full = lista_service.montar_listas_formulario(servidor_service=servidor_service)
    assert "disciplina" in full
    assert "cargo" in full
    lista_service.invalidar_cache_formulario()
    d = lista_service.montar_listas_cargo()
    assert "PEB-I / PROF I" in d["cargo"]
