"""Testes do relatório gerencial."""

from app.services.pdf_service import PDFService
from app.services.relatorio_service import RelatorioService


def test_gerencial_contato_geral_sem_cpf_com_emergencia():
    cfg = RelatorioService().gerencial()
    campos = [c[0] for c in cfg.colunas]
    assert "cpf" not in campos
    for campo in ("contato", "parentesco", "telefone", "contato2", "parentesco2", "telefone2"):
        assert campo in campos


def test_gerencial_por_servidor_funcionarios():
    svc = RelatorioService()
    cfg = svc.gerencial_por_servidor()
    campos = [c[0] for c in cfg.colunas]
    assert campos == [
        "nome", "cargo_funcao", "celular", "email_pessoal", "email_microsoft",
        "contato", "parentesco", "telefone", "contato2", "parentesco2", "telefone2",
    ]
    funcionarios = [s for s in svc.servidores.get_all() if s.is_funcionario]
    assert len(cfg.dados) == len(funcionarios)
    assert "contatos_emergencia" not in campos
    assert "cpf" not in campos


def test_gerencial_por_turma_professor_agrupa():
    svc = RelatorioService()
    grupos = svc.gerencial_por_turma_professor()
    assert len(grupos) > 0
    grupo_1b = next((g for g in grupos if g["turma"] == "1ºB"), None)
    assert grupo_1b is not None
    assert len(grupo_1b["professores"]) >= 2
    nomes = [p["nome"] for p in grupo_1b["professores"]]
    assert len(nomes) == len(set(n.upper() for n in nomes))
    for p in grupo_1b["professores"]:
        assert "disciplinas_texto" in p


def test_pdf_gerencial_por_turma_professor():
    grupos = RelatorioService().gerencial_por_turma_professor()[:3]
    pdf = PDFService().gerar_gerencial_por_turma_professor(grupos)
    assert pdf[:4] == b"%PDF"
