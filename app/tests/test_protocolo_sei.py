"""Testes do módulo Protocolo SEI."""

from datetime import date
from pathlib import Path

import openpyxl
import pytest

from app.services.protocolo_sei_service import (
    SHEET_ENVIADOS,
    SHEET_RECEBIDOS,
    ProtocoloSeiService,
)


@pytest.fixture
def sei_service(clean_db, tmp_dirs):
    # excel inexistente → não importa seed; começa vazio
    svc = ProtocoloSeiService(tmp_dirs)
    svc._save({"enviados": [], "recebidos": []})
    svc.invalidar_cache()
    return svc


def test_crud_enviados(sei_service):
    reg = sei_service.create("enviados", {
        "n_registro_sei": "015.00000001/2026-01",
        "data": "2026-07-12",
        "assunto": "Teste envio",
        "interessado": "Escola",
        "destinatario": "SEDUC",
        "status": "Em andamento",
    })
    assert reg["id"].startswith("SEI-12072026-")
    assert sei_service.get_by_id("enviados", reg["id"])["assunto"] == "Teste envio"

    sei_service.update("enviados", reg["id"], {
        **reg,
        "status": "Concluído",
        "conclusao": "2026-07-13",
    })
    assert sei_service.get_by_id("enviados", reg["id"])["status"] == "Concluído"
    assert sei_service.delete("enviados", reg["id"]) is True
    assert sei_service.get_by_id("enviados", reg["id"]) is None


def test_crud_recebidos(sei_service):
    r1 = sei_service.create("recebidos", {
        "n_registro_sei": "015.00000002/2026-02",
        "data": date(2026, 7, 1),
        "assunto": "Recebido 1",
        "interessado": "Escola",
        "origem": "SEFISC",
        "status": "Pendente",
    })
    r2 = sei_service.create("recebidos", {
        "n_registro_sei": "015.00000003/2026-03",
        "data": "2026-07-02",
        "assunto": "Recebido 2",
        "interessado": "Maria",
        "origem": "SUM",
        "status": "Em andamento",
    })
    assert r1["id"] == "1"
    assert r2["id"] == "2"
    lista = sei_service.listar("recebidos", q="Recebido 2")
    assert len(lista) == 1
    assert lista[0]["id"] == "2"


def test_export_sem_template(sei_service, tmp_path):
    sei_service.create("enviados", {
        "n_registro_sei": "015.1/2026-00",
        "data": "2026-01-10",
        "assunto": "Export",
        "interessado": "Escola",
        "destinatario": "X",
        "status": "Concluído",
        "conclusao": "2026-01-11",
    })
    dest = tmp_path / "sei_export.xlsx"
    sei_service.exportar_excel(dest)
    assert dest.exists()
    wb = openpyxl.load_workbook(dest, data_only=True)
    assert SHEET_ENVIADOS in wb.sheetnames
    assert SHEET_RECEBIDOS in wb.sheetnames
    assert wb[SHEET_ENVIADOS].cell(2, 5).value == "Export"
    wb.close()


def test_import_excel_real(clean_db, tmp_dirs):
    from app.core.config import get_settings

    settings = get_settings()
    if not settings.protocolo_sei_excel_path.exists():
        pytest.skip("Protocolo SEI.xlsx não disponível")
    tmp_dirs.protocolo_sei_excel_path = settings.protocolo_sei_excel_path
    svc = ProtocoloSeiService(tmp_dirs)
    # _ensure_seed importa do Excel se a tabela estiver vazia
    enviados = svc.listar("enviados")
    recebidos = svc.listar("recebidos")
    assert len(enviados) >= 1
    assert enviados[0]["n_registro_sei"]
    assert len(recebidos) >= 1


def test_aba_concluidos_separa_protocolos(sei_service):
    aberto = sei_service.create("enviados", {
        "n_registro_sei": "015.00000020/2026-20",
        "data": "2026-07-01",
        "assunto": "Aberto",
        "interessado": "Escola",
        "status": "Em andamento",
    })
    feito = sei_service.create("recebidos", {
        "n_registro_sei": "015.00000021/2026-21",
        "data": "2026-07-02",
        "assunto": "Feito",
        "interessado": "Escola",
        "origem": "SUM",
        "status": "Em andamento",
        "conclusao": "2026-07-03",
    })
    assert feito["status"] == "Concluído"
    enviados = sei_service.listar("enviados")
    recebidos = sei_service.listar("recebidos")
    concluidos = sei_service.listar("concluidos")
    assert any(x["id"] == aberto["id"] for x in enviados)
    assert not any(x["id"] == feito["id"] for x in recebidos)
    assert any(x["id"] == feito["id"] and x["tipo"] == "recebidos" for x in concluidos)
    cont = sei_service.contar_abas()
    assert cont["concluidos"] >= 1
    reg = sei_service.create("enviados", {
        "n_registro_sei": "015.00000010/2026-10",
        "data": "2026-07-01",
        "assunto": "Com conclusão",
        "interessado": "Escola",
        "status": "Em andamento",
        "conclusao": "2026-07-12",
    })
    assert reg["status"] == "Concluído"
    atualizado = sei_service.update("enviados", reg["id"], {
        **reg,
        "status": "Pendente",
        "conclusao": "2026-07-15",
    })
    assert atualizado["status"] == "Concluído"
    assert atualizado["conclusao"] == "2026-07-15"


def test_crud_segue_se_backup_excel_falhar(sei_service, monkeypatch):
    def _falha(*_a, **_k):
        raise RuntimeError("falha export")

    monkeypatch.setattr(
        "app.services.protocolo_sei_service.ProtocoloSeiService.exportar_excel",
        _falha,
    )
    reg = sei_service.create("enviados", {
        "n_registro_sei": "015.9/2026-99",
        "data": "2026-07-12",
        "assunto": "Resiliente",
        "interessado": "Escola",
        "status": "Pendente",
    })
    assert reg["id"]
    assert sei_service.get_by_id("enviados", reg["id"]) is not None


def test_limpar_tudo(sei_service):
    sei_service.create("enviados", {
        "n_registro_sei": "015.A/2026-01",
        "data": "2026-07-12",
        "assunto": "A limpar",
        "interessado": "Escola",
        "status": "Pendente",
    })
    sei_service.create("recebidos", {
        "n_registro_sei": "015.B/2026-02",
        "data": "2026-07-12",
        "assunto": "B limpar",
        "interessado": "Escola",
        "origem": "SUM",
        "status": "Em andamento",
    })
    totais = sei_service.limpar_tudo()
    assert totais["enviados"] >= 1
    assert totais["recebidos"] >= 1
    assert sei_service.listar("enviados") == []
    assert sei_service.listar("recebidos") == []
    assert sei_service.contar_abas()["concluidos"] == 0
