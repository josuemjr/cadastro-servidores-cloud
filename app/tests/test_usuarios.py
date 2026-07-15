"""Testes de gestão de usuários."""

import pytest

from app.core.constants import PerfilUsuario
from app.schemas.usuario import UsuarioCreate, UsuarioUpdate
from app.services.usuario_service import UsuarioService


@pytest.fixture
def service(clean_db, tmp_dirs):
    return UsuarioService(tmp_dirs)


def test_criar_usuario_consulta(service):
    user = service.criar(UsuarioCreate(
        username="consulta1",
        nome="Usuário Consulta",
        perfil=PerfilUsuario.CONSULTA,
        password="senha123",
    ))
    assert user.username == "consulta1"
    assert user.perfil == PerfilUsuario.CONSULTA
    assert service.authenticate("consulta1", "senha123") is not None


def test_criar_usuario_gestao(service):
    user = service.criar(UsuarioCreate(
        username="gestao1",
        nome="Usuário Gestão",
        perfil=PerfilUsuario.GESTAO,
        password="senha123",
    ))
    assert user.perfil == PerfilUsuario.GESTAO


def test_criar_usuario_duplicado(service):
    dados = UsuarioCreate(
        username="dup",
        nome="Duplicado",
        perfil=PerfilUsuario.CONSULTA,
        password="senha123",
    )
    service.criar(dados)
    with pytest.raises(ValueError, match="já existe"):
        service.criar(dados)


def test_atualizar_usuario(service):
    service.criar(UsuarioCreate(
        username="editar1",
        nome="Nome Antigo",
        perfil=PerfilUsuario.CONSULTA,
        password="senha123",
    ))
    atualizado = service.atualizar("editar1", UsuarioUpdate(
        nome="Nome Novo",
        perfil=PerfilUsuario.GESTAO,
    ))
    assert atualizado.nome == "Nome Novo"
    assert atualizado.perfil == PerfilUsuario.GESTAO


def test_obter_usuario(service):
    service.criar(UsuarioCreate(
        username="ver1",
        nome="Ver Usuário",
        perfil=PerfilUsuario.CONSULTA,
        password="senha123",
    ))
    assert service.obter("ver1") is not None
    assert service.obter("inexistente") is None
