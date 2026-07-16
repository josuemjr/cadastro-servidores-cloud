"""Segurança: hash de senhas, sessões e CSRF."""

import secrets
from datetime import datetime

from app.core.timeutil import now_utc
from typing import Any

import bcrypt
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.core.config import get_settings


def hash_password(password: str) -> str:
    """Gera hash bcrypt da senha."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    """Verifica senha contra hash."""
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def _serializer() -> URLSafeTimedSerializer:
    settings = get_settings()
    return URLSafeTimedSerializer(settings.secret_key, salt="session-salt")


def create_session_token(data: dict[str, Any]) -> str:
    """Cria token de sessão assinado."""
    payload = {**data, "created_at": now_utc().isoformat()}
    return _serializer().dumps(payload)


def decode_session_token(token: str) -> dict[str, Any] | None:
    """Decodifica token de sessão validando expiração."""
    settings = get_settings()
    max_age = settings.session_expire_minutes * 60
    try:
        return _serializer().loads(token, max_age=max_age)
    except (BadSignature, SignatureExpired):
        return None


def generate_csrf_token() -> str:
    """Gera token CSRF aleatório."""
    return secrets.token_urlsafe(32)


def validate_csrf(session_token: str | None, form_token: str | None) -> bool:
    """Valida token CSRF do formulário."""
    if not session_token or not form_token:
        return False
    return secrets.compare_digest(session_token, form_token)
