"""Testes de exportação Excel e backup com throttle."""

import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock

import openpyxl
import pytest

from app.core.constants import COL, DATA_START_ROW, SHEET_CADASTRO, SHEET_LISTA
from app.services.backup_service import BackupService
from app.services.excel_export_service import ExcelExportService
from app.services.servidor_service import ServidorService, get_servidor_service


def _settings(tmp_path, excel_exists: bool = False):
    data_dir = tmp_path / "data"
    backups_dir = tmp_path / "backups"
    data_dir.mkdir()
    backups_dir.mkdir()
    excel_path = tmp_path / "modelo.xlsx"
    if excel_exists:
        wb = openpyxl.Workbook()
        wb.active.title = SHEET_CADASTRO
        wb.create_sheet(SHEET_LISTA)
        wb.save(excel_path)
        wb.close()
    return type("S", (), {
        "data_dir": data_dir,
        "backups_dir": backups_dir,
        "backup_retention_days": 90,
        "excel_path": excel_path,
    })()


@pytest.fixture
def isolated_settings(tmp_path, monkeypatch):
    settings = _settings(tmp_path, excel_exists=False)
    (settings.data_dir / "servidores.json").write_text(
        '{"servidores": [{"id_servidor": "SERV-0001", "nome": "Teste Silva", "ativo": true}]}',
        encoding="utf-8",
    )
    (settings.data_dir / "listas.json").write_text("{}", encoding="utf-8")

    monkeypatch.setattr("app.services.excel_export_service.get_settings", lambda: settings)
    monkeypatch.setattr("app.services.backup_service.get_settings", lambda: settings)
    monkeypatch.setattr("app.services.servidor_service.get_settings", lambda: settings)
    monkeypatch.setattr("app.services.lista_service.get_settings", lambda: settings)

    # Isola get_servidor_service usado no export
    svc = ServidorService(settings)
    monkeypatch.setattr(
        "app.services.servidor_service.get_servidor_service",
        lambda: svc,
    )
    monkeypatch.setattr(
        "app.services.excel_export_service.get_lista_service",
        lambda: MagicMock(get_all=lambda: {"perfil": ["DOCENTE"]}),
    )
    monkeypatch.setattr(
        "app.services.excel_export_service.PedagogicoService",
        lambda: MagicMock(
            get_disciplinas=lambda: ["Matemática"],
            get_turmas_registros=lambda: [{"nome": "1A"}],
        ),
    )
    return settings, svc


def test_gerar_arquivo_sem_template(isolated_settings, tmp_path):
    settings, _svc = isolated_settings
    assert not settings.excel_path.exists()
    dest = tmp_path / "export_sem_modelo.xlsx"
    ExcelExportService(settings).gerar_arquivo(dest)
    assert dest.exists()

    wb = openpyxl.load_workbook(dest, data_only=True)
    assert SHEET_CADASTRO in wb.sheetnames
    assert SHEET_LISTA in wb.sheetnames
    ws = wb[SHEET_CADASTRO]
    assert ws.cell(DATA_START_ROW, COL["nome"]).value == "TESTE SILVA"
    assert ws.cell(DATA_START_ROW, COL["id_servidor"]).value == "SERV-0001"
    wb.close()

    with zipfile.ZipFile(dest) as zf:
        assert "xl/tables/table1.xml" not in zf.namelist()


def test_criar_backup_excel_sem_template(isolated_settings):
    settings, _svc = isolated_settings
    dest = BackupService(settings).criar_backup_excel_cadastro()
    assert dest.exists()
    assert dest.name.startswith("cadastro_")
    assert dest.suffix == ".xlsx"
    status = BackupService(settings).status_excel()
    assert status["pendente"] is False
    assert status["ultimo_em"]


def test_throttle_nao_gera_dois_excels(isolated_settings):
    settings, _svc = isolated_settings
    backup = BackupService(settings)
    backup.marcar_excel_pendente()
    primeiro = backup.criar_backup_excel_se_pendente(max_age_hours=1)
    assert primeiro is not None

    backup.marcar_excel_pendente()
    segundo = backup.criar_backup_excel_se_pendente(max_age_hours=1)
    assert segundo is None
    assert backup.excel_esta_pendente() is True

    # Força janela expirada
    meta = backup._load_meta()
    meta["ultimo_excel_em"] = (datetime.now() - timedelta(hours=2)).isoformat()
    backup._save_meta(meta)
    terceiro = backup.criar_backup_excel_se_pendente(max_age_hours=1)
    assert terceiro is not None
    assert backup.excel_esta_pendente() is False


def test_crud_segue_se_excel_falhar(isolated_settings, monkeypatch):
    settings, svc = isolated_settings

    def _falha(*_a, **_k):
        raise RuntimeError("export falhou propositalmente")

    monkeypatch.setattr(
        "app.services.excel_export_service.ExcelExportService.gerar_arquivo",
        _falha,
    )
    # Sem último Excel → tentativa automática falha, mas create deve concluir
    criado = svc.create({"nome": "Maria Failsafe", "perfil": "DOCENTE"})
    assert criado.id_servidor
    assert criado.nome == "MARIA FAILSAFE"
    assert svc.get_by_id(criado.id_servidor) is not None


def test_gerar_arquivo_com_template_se_existir(tmp_path, monkeypatch):
    """Com modelo presente, ainda gera arquivo válido (caminho legado)."""
    settings = _settings(tmp_path, excel_exists=True)
    # Preenche cabeçalhos mínimos no modelo
    wb = openpyxl.load_workbook(settings.excel_path)
    ws = wb[SHEET_CADASTRO]
    for field, col in COL.items():
        ws.cell(3, col).value = field.upper()
    wb.save(settings.excel_path)
    wb.close()

    (settings.data_dir / "servidores.json").write_text(
        '{"servidores": [{"id_servidor": "SERV-0002", "nome": "Com Modelo", "ativo": true}]}',
        encoding="utf-8",
    )
    monkeypatch.setattr("app.services.excel_export_service.get_settings", lambda: settings)
    monkeypatch.setattr("app.services.servidor_service.get_settings", lambda: settings)
    svc = ServidorService(settings)
    monkeypatch.setattr("app.services.servidor_service.get_servidor_service", lambda: svc)
    monkeypatch.setattr(
        "app.services.excel_export_service.get_lista_service",
        lambda: MagicMock(get_all=lambda: {}),
    )
    monkeypatch.setattr(
        "app.services.excel_export_service.PedagogicoService",
        lambda: MagicMock(get_disciplinas=lambda: [], get_turmas_registros=lambda: []),
    )

    dest = tmp_path / "com_modelo.xlsx"
    ExcelExportService(settings).gerar_arquivo(dest)
    assert dest.exists()
    wb2 = openpyxl.load_workbook(dest, data_only=True)
    assert wb2[SHEET_CADASTRO].cell(DATA_START_ROW, COL["nome"]).value == "COM MODELO"
    wb2.close()


@pytest.mark.skipif(
    not __import__("app.core.config", fromlist=["get_settings"]).get_settings().excel_path.exists(),
    reason="Modelo Excel não disponível no ambiente",
)
def test_gerar_arquivo_excel_ambiente_real():
    dest = Path("backups") / "_teste_export_temp.xlsx"
    try:
        ExcelExportService().gerar_arquivo(dest)
        assert dest.exists()
        servidores = get_servidor_service().get_all(apenas_ativos=False)
        if servidores:
            wb = openpyxl.load_workbook(dest, data_only=True)
            ws = wb[SHEET_CADASTRO]
            assert ws.cell(DATA_START_ROW, COL["id_servidor"]).value == servidores[0].id_servidor
            wb.close()
    finally:
        dest.unlink(missing_ok=True)
