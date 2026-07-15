"""Testes de escrita atômica JSON e auditoria PostgreSQL."""

import json

from app.core.constants import OperacaoAuditoria
from app.core.json_io import atomic_json_write
from app.services.auditoria_service import AuditoriaService


def test_atomic_json_write(tmp_path):
    path = tmp_path / "dados.json"
    atomic_json_write(path, {"a": 1}, trailing_newline=True)
    assert path.read_text(encoding="utf-8").endswith("\n")
    assert json.loads(path.read_text(encoding="utf-8")) == {"a": 1}
    atomic_json_write(path, {"a": 2})
    assert json.loads(path.read_text(encoding="utf-8")) == {"a": 2}


def test_auditoria_registrar_e_listar(clean_db, tmp_dirs):
    svc = AuditoriaService(tmp_dirs)
    svc.registrar("u1", "127.0.0.1", OperacaoAuditoria.LOGIN, detalhes="ok")
    svc.registrar("u1", "127.0.0.1", OperacaoAuditoria.INCLUSAO, registro="S001")
    lista = svc.listar()
    assert len(lista) >= 2
    assert lista[0]["operacao"] == OperacaoAuditoria.INCLUSAO.value
    assert lista[1]["operacao"] == OperacaoAuditoria.LOGIN.value


def test_auditoria_filtro_operacao(clean_db, tmp_dirs):
    svc = AuditoriaService(tmp_dirs)
    svc.registrar("a", "1", OperacaoAuditoria.LOGIN)
    svc.registrar("a", "1", OperacaoAuditoria.INCLUSAO, registro="X")
    login = svc.listar(operacao=OperacaoAuditoria.LOGIN.value)
    assert len(login) == 1
    assert login[0]["operacao"] == OperacaoAuditoria.LOGIN.value
