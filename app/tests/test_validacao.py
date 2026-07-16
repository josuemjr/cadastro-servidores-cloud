"""Testes de validação."""

from app.core.constants import (
    EDITABLE_FIELDS,
    FIELD_LABELS,
    PENDENCIAS_CAMPOS,
    PENDENCIAS_CAMPOS_AFASTAMENTO,
    PENDENCIAS_CAMPOS_DOCENTE,
)
from app.services.validacao_service import ValidacaoService


def test_pendencias_cobre_campos_essenciais_do_cadastro():
    excluidos = {
        "id_servidor", "idade", "dig", "nome", "observacoes", "afastamento",
        "carga_suplementar", "noturno",
        "email_microsoft", "email_google",
    }
    cobertos = set(PENDENCIAS_CAMPOS) | excluidos
    faltando = [c for c in EDITABLE_FIELDS if c not in cobertos]
    assert not faltando, f"Campos do cadastro fora das pendências: {faltando}"


def test_pendencias_labels_existem():
    for campo in PENDENCIAS_CAMPOS:
        assert campo in FIELD_LABELS


def test_pendencias():
    service = ValidacaoService()
    pends = service.verificar_pendencias()
    assert isinstance(pends, list)
    ids = [p["id_servidor"] for p in pends]
    assert len(ids) == len(set(ids)), "Cada servidor deve aparecer uma única vez"
    for p in pends:
        assert "pendencias" in p and isinstance(p["pendencias"], list)
        assert p["pendencia"] == "; ".join(p["pendencias"])
        assert p["total"] == len(p["pendencias"])
        assert p["total"] >= 1


def test_is_empty_trata_none_literal():
    assert ValidacaoService._is_empty(None)
    assert ValidacaoService._is_empty("")
    assert ValidacaoService._is_empty("None")
    assert ValidacaoService._is_empty("null")
    assert not ValidacaoService._is_empty("Parda")
    assert not ValidacaoService._is_empty(0)


def test_afastamento_nao_nao_exige_detalhes(clean_db, tmp_dirs):
    from app.services.servidor_service import ServidorService

    svc = ServidorService(tmp_dirs)
    svc.create({
        "nome": "SEM AFAST",
        "perfil": "Servidor",
        "afastamento": "Não",
        "deficiencia": "Não",
        "deficiencia_multipla": "Não",
        "raca_cor": "Branca",
        "escolaridade_grau": "Ensino Médio",
        "escolaridade_situacao": "Completa",
    })
    validacao = ValidacaoService(servidor_service=svc)
    pends = validacao.verificar_pendencias()
    item = next(p for p in pends if p["servidor"] == "SEM AFAST")
    for campo in PENDENCIAS_CAMPOS_AFASTAMENTO:
        assert f"{FIELD_LABELS[campo]} vazio" not in item["pendencias"]


def test_sem_atribuicao_nao_exige_turma(clean_db, tmp_dirs):
    from app.services.servidor_service import ServidorService

    svc = ServidorService(tmp_dirs)
    svc.create({
        "nome": "PROF SEM ATR",
        "perfil": "Professor",
        "tipo_atribuicao": "Sem atribuição",
        "deficiencia": "Não",
        "deficiencia_multipla": "Não",
    })
    validacao = ValidacaoService(servidor_service=svc)
    item = next(p for p in validacao.verificar_pendencias() if p["servidor"] == "PROF SEM ATR")
    assert "Turma vazio" not in item["pendencias"]
    assert "Disciplina vazio" not in item["pendencias"]
    assert "Turno vazio" not in item["pendencias"]


def test_pendencias_docente_inclui_atribuicao(clean_db, tmp_dirs):
    from app.services.servidor_service import ServidorService

    svc = ServidorService(tmp_dirs)
    svc.create({
        "nome": "PROF TESTE",
        "perfil": "Professor",
        "deficiencia": "Não",
        "deficiencia_multipla": "Não",
    })
    svc.create({
        "nome": "FUNC TESTE",
        "perfil": "Servidor",
        "deficiencia": "Não",
        "deficiencia_multipla": "Não",
    })
    validacao = ValidacaoService(servidor_service=svc)
    pends = {p["servidor"]: p for p in validacao.verificar_pendencias()}
    prof = pends["PROF TESTE"]["pendencias"]
    func = pends["FUNC TESTE"]["pendencias"]
    for campo in PENDENCIAS_CAMPOS_DOCENTE:
        label = f"{FIELD_LABELS[campo]} vazio"
        assert label in prof
        assert label not in func
    for campo in PENDENCIAS_CAMPOS_AFASTAMENTO:
        label = f"{FIELD_LABELS[campo]} vazio"
        assert label not in prof
        assert label not in func


def test_validar_servidor_sem_nome():
    service = ValidacaoService()
    erros = service.validar_servidor({})
    assert "Nome é obrigatório" in erros


def test_validar_servidor_apenas_nome_ok(clean_db, tmp_dirs):
    """Inclusão/alteração não exige todos os campos — só o nome."""
    from app.services.servidor_service import ServidorService

    svc = ServidorService(tmp_dirs)
    validacao = ValidacaoService(servidor_service=svc)
    erros = validacao.validar_servidor({"nome": "SERVIDOR PARCIAL"})
    assert erros == []
