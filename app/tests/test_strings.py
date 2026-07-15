"""Testes de normalização de texto."""

from app.core.strings import normalizar_texto, texto_exibicao, valor_formulario


def test_normalizar_texto_none_literal():
    assert normalizar_texto(None) is None
    assert normalizar_texto("") is None
    assert normalizar_texto("None") is None
    assert normalizar_texto("none") is None
    assert normalizar_texto("null") is None
    assert normalizar_texto("  Classe  ") == "Classe"


def test_valor_formulario_vazio():
    assert valor_formulario(None) == ""
    assert valor_formulario("None") == ""
    assert valor_formulario("null") == ""
    assert valor_formulario("  ") == ""
    assert valor_formulario("Professor") == "Professor"


def test_texto_exibicao():
    assert texto_exibicao(None) == "-"
    assert texto_exibicao("None") == "-"
    assert texto_exibicao("Classe") == "Classe"


def test_texto_exibicao():
    assert texto_exibicao(None) == "-"
    assert texto_exibicao("None") == "-"
    assert texto_exibicao("1ºA") == "1ºA"
