"""Testes do módulo de serviço Windows (sem instalar o serviço)."""

from pathlib import Path


def test_windows_service_constants():
    from app.core import windows_service as ws

    assert ws.SERVICE_NAME == "CadastroServidores"
    assert "Cadastro" in ws.SERVICE_DISPLAY
    assert ws.APP_ROOT.name == "cadastro-servidores"
    assert (ws.APP_ROOT / "run_service.py").is_file()
    assert (ws.APP_ROOT / "servico" / "instalar_servico.bat").is_file()


def test_run_service_exists():
    root = Path(__file__).resolve().parents[2]
    assert (root / "run_service.py").is_file()
