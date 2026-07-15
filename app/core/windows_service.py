"""Serviço do Windows para o Cadastro de Servidores.

Uso (como Administrador, a partir da pasta cadastro-servidores):

  venv\\Scripts\\python.exe app\\core\\windows_service.py --startup auto install
  venv\\Scripts\\python.exe app\\core\\windows_service.py start
  venv\\Scripts\\python.exe app\\core\\windows_service.py stop
  venv\\Scripts\\python.exe app\\core\\windows_service.py remove

O uso diário via iniciar.bat NÃO é afetado — este módulo é opcional.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Raiz do projeto (cadastro-servidores/)
APP_ROOT = Path(__file__).resolve().parent.parent.parent
THIS_FILE = Path(__file__).resolve()

SERVICE_NAME = "CadastroServidores"
SERVICE_DISPLAY = "Cadastro de Servidores"
SERVICE_DESCRIPTION = (
    "Servidor web do sistema Cadastro de Servidores. "
    "Permite acesso pela rede local da escola (porta do .env, padrão 8001)."
)


def _ensure_runtime() -> None:
    os.chdir(APP_ROOT)
    if str(APP_ROOT) not in sys.path:
        sys.path.insert(0, str(APP_ROOT))
    os.environ.pop("AUTO_SHUTDOWN", None)
    os.environ["CADASTRO_SERVICE_MODE"] = "1"


def main() -> None:
    try:
        import servicemanager
        import win32event
        import win32service
        import win32serviceutil
    except ImportError as exc:
        print(
            "pywin32 nao instalado. Execute como Administrador:\n"
            "  venv\\Scripts\\pip.exe install pywin32\n"
            "  venv\\Scripts\\python.exe venv\\Scripts\\pywin32_postinstall.py -install"
        )
        raise SystemExit(1) from exc

    class CadastroServidoresService(win32serviceutil.ServiceFramework):
        _svc_name_ = SERVICE_NAME
        _svc_display_name_ = SERVICE_DISPLAY
        _svc_description_ = SERVICE_DESCRIPTION
        # Garante que o SCM invoque este arquivo com o Python do venv
        _exe_name_ = sys.executable
        _exe_args_ = f'"{THIS_FILE}"'

        def __init__(self, args):
            win32serviceutil.ServiceFramework.__init__(self, args)
            self._stop_event = win32event.CreateEvent(None, 0, 0, None)
            self._server = None

        def SvcStop(self):
            self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
            if self._server is not None:
                self._server.should_exit = True
            win32event.SetEvent(self._stop_event)

        def SvcDoRun(self):
            try:
                _ensure_runtime()
                servicemanager.LogMsg(
                    servicemanager.EVENTLOG_INFORMATION_TYPE,
                    servicemanager.PYS_SERVICE_STARTED,
                    (self._svc_name_, ""),
                )
                import uvicorn

                from app.core.config import get_settings

                settings = get_settings()
                config = uvicorn.Config(
                    "app.main:app",
                    host=settings.host,
                    port=settings.port,
                    reload=False,
                    log_config=None,
                )
                self._server = uvicorn.Server(config)
                self.ReportServiceStatus(win32service.SERVICE_RUNNING)
                self._server.run()
            except Exception as exc:  # noqa: BLE001
                servicemanager.LogErrorMsg(f"CadastroServidores falhou: {exc}")
                raise

    _ensure_runtime()

    if len(sys.argv) == 1:
        servicemanager.Initialize(SERVICE_NAME, None)
        servicemanager.PrepareToHostSingle(CadastroServidoresService)
        servicemanager.StartServiceCtrlDispatcher()
    else:
        win32serviceutil.HandleCommandLine(CadastroServidoresService)


if __name__ == "__main__":
    main()
