"""Helpers de cookies de sessão/CSRF."""

from __future__ import annotations

from fastapi import Request, Response

from app.core.config import Settings, get_settings


def cookie_secure(request: Request | None = None, settings: Settings | None = None) -> bool:
    """Secure=True se configurado ou se a requisição for HTTPS."""
    cfg = settings or get_settings()
    if getattr(cfg, "cookie_secure", False):
        return True
    if request is not None:
        return request.url.scheme == "https"
    return False


def set_session_cookie(
    response: Response,
    token: str,
    *,
    request: Request | None = None,
    settings: Settings | None = None,
) -> None:
    cfg = settings or get_settings()
    response.set_cookie(
        "session_token",
        token,
        httponly=True,
        samesite="lax",
        secure=cookie_secure(request, cfg),
        max_age=cfg.session_expire_minutes * 60,
        path="/",
    )


def set_csrf_cookie(
    response: Response,
    token: str,
    *,
    request: Request | None = None,
    settings: Settings | None = None,
) -> None:
    cfg = settings or get_settings()
    response.set_cookie(
        "csrf_token",
        token,
        httponly=True,
        samesite="lax",
        secure=cookie_secure(request, cfg),
        path="/",
    )
