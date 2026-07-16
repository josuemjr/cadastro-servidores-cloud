"""Helper para renderização de templates (Starlette 0.40+)."""

from __future__ import annotations

from typing import Any

from fastapi import Request
from fastapi.templating import Jinja2Templates
from starlette.responses import Response

from app.core.config import get_settings, _corrigir_texto_utf8
from app.core.constants import PERMISSOES
from app.core.cookies import set_csrf_cookie
from app.core.security import generate_csrf_token
from app.schemas.usuario import UsuarioSessao


def _resolve_csrf_token(request: Request | None) -> str | None:
    if request is None:
        return None
    token = getattr(request.state, "csrf_token", None) or request.cookies.get("csrf_token")
    if not token:
        token = generate_csrf_token()
        request.state.csrf_token = token
        request.state.csrf_token_new = True
    return token


def build_template_context(
    request: Request | None = None,
    user: UsuarioSessao | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """Contexto Jinja unificado (app, escola, permissões, extras)."""
    settings = get_settings()
    from app.core.auto_shutdown import is_enabled as auto_shutdown_enabled

    ctx: dict[str, Any] = {
        "app_name": _corrigir_texto_utf8(settings.app_name),
        "school_name": _corrigir_texto_utf8(settings.school_name),
        "school_city": _corrigir_texto_utf8(
            getattr(settings, "school_city", None) or "Campinas - São Paulo"
        ),
        "read_only": False,
        "auto_shutdown": auto_shutdown_enabled(),
    }
    if request is not None:
        ctx["request"] = request
        csrf = _resolve_csrf_token(request)
        if csrf:
            ctx["csrf_token"] = csrf
    if user is not None:
        ctx["user"] = user
        ctx["user_perms"] = set(PERMISSOES.get(user.perfil, set()))
        perfil = user.perfil.value if hasattr(user.perfil, "value") else str(user.perfil)
        ctx.setdefault("pode_editar", perfil in ("administrador", "gestao"))
        ctx.setdefault("pode_excluir", perfil == "administrador")
    else:
        ctx["user_perms"] = set()
    ctx.update(extra)
    if "csrf_token" not in ctx and request is not None:
        csrf = _resolve_csrf_token(request)
        if csrf:
            ctx["csrf_token"] = csrf
    return ctx


def render(
    templates: Jinja2Templates,
    request: Request,
    name: str,
    context: dict | None = None,
    status_code: int = 200,
) -> Response:
    """Renderiza template Jinja2 com API atual do Starlette."""
    raw = dict(context or {})
    user = raw.get("user")
    # Garante user_perms mesmo se o router montou o dict à mão
    if user is not None and "user_perms" not in raw:
        raw["user_perms"] = set(PERMISSOES.get(user.perfil, set()))
    elif "user_perms" not in raw:
        raw["user_perms"] = set()
    if "app_name" not in raw or "school_name" not in raw or "school_city" not in raw:
        settings = get_settings()
        raw.setdefault("app_name", _corrigir_texto_utf8(settings.app_name))
        raw.setdefault("school_name", _corrigir_texto_utf8(settings.school_name))
        raw.setdefault(
            "school_city",
            _corrigir_texto_utf8(
                getattr(settings, "school_city", None) or "Campinas - São Paulo"
            ),
        )
    else:
        for key in ("app_name", "school_name", "school_city"):
            if isinstance(raw.get(key), str):
                raw[key] = _corrigir_texto_utf8(raw[key])
    if "auto_shutdown" not in raw:
        from app.core.auto_shutdown import is_enabled as auto_shutdown_enabled
        raw["auto_shutdown"] = auto_shutdown_enabled()
    if "csrf_token" not in raw:
        csrf = _resolve_csrf_token(request)
        if csrf:
            raw["csrf_token"] = csrf
    # Mantém o mesmo token do formulário no request.state (evita middleware gerar outro)
    if raw.get("csrf_token"):
        request.state.csrf_token = str(raw["csrf_token"])
    ctx = {"request": request, **raw}
    response = templates.TemplateResponse(request, name, ctx, status_code=status_code)
    token = raw.get("csrf_token")
    if token and (
        getattr(request.state, "csrf_token_new", False)
        or not request.cookies.get("csrf_token")
    ):
        set_csrf_cookie(response, str(token), request=request, settings=get_settings())
    return response
