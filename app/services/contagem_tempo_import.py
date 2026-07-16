"""Importação da planilha ContagemTempo2024 (aba CONTAGEM) — sem persistir o arquivo."""

from __future__ import annotations

from datetime import date, datetime
from io import BytesIO
from typing import Any, BinaryIO

import openpyxl

from app.core.formatters import normalizar_cpf_digitos
from app.services.contagem_tempo_calculo import CODIGOS_DEDUCAO

# Colunas J..S na planilha → códigos
_COL_DEDUCAO = {
    10: "FM",   # J
    11: "J",    # K
    12: "LF",   # L
    13: "LS",   # M
    14: "I",    # N
    15: "LSV",  # O
    16: "IE",   # P
    17: "OUTROS_1",  # Q
    18: "OUTROS_2",  # R
    19: "CONC",  # S
}


def _cell_str(ws, row: int, col: int) -> str:
    val = ws.cell(row, col).value
    if val is None:
        return ""
    return str(val).strip()


def _cell_date(ws, row: int, col: int) -> str:
    val = ws.cell(row, col).value
    if val is None or val == "":
        return ""
    if isinstance(val, datetime):
        return val.date().isoformat()
    if isinstance(val, date):
        return val.isoformat()
    s = str(val).strip()
    # dd/mm/yyyy
    if len(s) >= 10 and s[2] == "/" and s[5] == "/":
        try:
            d, m, y = int(s[:2]), int(s[3:5]), int(s[6:10])
            return date(y, m, d).isoformat()
        except ValueError:
            return ""
    if len(s) >= 10 and s[4] == "-":
        return s[:10]
    return ""


def _cell_int(ws, row: int, col: int) -> int:
    val = ws.cell(row, col).value
    if val is None or val == "":
        return 0
    try:
        return max(0, int(float(val)))
    except (TypeError, ValueError):
        return 0


def _linha_tem_dados(ws, row: int, *, eventual: bool = False) -> bool:
    if _cell_str(ws, row, 2) or _cell_str(ws, row, 3):
        return True
    if _cell_date(ws, row, 7) or _cell_date(ws, row, 8):
        return True
    if eventual and _cell_int(ws, row, 9) > 0:
        return True
    return False


def _ler_deducoes(ws, row: int) -> dict[str, int]:
    out = {c: 0 for c in CODIGOS_DEDUCAO}
    for col, codigo in _COL_DEDUCAO.items():
        out[codigo] = _cell_int(ws, row, col)
    return out


def _ler_periodo_comum(ws, row: int) -> dict[str, Any] | None:
    if not _linha_tem_dados(ws, row):
        return None
    return {
        "origem": "comum",
        "cargo_funcao": _cell_str(ws, row, 2),
        "unidade_escolar": _cell_str(ws, row, 3),
        "cat": _cell_str(ws, row, 4).upper(),
        "quadro": _cell_str(ws, row, 5).upper(),
        "campo": _cell_str(ws, row, 6).upper(),
        "inicio": _cell_date(ws, row, 7),
        "fim": _cell_date(ws, row, 8),
        "dias_informados": None,
        "deducoes": _ler_deducoes(ws, row),
        "observacao": "",
    }


def _ler_periodo_eventual(ws, row: int) -> dict[str, Any] | None:
    if not _linha_tem_dados(ws, row, eventual=True):
        return None
    dias = _cell_int(ws, row, 9)
    return {
        "origem": "eventual",
        "cargo_funcao": _cell_str(ws, row, 2),
        "unidade_escolar": _cell_str(ws, row, 3),
        "cat": _cell_str(ws, row, 4).upper(),
        "quadro": _cell_str(ws, row, 5).upper(),
        "campo": _cell_str(ws, row, 6).upper(),
        "inicio": _cell_date(ws, row, 7),
        "fim": _cell_date(ws, row, 8),
        "dias_informados": dias if dias > 0 else None,
        "deducoes": {c: 0 for c in CODIGOS_DEDUCAO},
        "observacao": "",
    }


def importar_planilha_contagem(source: bytes | BinaryIO | BytesIO) -> dict[str, Any]:
    """
    Lê a aba CONTAGEM e devolve um dict de ficha (sem id).
    Não grava arquivo em disco.
    """
    if isinstance(source, (bytes, bytearray)):
        bio = BytesIO(source)
    else:
        bio = source  # type: ignore[assignment]
    wb = openpyxl.load_workbook(bio, data_only=True, read_only=True)
    try:
        if "CONTAGEM" not in wb.sheetnames:
            raise ValueError("A planilha não contém a aba CONTAGEM")
        ws = wb["CONTAGEM"]

        nome = _cell_str(ws, 3, 2)
        cpf_raw = _cell_str(ws, 3, 4)
        # CPF pode estar mesclado D3:F3 — openpyxl retorna valor na âncora
        if not cpf_raw:
            cpf_raw = _cell_str(ws, 3, 5) or _cell_str(ws, 3, 6)
        cpf = normalizar_cpf_digitos(cpf_raw) or cpf_raw
        cargo = _cell_str(ws, 3, 7)
        cat = _cell_str(ws, 3, 11).upper()
        quadro = _cell_str(ws, 3, 13).upper()
        nascimento = _cell_date(ws, 3, 15)
        unidade_atual = _cell_str(ws, 83, 3)

        periodos: list[dict[str, Any]] = []
        for row in range(7, 74):
            p = _ler_periodo_comum(ws, row)
            if p:
                periodos.append(p)
        for row in (79, 80, 81):
            p = _ler_periodo_eventual(ws, row)
            if p:
                periodos.append(p)

        if not nome and not cpf and not periodos:
            raise ValueError("Planilha sem dados de servidor ou períodos preenchidos")

        return {
            "nome": nome,
            "cpf": cpf,
            "cargo_funcao": cargo,
            "cat": cat,
            "quadro": quadro,
            "nascimento": nascimento,
            "unidade_atual": unidade_atual,
            "observacoes": "Importado da planilha ContagemTempo",
            "periodos": periodos,
        }
    finally:
        wb.close()
