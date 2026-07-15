"""Testes de formatação e IDs."""

import re
from datetime import date

from app.core.constants import format_servidor_id
from app.core.formatters import (
    formatar_celular,
    formatar_cpf,
    formatar_data,
    formatar_linha_servidor,
    formatar_rg,
    formatar_rs_pv,
    parse_rg_completo,
    celular_valido,
    cpf_valido,
    rg_valido,
    rs_pv_valido,
)
from app.core.dates import parse_date


def test_format_servidor_id_expande_alem_de_9999():
    assert format_servidor_id(1) == "SERV-0001"
    assert format_servidor_id(9999) == "SERV-9999"
    assert format_servidor_id(10000) == "SERV-10000"


def test_formatar_data_br():
    assert formatar_data(date(2024, 3, 15)) == "15/03/2024"
    assert formatar_data("2024-03-15") == "15/03/2024"
    assert formatar_data("15/03/2024") == "15/03/2024"


def test_parse_data_br():
    assert parse_date("15/03/2024") == date(2024, 3, 15)
    assert parse_date("2024-03-15") == date(2024, 3, 15)


def test_formatar_linha_servidor_datas():
    row = {"nome": "TESTE", "nascimento": date(1990, 1, 2), "data": "2020-05-10"}
    out = formatar_linha_servidor(row)
    assert out["nascimento"] == "02/01/1990"
    assert out["data"] == "10/05/2020"


def test_formatar_rs_pv():
    assert formatar_rs_pv("0.000.000/00") == "0.000.000/00"
    assert formatar_rs_pv("00.000.000/01") == "00.000.000/01"
    assert formatar_rs_pv("000000000") == "0.000.000/00"
    assert formatar_rs_pv("0000000001") == "00.000.000/01"
    assert formatar_rs_pv("1234567/01") == "1.234.567/01"
    assert formatar_rs_pv("") == ""
    assert rs_pv_valido("0.000.000/00")
    assert rs_pv_valido("123") is False


def test_formatar_linha_servidor_rs_pv():
    out = formatar_linha_servidor({"rs_pv": "0000000001"})
    assert out["rs_pv"] == "00.000.000/01"


def test_formatar_celular():
    assert formatar_celular("(19) 99254-2028") == "(19) 99254-2028"
    assert formatar_celular("19992542028") == "(19) 99254-2028"
    assert formatar_celular("5519992542028") == "(19) 99254-2028"
    assert formatar_celular("(19) 99700-0477") == "(19) 99700-0477"
    assert formatar_celular("") == ""
    assert celular_valido("(19) 99254-2028")
    assert celular_valido("123") is False


def test_formatar_linha_servidor_celular():
    out = formatar_linha_servidor({"celular": "19992542028"})
    assert out["celular"] == "(19) 99254-2028"


def test_formatar_rg():
    assert formatar_rg("5135637", "5") == "5.135.637-5"
    assert formatar_rg("14467157", None) == "14.467.157"
    assert formatar_rg("17252465", None) == "17.252.465"
    assert formatar_rg("5494756", "X") == "5.494.756-X"
    assert formatar_rg("60742849", "74") == "60.742.849-74"
    assert formatar_rg(None, "5") == ""
    assert formatar_rg("5.135.637-5") == "5.135.637-5"
    # Não duplica dígito quando RG já formatado + dig informado
    assert formatar_rg("20.622.921-5", "5") == "20.622.921-5"
    assert formatar_rg(formatar_rg("20622921", "5"), "5") == "20.622.921-5"


def test_parse_rg_completo():
    assert parse_rg_completo("5.135.637-5") == ("5135637", "5")
    assert parse_rg_completo("14.467.157") == ("14467157", None)
    assert parse_rg_completo("5135637") == ("5135637", None)
    assert parse_rg_completo("") == (None, None)
    assert rg_valido("5.135.637-5")
    assert rg_valido("14.467.157")
    assert rg_valido("123") is False


def test_formatar_linha_servidor_rg():
    out = formatar_linha_servidor({"rg": "5135637", "dig": "5"}, incluir_rg=True)
    assert out["rg"] == "5.135.637-5"


def test_formatar_cpf():
    assert formatar_cpf("96419113849") == "964.191.138-49"
    assert formatar_cpf("5353772822") == "053.537.728-22"
    assert formatar_cpf("000.319.073-00") == "000.319.073-00"
    assert formatar_cpf(5353772822) == "053.537.728-22"
    assert formatar_cpf(5353772822.0) == "053.537.728-22"
    assert formatar_cpf("") == ""
    assert cpf_valido("5353772822")
    assert cpf_valido("000.319.073-00")
    assert cpf_valido("123") is False


def test_formatar_linha_servidor_cpf():
    out = formatar_linha_servidor({"cpf": "5353772822"})
    assert out["cpf"] == "053.537.728-22"
