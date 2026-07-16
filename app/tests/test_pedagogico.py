"""Testes do módulo pedagógico."""

import pytest

from app.services.pedagogico_service import DISCIPLINAS_PADRAO, PedagogicoService
from app.services.pdf_service import PDFService


@pytest.fixture
def service(clean_db, tmp_dirs):
    return PedagogicoService()


def test_disciplinas_padrao(service):
    disciplinas = service.get_disciplinas()
    for d in DISCIPLINAS_PADRAO:
        assert d in disciplinas
    regs = {r["nome"]: r for r in service.get_disciplinas_registros()}
    for d in DISCIPLINAS_PADRAO:
        assert regs[d]["padrao"] is True


def test_crud_disciplina(service):
    service.add_disciplina("Matemática")
    assert "Matemática" in service.get_disciplinas()
    assert service.is_disciplina_padrao("Matemática") is False
    service.atualizar_disciplina("Matemática", "Matemática Avançada")
    assert "Matemática Avançada" in service.get_disciplinas()
    service.remove_disciplina("Matemática Avançada")
    assert "Matemática Avançada" not in service.get_disciplinas()


def test_disciplina_marcar_padrao_incluir_e_alterar(service):
    service.add_disciplina("Filosofia", padrao=True)
    assert service.is_disciplina_padrao("Filosofia") is True
    service.atualizar_disciplina("Filosofia", "Filosofia", padrao=False)
    assert service.is_disciplina_padrao("Filosofia") is False
    service.atualizar_disciplina("Filosofia", "Filosofia Aplicada", padrao=True)
    assert "Filosofia Aplicada" in service.get_disciplinas()
    assert service.is_disciplina_padrao("Filosofia Aplicada") is True
    assert "Filosofia" not in service.get_disciplinas()


def test_alterar_excluir_disciplina_padrao(service):
    turma = service.add_turma("1ºA", "Manhã")
    service.criar_atribuicao(turma["id"], "Classe", "SERV-0001", "PROF TESTE")
    service.atualizar_disciplina("Classe", "Classe Especial", padrao=True)
    assert "Classe Especial" in service.get_disciplinas()
    assert service.is_disciplina_padrao("Classe Especial") is True
    atrib = service.get_atribuicoes()[0]
    assert atrib["disciplina"] == "Classe Especial"
    service.atualizar_disciplina("Classe Especial", "Classe", padrao=True)
    service.remove_disciplina("Arte")
    assert "Arte" not in service.get_disciplinas()


def test_crud_turma(service):
    reg = service.add_turma("1ºA", "Manhã")
    assert reg["nome"] == "1ºA"
    assert reg["turno"] == "Manhã"
    nomes = service.get_turmas_nomes()
    assert "1ºA" in nomes

    service.atualizar_turma(reg["id"], nome="1ºB", turno="Tarde")
    atualizado = service.get_turma(reg["id"])
    assert atualizado["nome"] == "1ºB"
    assert atualizado["turno"] == "Tarde"

    service.remove_turma(reg["id"])
    assert "1ºB" not in service.get_turmas_nomes()


def test_mesmo_nome_turnos_diferentes(service):
    manha = service.add_turma("Atendimento Domiciliar", "Manhã")
    tarde = service.add_turma("Atendimento Domiciliar", "Tarde")
    assert manha["id"] != tarde["id"]
    assert len(service.get_turmas_registros()) == 2


def test_mesmo_nome_mesmo_turno_rejeitado(service):
    service.add_turma("Atendimento Domiciliar", "Manhã")
    with pytest.raises(ValueError, match="já cadastrada"):
        service.add_turma("Atendimento Domiciliar", "Manhã")


def test_ordenacao_turmas(service):
    service.add_turma("SR-AEE/C - TEA", "Tarde")
    service.add_turma("1ºB", "Manhã")
    service.add_turma("1ºA", "Tarde")
    service.add_turma("SR-AEE/A - DI", "Manhã")
    service.add_turma("2ºA", "Manhã")
    service.add_turma("SR-AEE/B - TEA", "Tarde")
    nomes = [t["nome"] for t in service.get_turmas_registros()]
    assert nomes.index("1ºA") < nomes.index("1ºB")
    assert nomes.index("1ºB") < nomes.index("2ºA")
    assert nomes.index("2ºA") < nomes.index("SR-AEE/A - DI")
    assert nomes.index("SR-AEE/A - DI") < nomes.index("SR-AEE/B - TEA")
    assert nomes.index("SR-AEE/B - TEA") < nomes.index("SR-AEE/C - TEA")


def test_migracao_turma_string(service):
    service.file.write_text(
        '{"turmas": ["3ºC"], "disciplinas": [], "atribuicoes": []}',
        encoding="utf-8",
    )
    turmas = service.get_turmas_registros()
    assert len(turmas) == 1
    assert turmas[0]["nome"] == "3ºC"
    assert turmas[0]["turno"] == ""


def test_crud_atribuicao(service):
    turma = service.add_turma("2ºB", "Manhã")
    reg = service.criar_atribuicao(turma["id"], "Classe", "SERV-0001", "PROFESSOR TESTE")
    assert reg["id"].startswith("PED-")
    assert reg["professor"] == "PROFESSOR TESTE"
    assert reg["turno"] == "Manhã"
    assert reg["turma_id"] == turma["id"]

    matriz = service.montar_matriz()
    assert matriz["matriz"][turma["id"]]["Classe"] == ["PROFESSOR TESTE"]

    service.atualizar_atribuicao(reg["id"], id_servidor="SERV-0002", professor="OUTRO PROF")
    atualizado = service.get_atribuicao(reg["id"])
    assert atualizado["professor"] == "OUTRO PROF"

    service.excluir_atribuicao(reg["id"])
    assert service.get_atribuicao(reg["id"]) is None


def test_atribuicao_turmas_mesmo_nome(service):
    t_manha = service.add_turma("Atendimento Domiciliar", "Manhã")
    t_tarde = service.add_turma("Atendimento Domiciliar", "Tarde")
    a1 = service.criar_atribuicao(t_manha["id"], "Classe", "SERV-0001", "PROF MANHA")
    a2 = service.criar_atribuicao(t_tarde["id"], "Classe", "SERV-0002", "PROF TARDE")
    assert a1["turma_id"] != a2["turma_id"]
    assert a1["professor"] == "PROF MANHA"
    assert a2["professor"] == "PROF TARDE"


def test_professores_por_turma(service):
    turma = service.add_turma("3ºA", "Tarde")
    service.criar_atribuicao(turma["id"], "Arte", "SERV-0001", "PROF ARTE")
    service.criar_atribuicao(turma["id"], "Classe", "SERV-0002", "PROF CLASSE")
    grupos = service.professores_por_turma()
    turma3 = next(g for g in grupos if g["turma"] == "3ºA")
    assert turma3["total"] == 2
    assert turma3["turno"] == "Tarde"


def test_duplicata_rejeitada(service):
    turma = service.add_turma("1ºC")
    service.criar_atribuicao(turma["id"], "Classe", "SERV-0001", "PROF")
    with pytest.raises(ValueError):
        service.criar_atribuicao(turma["id"], "Classe", "SERV-0001", "PROF")


def test_relatorios_pdf(service):
    turma = service.add_turma("4ºA", "Manhã")
    service.criar_atribuicao(turma["id"], "Classe", "SERV-0001", "PROF TESTE")
    service.criar_atribuicao(turma["id"], "Arte", "SERV-0002", "PROF ARTE UM")
    service.criar_atribuicao(turma["id"], "Arte", "SERV-0003", "PROF ARTE DOIS")

    data = service.dados_matriz_pdf()
    pdf_matriz = PDFService().gerar_matriz_pedagogica(data)
    assert pdf_matriz[:4] == b"%PDF"
    assert len(data["matriz"][turma["id"]]["Arte"]) == 2

    grupos = service.professores_por_turma()
    pdf = PDFService().gerar_professores_por_turma(grupos)
    assert pdf[:4] == b"%PDF"
