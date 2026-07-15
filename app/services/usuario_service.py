"""Serviço de gestão de usuários — persistência PostgreSQL."""

from __future__ import annotations

from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.core.constants import PerfilUsuario
from app.core.security import hash_password, verify_password
from app.db.models import UsuarioRow
from app.db.session import session_scope
from app.schemas.usuario import UsuarioCreate, UsuarioResponse, UsuarioUpdate


class UsuarioService:
    """Gerencia usuários no PostgreSQL."""

    def __init__(self, settings: Settings | None = None, *, seed: bool = False):
        self.settings = settings or get_settings()
        self._seeded = False
        if seed:
            self.ensure_seed()

    def ensure_seed(self) -> None:
        """Garante admin padrão (lazy / bootstrap)."""
        if self._seeded:
            return
        self._ensure_default_admin()
        self._seeded = True

    def _ensure_default_admin(self) -> None:
        with session_scope() as session:
            if session.get(UsuarioRow, "admin") is not None:
                return
            session.add(
                UsuarioRow(
                    username="admin",
                    nome="Administrador do Sistema",
                    perfil=PerfilUsuario.ADMINISTRADOR.value,
                    password_hash=hash_password("admin123"),
                    ativo=True,
                )
            )

    @staticmethod
    def _to_response(user: UsuarioRow) -> UsuarioResponse:
        return UsuarioResponse(
            username=user.username,
            nome=user.nome,
            perfil=PerfilUsuario(user.perfil),
            ativo=bool(user.ativo),
        )

    def authenticate(self, username: str, password: str) -> UsuarioResponse | None:
        self.ensure_seed()
        with session_scope() as session:
            user = session.get(UsuarioRow, username)
            if not user or not user.ativo:
                return None
            if not verify_password(password, user.password_hash):
                return None
            return self._to_response(user)

    def obter(self, username: str) -> UsuarioResponse | None:
        self.ensure_seed()
        with session_scope() as session:
            user = session.get(UsuarioRow, username)
            if not user:
                return None
            return self._to_response(user)

    def listar(self) -> list[UsuarioResponse]:
        self.ensure_seed()
        with session_scope() as session:
            rows = session.scalars(select(UsuarioRow).order_by(UsuarioRow.username)).all()
            return [self._to_response(u) for u in rows]

    def criar(self, data: UsuarioCreate) -> UsuarioResponse:
        with session_scope() as session:
            if session.get(UsuarioRow, data.username) is not None:
                raise ValueError("Usuário já existe")
            session.add(
                UsuarioRow(
                    username=data.username,
                    nome=data.nome,
                    perfil=data.perfil.value,
                    password_hash=hash_password(data.password),
                    ativo=data.ativo,
                )
            )
        return UsuarioResponse(
            username=data.username,
            nome=data.nome,
            perfil=data.perfil,
            ativo=data.ativo,
        )

    def atualizar(self, username: str, data: UsuarioUpdate) -> UsuarioResponse:
        with session_scope() as session:
            user = session.get(UsuarioRow, username)
            if user is None:
                raise ValueError("Usuário não encontrado")
            if data.nome is not None:
                user.nome = data.nome
            if data.perfil is not None:
                user.perfil = data.perfil.value
            if data.ativo is not None:
                user.ativo = data.ativo
            if data.password:
                user.password_hash = hash_password(data.password)
            session.flush()
            return self._to_response(user)

    def excluir(self, username: str) -> bool:
        if username == "admin":
            raise ValueError("Não é possível excluir o administrador padrão")
        with session_scope() as session:
            user = session.get(UsuarioRow, username)
            if user is None:
                return False
            session.delete(user)
        return True
