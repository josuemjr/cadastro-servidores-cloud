"""Dependências FastAPI para injeção."""

from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Request, status

from app.core.constants import PERMISSOES, PerfilUsuario
from app.core.security import decode_session_token
from app.schemas.usuario import UsuarioSessao


def get_current_user(
    request: Request,
    session_token: Annotated[str | None, Cookie(alias="session_token")] = None,
) -> UsuarioSessao:
    """Retorna usuário autenticado da sessão."""
    if not session_token:
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            headers={"Location": "/auth/login"},
        )
    data = decode_session_token(session_token)
    if not data:
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            headers={"Location": "/auth/login?expired=1"},
        )
    return UsuarioSessao(
        username=data["username"],
        nome=data.get("nome", data["username"]),
        perfil=PerfilUsuario(data["perfil"]),
        ip=request.client.host if request.client else "unknown",
    )


def require_permission(*permissions: str):
    """Factory de dependência para verificar permissões."""

    def _checker(user: Annotated[UsuarioSessao, Depends(get_current_user)]) -> UsuarioSessao:
        user_perms = PERMISSOES.get(user.perfil, set())
        if not any(p in user_perms for p in permissions):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso negado")
        return user

    return _checker


OptionalUser = Annotated[UsuarioSessao | None, Depends(lambda: None)]
CurrentUser = Annotated[UsuarioSessao, Depends(get_current_user)]
