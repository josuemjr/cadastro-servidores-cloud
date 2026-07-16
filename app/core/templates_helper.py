"""Helper para renderização de templates (Starlette 0.40+)."""

from __future__ import annotations

from typing import Any

from fastapi import Request
from fastapi.templating import Jinja2Templates
from starlette.responses import Response

from app.core.config import get_settings, _corrigir_texto_utf8
from app.core.constants import PERMISSOES
from app.schemas.usuario import UsuarioSessao


def build_template_context(
    request: Request | None = None,
    user: UsuarioSessao | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """Contexto Jinja unificado (app, escola, permissões, extras)."""
    settings = get_settings()
    ctx: dict[str, Any] = {
        "app_name": _corrigir_texto_utf8(settings.app_name),
        "school_name": _corrigir_texto_utf8(settings.school_name),
        "school_city": _corrigir_texto_utf8(
            getattr(settings, "school_city", None) or "Campinas - São Paulo"
        ),
        "read_only": False,
    }
    if request is not None:
        ctx["request"] = request
    if user is not None:
        ctx["user"] = user
        ctx["user_perms"] = set(PERMISSOES.get(user.perfil, set()))
        perfil = user.perfil.value if hasattr(user.perfil, "value") else str(user.perfil)
        ctx.setdefault("pode_editar", perfil in ("administrador", "gestao"))
        ctx.setdefault("pode_excluir", perfil == "administrador")
    else:
        ctx["user_perms"] = set()
    ctx.update(extra)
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
    ctx = {"request": request, **raw}
    return templates.TemplateResponse(request, name, ctx, status_code=status_code)
