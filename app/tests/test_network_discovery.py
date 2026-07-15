"""Testes da descoberta de rede."""

from app.core.network_discovery import (
    DISCOVERY_PORT,
    OK_PREFIX,
    _montar_resposta,
    url_do_servidor,
)


def test_montar_resposta_formato():
    raw = _montar_resposta(8000).decode("utf-8")
    assert raw.startswith(OK_PREFIX)
    partes = raw[len(OK_PREFIX):].split("|")
    assert len(partes) == 3
    assert partes[0] == "8000"
    assert partes[1]
    assert partes[2]


def test_url_do_servidor():
    info = {"port": "8001", "host": "PC-ESCOLA", "ip": "192.168.0.10"}
    assert url_do_servidor(info) == "http://192.168.0.10:8001"
    assert url_do_servidor(info, preferir_ip=False) == "http://PC-ESCOLA:8001"
    assert url_do_servidor({"ip": "10.0.0.2", "host": "x"}) == "http://10.0.0.2:8001"


def test_discovery_port():
    assert DISCOVERY_PORT == 38477
