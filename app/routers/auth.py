"""Router de autenticação."""

from fastapi import APIRouter, Form, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from app.core.jinja_env import get_templates

from pydantic import ValidationError

from app.core.config import get_settings
from app.core.constants import OperacaoAuditoria
from app.core.cookies import set_csrf_cookie, set_session_cookie
from app.core.security import create_session_token, generate_csrf_token, validate_csrf
from app.core.templates_helper import render
from app.schemas.usuario import LoginRequest
from app.services.auditoria_service import AuditoriaService
from app.services.usuario_service import UsuarioService

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()
templates = get_templates()
usuario_service = UsuarioService()
auditoria = AuditoriaService()


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, expired: int = 0):
    cfg = get_settings()
    csrf = generate_csrf_token()
    request.state.csrf_token = csrf
    response = render(
        templates, request, "auth/login.html",
        {
            "csrf_token": csrf,
            "expired": expired,
            "app_name": cfg.app_name,
            "school_name": cfg.school_name,
            "school_city": getattr(cfg, "school_city", None) or "Campinas - São Paulo",
        },
    )
    set_csrf_cookie(response, csrf, request=request, settings=cfg)
    return response


@router.post("/login")
async def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    csrf_token: str = Form(...),
    csrf_cookie: str = Form(alias="csrf_token", default=""),
):
    session_csrf = request.cookies.get("csrf_token", "")
    if not validate_csrf(session_csrf, csrf_token):
        return RedirectResponse("/auth/login?error=csrf", status_code=303)
    try:
        creds = LoginRequest(username=username, password=password)
    except ValidationError:
        return RedirectResponse("/auth/login?error=1", status_code=303)
    user = usuario_service.authenticate(creds.username, creds.password)
    ip = request.client.host if request.client else "unknown"
    if not user:
        auditoria.registrar(creds.username, ip, OperacaoAuditoria.LOGIN, detalhes="Falha de autenticação")
        return RedirectResponse("/auth/login?error=1", status_code=303)
    token = create_session_token({
        "username": user.username,
        "nome": user.nome,
        "perfil": user.perfil.value,
    })
    auditoria.registrar(user.username, ip, OperacaoAuditoria.LOGIN)
    response = RedirectResponse("/dashboard/", status_code=303)
    set_session_cookie(response, token, request=request, settings=settings)
    return response


@router.get("/logout")
async def logout(request: Request):
    from app.core.dependencies import get_current_user
    try:
        user = get_current_user(request, request.cookies.get("session_token"))
        ip = request.client.host if request.client else "unknown"
        auditoria.registrar(user.username, ip, OperacaoAuditoria.LOGOUT)
    except Exception:
        pass
    response = RedirectResponse("/auth/login", status_code=303)
    response.delete_cookie("session_token", path="/", samesite="lax")
    response.delete_cookie("csrf_token", path="/", samesite="lax")
    return response
