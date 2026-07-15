"""Schemas Pydantic de usuário."""

from pydantic import BaseModel, Field

from app.core.constants import PerfilUsuario


class UsuarioBase(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    nome: str = Field(..., min_length=2, max_length=100)
    perfil: PerfilUsuario
    ativo: bool = True


class UsuarioCreate(UsuarioBase):
    password: str = Field(..., min_length=6)


class UsuarioUpdate(BaseModel):
    nome: str | None = None
    perfil: PerfilUsuario | None = None
    password: str | None = Field(None, min_length=6)
    ativo: bool | None = None


class UsuarioResponse(UsuarioBase):
    pass


class UsuarioSessao(BaseModel):
    username: str
    nome: str
    perfil: PerfilUsuario
    ip: str = "unknown"


class LoginRequest(BaseModel):
    username: str
    password: str
