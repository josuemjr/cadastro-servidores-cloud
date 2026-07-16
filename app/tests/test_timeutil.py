"""Testes do fuso America/Sao_Paulo."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app.core.timeutil import APP_TZ, format_br, now_br, today_br, to_br


def test_now_br_usa_sao_paulo():
    agora = now_br()
    assert agora.tzinfo is not None
    assert agora.tzinfo.key == "America/Sao_Paulo" or agora.utcoffset() == APP_TZ.utcoffset(agora)


def test_today_br_alinha_com_now_br():
    assert today_br() == now_br().date()


def test_to_br_converte_utc():
    utc = datetime(2026, 7, 16, 2, 30, tzinfo=timezone.utc)  # 23:30 do dia 15 em SP
    local = to_br(utc)
    assert local is not None
    assert local.hour == 23
    assert local.day == 15
    assert format_br(utc) == "15/07/2026 23:30:00"


def test_format_br_naive_como_brasilia():
    naive = datetime(2026, 7, 15, 22, 0, 0)
    assert format_br(naive) == "15/07/2026 22:00:00"
