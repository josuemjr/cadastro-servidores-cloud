"""Testes do 2º contato de emergência no formulário de cadastro."""

from starlette.datastructures import FormData

from app.core.constants import CAMPOS_EMERGENCIA, EDITABLE_FIELDS
from app.routers.cadastro import _form_to_dict


def test_campos_emergencia_em_editable_fields():
    for campo in CAMPOS_EMERGENCIA:
        assert campo in EDITABLE_FIELDS, f"{campo} deveria estar em EDITABLE_FIELDS"


def test_form_to_dict_captura_contato2():
    form = FormData([
        ("nome", "TESTE"),
        ("contato", "Primeiro"),
        ("parentesco", "Pai"),
        ("telefone", "19911111111"),
        ("contato2", "Segundo Contato"),
        ("parentesco2", "Mãe"),
        ("telefone2", "19922222222"),
    ])
    data = _form_to_dict(form)
    assert data["contato"] == "Primeiro"
    assert data["contato2"] == "Segundo Contato"
    assert data["parentesco2"] == "Mãe"
    assert data["telefone2"] is not None
    assert "19922222222" in data["telefone2"].replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
