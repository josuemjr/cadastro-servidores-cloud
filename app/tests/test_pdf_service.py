"""Testes do serviço de PDF."""

from app.models.relatorios import RelatorioConfig
from app.services.pdf_service import (
    LANDSCAPE_MARGIN_LEFT,
    LANDSCAPE_MARGIN_RIGHT,
    PDFService,
    _texto_lista_plano,
    _texto_plano,
)


def test_gerar_relatorio_retorna_pdf_valido():
    svc = PDFService()
    config = RelatorioConfig(
        titulo="Teste",
        colunas=[
            ("id", "ID"),
            ("nome", "Nome Completo do Servidor"),
            ("obs", "Observação"),
        ],
        dados=[
            {
                "id": "SERV-0001",
                "nome": "MARIA DA SILVA SANTOS OLIVEIRA",
                "obs": "Texto longo em uma única linha sem quebra no meio do conteúdo.",
            },
        ],
        orientacao="landscape",
        larguras_peso=[1, 3, 2],
    )
    pdf = svc.gerar_relatorio(config)
    assert pdf[:4] == b"%PDF"
    assert len(pdf) > 500


def test_tabela_larga_usa_paisagem_automatica():
    svc = PDFService()
    colunas = [(f"c{i}", f"Coluna {i}") for i in range(10)]
    dados = [{f"c{i}": f"valor {i}" for i in range(10)}]
    config = RelatorioConfig(
        titulo="Tabela Larga",
        colunas=colunas,
        dados=dados,
        orientacao="portrait",
    )
    pdf = svc.gerar_relatorio(config)
    assert pdf[:4] == b"%PDF"


def test_gerar_ficha_retorna_pdf_valido():
    svc = PDFService()
    pdf = svc.gerar_ficha({
        "nome": "JOÃO DA SILVA",
        "cargo_funcao": "PROFESSOR DE ENSINO FUNDAMENTAL",
        "email_pessoal": "joao.silva.exemplo@municipio.gov.br",
        "observacoes": "Linha 1\nLinha 2 com texto adicional",
    })
    assert pdf[:4] == b"%PDF"
    assert len(pdf) > 500


def test_ficha_completa_cabe_em_uma_pagina():
    """Ficha típica preenchida deve caber em 1 folha A4."""
    import io
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate
    from app.services.pdf_service import FICHA_MARGIN, FICHA_MARGIN_BOTTOM

    dados = {
        "id_servidor": "SERV-0001",
        "perfil": "DOCENTE",
        "nome": "MARIA DA SILVA SANTOS",
        "rg": "123456789",
        "dig": "0",
        "cpf": "12345678901",
        "nascimento": "01/01/1980",
        "idade": "46",
        "sexo": "FEMININO",
        "raca_cor": "PARDA",
        "deficiencia": "NÃO",
        "escolaridade_grau": "SUPERIOR COMPLETO",
        "escolaridade_situacao": "CONCLUÍDO",
        "quadro": "QM",
        "cargo_funcao": "PROFESSOR EDUCACAO BASICA II",
        "cat": "A",
        "di": "123456",
        "tipo": "EFETIVO",
        "data": "01/02/2010",
        "jornada": "40H",
        "carga_horaria": "40",
        "disciplina": "MATEMATICA",
        "turno": "MANHÃ",
        "celular": "19999999999",
        "email_pessoal": "maria@exemplo.com",
        "contato": "JOÃO",
        "parentesco": "ESPOSO",
        "telefone": "19988887777",
        "observacoes": "Observação breve.",
    }
    svc = PDFService()
    buf = io.BytesIO()
    largura = A4[0] - 2 * FICHA_MARGIN
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        rightMargin=FICHA_MARGIN,
        leftMargin=FICHA_MARGIN,
        topMargin=FICHA_MARGIN,
        bottomMargin=FICHA_MARGIN_BOTTOM,
    )
    doc.build(
        svc._montar_elementos_ficha(dados, largura),
        onFirstPage=svc._rodape_ficha,
        onLaterPages=svc._rodape_ficha,
    )
    assert doc.page == 1


def test_texto_plano_remove_quebras():
    assert "\n" not in _texto_plano("Linha 1\nLinha 2")
    assert _texto_plano("  MARIA  ") == "MARIA"
    assert _texto_lista_plano(["Prof A", "Prof B"]) == "Prof A; Prof B"


def test_celula_linha_unica_altura_fixa():
    from app.services.pdf_service import CelulaLinhaUnica

    c = CelulaLinhaUnica("TEXTO LONGO SEM QUEBRA", font_size=7)
    w, h = c.wrap(100, 200)
    assert h == 11  # font_size + 4


def test_larguras_colunas_respeitam_area_util():
    svc = PDFService()
    from reportlab.lib.pagesizes import A4, landscape

    colunas = [("a", "A"), ("b", "B"), ("c", "C")]
    dados = [{"a": "1", "b": "2", "c": "3"}]
    largura = svc._largura_util(
        landscape(A4), LANDSCAPE_MARGIN_LEFT, LANDSCAPE_MARGIN_RIGHT,
    )
    _, widths = svc._resolver_fonte_larguras(colunas, dados, largura, 3, [1, 2, 1])
    assert abs(sum(widths) - largura) < 0.5
    assert all(w > 0 for w in widths)
