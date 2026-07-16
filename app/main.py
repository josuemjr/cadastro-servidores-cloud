"""Aplicação FastAPI principal."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from app.core.jinja_env import get_templates
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.auto_shutdown import is_enabled, record_heartbeat
from app.core.config import get_settings
from app.core.constants import PERFIL_LABELS, PERMISSOES, PerfilUsuario
from app.core.logger import setup_logger
from app.core.security import decode_session_token
from app.core.templates_helper import render
from app.schemas.usuario import UsuarioSessao
from app.routers import (
    aniversariantes,
    auditoria,
    auth,
    backup,
    banco_horas,
    cadastro,
    configuracoes,
    contagem_tempo,
    dashboard,
    estoque,
    gerencial,
    livro_ponto,
    pedagogico,
    pendencias,
    prontuario_funcional,
    protocolo_sei,
    vantagens_funcionais,
)
from app.routers.configuracoes import router_users
from app.services.excel_service import ExcelLockedError

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logger()
    get_templates.cache_clear()
    settings.backups_dir.mkdir(parents=True, exist_ok=True)
    settings.logs_dir.mkdir(parents=True, exist_ok=True)
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    from loguru import logger
    import threading

    from app.core.network_discovery import start_discovery_responder, stop_discovery_responder
    from app.db.bootstrap import bootstrap_database
    from app.services.backup_service import BackupService

    # Na nuvem: bootstrap completo em background para o processo aceitar /health
    # em <5s (limite do Render Free). Sem isso o cold start vira 502 Bad Gateway.
    try:
        if settings.is_cloud_runtime:

            def _boot_bg() -> None:
                try:
                    bootstrap_database()
                    logger.info("Bootstrap PostgreSQL (nuvem) concluído em background")
                except Exception as exc:
                    logger.error(f"Bootstrap em background falhou: {exc}")

            threading.Thread(target=_boot_bg, daemon=True, name="db-boot").start()
            logger.info("Bootstrap PostgreSQL iniciado em background (cold start rápido)")
        else:
            bootstrap_database()
            try:
                BackupService(settings).criar_backup_excel_se_pendente(forcar_diario=True)
                BackupService(settings).criar_backup_sei_se_pendente(forcar_diario=True)
            except Exception as exc:
                logger.warning(f"Backup na inicialização ignorado: {exc}")
    except RuntimeError as exc:
        logger.error(str(exc))
        raise

    if settings.enable_network_discovery:
        start_discovery_responder(settings.port)
    else:
        logger.info("Descoberta de rede desligada (ENABLE_NETWORK_DISCOVERY=false)")
    try:
        yield
    finally:
        if settings.enable_network_discovery:
            stop_discovery_responder()

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
)

from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request as StarletteRequest
from starlette.responses import Response as StarletteResponse

from app.core.csrf_middleware import CsrfMiddleware

# CSRF antes do GZip para validar o body já parseável
app.add_middleware(CsrfMiddleware)
app.add_middleware(GZipMiddleware, minimum_size=500)


class StaticCacheMiddleware(BaseHTTPMiddleware):
    """Cache longo para /static na nuvem — reduz latência Oregon↔Brasil."""

    async def dispatch(self, request: StarletteRequest, call_next):
        response: StarletteResponse = await call_next(request)
        path = request.url.path
        if path.startswith("/static/") and response.status_code == 200:
            response.headers.setdefault(
                "Cache-Control", "public, max-age=86400, stale-while-revalidate=604800"
            )
        return response


app.add_middleware(StaticCacheMiddleware)

app.mount("/static", StaticFiles(directory=str(settings.static_dir)), name="static")
templates = get_templates()

# Routers
app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(cadastro.router)
app.include_router(aniversariantes.router)
app.include_router(livro_ponto.router)
app.include_router(gerencial.router)
app.include_router(prontuario_funcional.router)
app.include_router(vantagens_funcionais.router)
app.include_router(contagem_tempo.router)
app.include_router(banco_horas.router)
app.include_router(estoque.router)
app.include_router(protocolo_sei.router)
app.include_router(pedagogico.router)
app.include_router(pendencias.router)
app.include_router(auditoria.router)
app.include_router(configuracoes.router)
app.include_router(router_users)
app.include_router(backup.router)


@app.get("/health")
async def health():
    """Health check rápido para o Render (limite ~5s). Sem banco/template."""
    return JSONResponse({"status": "ok", "service": "cadastro-servidores"})


@app.get("/")
async def root():
    return RedirectResponse("/dashboard/")


@app.get("/api/sistemas/matriculas")
async def status_matriculas():
    """Indica se o Registro de Matrículas está acessível (atalho do menu)."""
    import urllib.error
    import urllib.request

    url = (settings.matriculas_url or "").strip()
    if not url:
        return JSONResponse({"ok": False, "configured": False, "url": ""})

    try:
        req = urllib.request.Request(url, method="GET", headers={"User-Agent": "CadastroServidores/1.0"})
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            ok = 200 <= int(getattr(resp, "status", 200) or 200) < 500
    except (urllib.error.URLError, TimeoutError, OSError):
        ok = False

    return {"ok": ok, "configured": True, "url": url}


@app.post("/api/heartbeat")
async def heartbeat():
    """Sinal de vida do navegador para encerramento automático do servidor."""
    if is_enabled():
        record_heartbeat()
    return {"ok": True}


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    if exc.status_code == 303 and "Location" in exc.headers:
        return RedirectResponse(exc.headers["Location"], status_code=303)
    if exc.status_code == 403:
        user = None
        token = request.cookies.get("session_token")
        if token:
            data = decode_session_token(token)
            if data:
                user = UsuarioSessao(
                    username=data["username"],
                    nome=data.get("nome", data["username"]),
                    perfil=PerfilUsuario(data["perfil"]),
                    ip=request.client.host if request.client else "unknown",
                )
        return render(templates, request, "errors/403.html", {
            "app_name": settings.app_name,
            "school_name": settings.school_name,
            "user": user,
            "read_only": False,
            "perfil_labels": PERFIL_LABELS,
            "user_perms": set(PERMISSOES.get(user.perfil, set())) if user else set(),
        }, status_code=403)
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


@app.exception_handler(ExcelLockedError)
async def excel_locked_handler(request: Request, exc: ExcelLockedError):
    return render(templates, request, "errors/excel_locked.html", {"message": str(exc), "app_name": settings.app_name}, status_code=423)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    from loguru import logger
    logger.exception(f"Erro não tratado: {exc}")
    user = None
    token = request.cookies.get("session_token")
    if token:
        data = decode_session_token(token)
        if data:
            user = UsuarioSessao(
                username=data["username"],
                nome=data.get("nome", data["username"]),
                perfil=PerfilUsuario(data["perfil"]),
                ip=request.client.host if request.client else "unknown",
            )
    return render(templates, request, "errors/500.html", {
        "app_name": settings.app_name,
        "school_name": settings.school_name,
        "user": user,
        "read_only": False,
        "perfil_labels": PERFIL_LABELS,
        "user_perms": set(PERMISSOES.get(user.perfil, set())) if user else set(),
    }, status_code=500)
