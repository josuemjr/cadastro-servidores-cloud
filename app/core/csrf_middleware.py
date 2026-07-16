"""Middleware CSRF (double-submit cookie) para mutações HTTP."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from starlette.datastructures import FormData
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import RedirectResponse, Response

from app.core.config import get_settings
from app.core.cookies import set_csrf_cookie
from app.core.security import generate_csrf_token, validate_csrf

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})
_EXEMPT_PATHS = frozenset({
    "/api/heartbeat",
    "/health",
    "/api/sistemas/matriculas",
})


def _response_sets_csrf_cookie(response: Response) -> bool:
    """True se a view já definiu o cookie csrf_token nesta resposta."""
    for key, value in getattr(response, "raw_headers", ()) or ():
        if key.lower() == b"set-cookie" and value.lower().startswith(b"csrf_token="):
            return True
    # Fallback para headers já materializados
    try:
        raw = response.headers.getlist("set-cookie")
    except Exception:
        single = response.headers.get("set-cookie")
        raw = [single] if single else []
    for item in raw:
        if item and item.lower().startswith("csrf_token="):
            return True
    return False


class CsrfMiddleware(BaseHTTPMiddleware):
    """Valida CSRF em POST/PUT/PATCH/DELETE e garante cookie em respostas HTML.

    Faz buffer do body para não quebrar o parsing de Form() nos routers.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path
        if request.method not in _SAFE_METHODS and path not in _EXEMPT_PATHS:
            cookie_token = request.cookies.get("csrf_token")
            form_token, receive = await self._extract_token_and_replay(request)
            if not validate_csrf(cookie_token, form_token):
                if path.startswith("/auth/"):
                    return RedirectResponse("/auth/login?error=csrf", status_code=303)
                dest = self._safe_redirect_target(request)
                sep = "&" if "?" in dest else "?"
                return RedirectResponse(f"{dest}{sep}erro=csrf", status_code=303)
            request = Request(request.scope, receive)

        response = await call_next(request)
        self._ensure_csrf_cookie(request, response)
        return response

    @staticmethod
    def _safe_redirect_target(request: Request) -> str:
        referer = request.headers.get("referer") or ""
        if not referer:
            return "/"
        parsed = urlparse(referer)
        if parsed.netloc and parsed.netloc != request.url.netloc:
            return "/"
        path = parsed.path or "/"
        if parsed.query:
            return f"{path}?{parsed.query}"
        return path

    @staticmethod
    async def _extract_token_and_replay(request: Request):
        """Lê o body uma vez, extrai csrf_token e devolve receive reutilizável."""
        body = await request.body()

        async def receive():
            return {"type": "http.request", "body": body, "more_body": False}

        content_type = (request.headers.get("content-type") or "").lower()
        token: str | None = None
        if "application/x-www-form-urlencoded" in content_type:
            try:
                parsed = parse_qs(body.decode("utf-8", errors="ignore"), keep_blank_values=True)
                vals = parsed.get("csrf_token") or []
                token = vals[0] if vals else None
            except Exception:
                token = None
        elif "multipart/form-data" in content_type:
            tmp = Request(request.scope, receive)
            try:
                form: FormData = await tmp.form()
                raw = form.get("csrf_token")
                token = raw if isinstance(raw, str) else None
            except Exception:
                token = None

            async def receive_again():
                return {"type": "http.request", "body": body, "more_body": False}

            return token, receive_again
        else:
            token = request.headers.get("x-csrf-token")

        return token, receive

    @staticmethod
    def _ensure_csrf_cookie(request: Request, response: Response) -> None:
        if request.method not in _SAFE_METHODS:
            return
        # Nunca sobrescrever um cookie já definido pela view (ex.: /auth/login)
        if _response_sets_csrf_cookie(response):
            return
        token = getattr(request.state, "csrf_token", None) or request.cookies.get("csrf_token")
        if not token:
            token = generate_csrf_token()
            request.state.csrf_token_new = True
        request.state.csrf_token = token
        if not request.cookies.get("csrf_token") or getattr(request.state, "csrf_token_new", False):
            set_csrf_cookie(response, token, request=request, settings=get_settings())
