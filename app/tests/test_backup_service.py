"""Testes do serviço de backup."""

import pytest

from app.services.backup_service import BackupService


@pytest.fixture
def backup_svc(tmp_path, monkeypatch):
    backups_dir = tmp_path / "backups"
    data_dir = tmp_path / "data"
    backups_dir.mkdir()
    data_dir.mkdir()
    mock_settings = type("S", (), {
        "backups_dir": backups_dir,
        "data_dir": data_dir,
        "backup_retention_days": 90,
        "excel_path": tmp_path / "x.xlsx",
    })()
    monkeypatch.setattr("app.services.backup_service.get_settings", lambda: mock_settings)
    return BackupService(mock_settings)


def test_excluir_backup_arquivo(backup_svc):
    arquivo = backup_svc.settings.backups_dir / "cadastro_20260101_120000.xlsx"
    arquivo.write_bytes(b"x")
    backup_svc.excluir_backup(arquivo.name)
    assert not arquivo.exists()


def test_excluir_backup_pasta(backup_svc):
    pasta = backup_svc.settings.backups_dir / "dados_20260101_120000"
    pasta.mkdir()
    (pasta / "servidores.json").write_text("{}", encoding="utf-8")
    backup_svc.excluir_backup(pasta.name)
    assert not pasta.exists()


def test_excluir_backup_nome_invalido(backup_svc):
    with pytest.raises(ValueError, match="inválido"):
        backup_svc.excluir_backup("../etc/passwd")
    with pytest.raises(ValueError, match="não encontrado"):
        backup_svc.excluir_backup("outro_arquivo.txt")
