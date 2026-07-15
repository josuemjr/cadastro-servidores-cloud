"""Testes de autenticação e usuários."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.usuario_service import UsuarioService

client = TestClient(app)


def test_login_page():
    response = client.get("/auth/login")
    assert response.status_code == 200
    assert "login" in response.text.lower() or "entrar" in response.text.lower()
    assert "Sistema de Gestão de Servidores" in response.text


def test_heartbeat_endpoint():
    response = client.post("/api/heartbeat")
    assert response.status_code == 200
    assert response.json() == {"ok": True}


def test_dashboard_redirect_without_auth():
    response = client.get("/dashboard/", follow_redirects=False)
    assert response.status_code in (303, 307, 401, 403)


def test_usuario_authenticate():
    service = UsuarioService()
    user = service.authenticate("admin", "admin123")
    assert user is not None
    assert user.username == "admin"


def test_usuario_authenticate_fail():
    service = UsuarioService()
    user = service.authenticate("admin", "wrong")
    assert user is None
