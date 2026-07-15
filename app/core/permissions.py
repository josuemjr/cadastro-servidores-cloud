"""Utilitários de permissão de acesso."""

from app.core.constants import PERMISSOES, PerfilUsuario
from app.schemas.usuario import UsuarioSessao


def has_permission(user: UsuarioSessao, *permissions: str) -> bool:
    """Verifica se o perfil do usuário possui alguma das permissões."""
    user_perms = PERMISSOES.get(user.perfil, set())
    return any(p in user_perms for p in permissions)


PERFIL_DESCRICAO = {
    PerfilUsuario.ADMINISTRADOR: "acesso completo ao sistema",
    PerfilUsuario.GESTAO: "consulta, inclusão e alteração de registros",
    PerfilUsuario.CONSULTA: "somente consulta",
}
