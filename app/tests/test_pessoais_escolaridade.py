"""Testes dos novos campos pessoais e escolaridade."""

import pytest

from app.core.constants import CAMPOS_PESSOAIS_EXTRA, COL, EDITABLE_FIELDS
from app.services.servidor_service import ServidorService


@pytest.fixture
def servidor_service(clean_db, tmp_dirs):
    return ServidorService(tmp_dirs)


def test_novos_campos_em_col_e_editable():
    for campo in CAMPOS_PESSOAIS_EXTRA:
        assert campo in COL
        assert campo in EDITABLE_FIELDS


def test_criar_com_raca_deficiencia_escolaridade(servidor_service: ServidorService):
    srv = servidor_service.create({
        "nome": "TESTE RACA DEF",
        "perfil": "Servidor",
        "raca_cor": "Parda",
        "deficiencia": "Sim",
        "deficiencia_tipo": "Visual",
        "deficiencia_detalhe": "Baixa visão",
        "deficiencia_multipla": "Não",
        "escolaridade_grau": "Ensino Superior",
        "escolaridade_situacao": "Completa",
    })
    assert srv.raca_cor == "Parda"
    assert srv.deficiencia == "Sim"
    assert srv.deficiencia_tipo == "Visual"
    assert srv.deficiencia_detalhe == "Baixa visão"
    assert srv.escolaridade_grau == "Ensino Superior"
    assert srv.escolaridade_situacao == "Completa"


def test_limpa_detalhe_quando_deficiencia_nao(servidor_service: ServidorService):
    srv = servidor_service.create({
        "nome": "TESTE SEM DEF",
        "deficiencia": "Não",
        "deficiencia_tipo": "Auditiva",
        "deficiencia_detalhe": "Surdez leve ou moderada",
        "deficiencia_multipla": "Sim",
        "deficiencia_multipla_descricao": "Texto",
    })
    assert srv.deficiencia == "Não"
    assert srv.deficiencia_tipo is None
    assert srv.deficiencia_detalhe is None
    # Deficiência múltipla é independente
    assert srv.deficiencia_multipla == "Sim"
    assert srv.deficiencia_multipla_descricao == "Texto"


def test_limpa_descricao_quando_multipla_nao(servidor_service: ServidorService):
    srv = servidor_service.create({
        "nome": "TESTE MULTIPLA NAO",
        "deficiencia_multipla": "Não",
        "deficiencia_multipla_descricao": "Não deve persistir",
    })
    assert srv.deficiencia_multipla == "Não"
    assert srv.deficiencia_multipla_descricao is None
