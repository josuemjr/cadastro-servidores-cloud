"""Formatação de dados para exibição em telas e relatórios."""



import re

from datetime import date, datetime

from app.core.timeutil import to_br

from typing import Any



CAMPOS_DATA = frozenset({"nascimento", "data"})

RS_PV_FORMATO = re.compile(r"^\d{1,2}(\.\d{3})+/\d{2}$")
CELULAR_FORMATO = re.compile(r"^\(\d{2}\) \d{5}-\d{4}$")
RG_FORMATO = re.compile(r"^\d{1,2}(\.\d{3}){1,2}(-[0-9A-Z]+)?$", re.IGNORECASE)
CPF_FORMATO = re.compile(r"^\d{3}\.\d{3}\.\d{3}-\d{2}$")


def _agrupar_digitos_rs_pv(digitos: str) -> str:
    partes: list[str] = []
    d = digitos
    while d:
        if len(d) <= 3:
            partes.insert(0, d)
            break
        partes.insert(0, d[-3:])
        d = d[:-3]
    return ".".join(partes)


def formatar_rs_pv(valor: Any) -> str:
    """Formata RS/PV como 0.000.000/00 ou 00.000.000/01."""
    if valor is None or valor == "":
        return ""
    texto = str(valor).strip()
    if not texto:
        return ""
    if RS_PV_FORMATO.match(texto):
        return texto

    if "/" in texto:
        esq, _, dir_ = texto.partition("/")
        principal = re.sub(r"\D", "", esq)
        sufixo = re.sub(r"\D", "", dir_)
    else:
        digitos = re.sub(r"\D", "", texto)
        if len(digitos) < 9:
            return texto
        sufixo = digitos[-2:]
        principal = digitos[:-2]

    if not principal:
        return texto

    sufixo = (sufixo + "00")[:2]
    if len(principal) < 7:
        principal = principal.zfill(7)

    return f"{_agrupar_digitos_rs_pv(principal)}/{sufixo}"


def rs_pv_valido(valor: Any) -> bool:
    if not valor or not str(valor).strip():
        return True
    formatado = formatar_rs_pv(valor)
    if not RS_PV_FORMATO.match(formatado):
        return False
    digitos = re.sub(r"\D", "", formatado)
    return len(digitos) >= 9


def _extrair_digitos_celular(valor: Any) -> str:
    digitos = re.sub(r"\D", "", str(valor).strip())
    if len(digitos) > 11 and digitos.startswith("55"):
        digitos = digitos[2:]
    if len(digitos) == 10:
        digitos = f"{digitos[:2]}9{digitos[2:]}"
    return digitos


def formatar_celular(valor: Any) -> str:
    """Formata celular como (00) 00000-0000."""
    if valor is None or valor == "":
        return ""
    texto = str(valor).strip()
    if not texto:
        return ""
    if CELULAR_FORMATO.match(texto):
        return texto
    digitos = _extrair_digitos_celular(texto)
    if len(digitos) != 11:
        return texto
    return f"({digitos[:2]}) {digitos[2:7]}-{digitos[7:]}"


def celular_valido(valor: Any) -> bool:
    if not valor or not str(valor).strip():
        return True
    formatado = formatar_celular(valor)
    if not CELULAR_FORMATO.match(formatado):
        return False
    return len(_extrair_digitos_celular(formatado)) == 11


def formatar_data(valor: Any) -> str:

    """Formata data para exibição dd/mm/aaaa."""

    if valor is None or valor == "":

        return ""

    if isinstance(valor, datetime):
        local = to_br(valor)
        return local.strftime("%d/%m/%Y") if local else ""

    if isinstance(valor, date):

        return valor.strftime("%d/%m/%Y")

    s = str(valor).strip()

    if not s:

        return ""

    if re.match(r"^\d{2}/\d{2}/\d{4}$", s):

        return s

    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)

    if m:

        return f"{m.group(3)}/{m.group(2)}/{m.group(1)}"

    return s





def formatar_data_input(valor: Any) -> str:

    """Formata data para input HTML type=date (aaaa-mm-dd)."""

    if valor is None or valor == "":

        return ""

    if isinstance(valor, datetime):

        return valor.date().isoformat()

    if isinstance(valor, date):

        return valor.isoformat()

    s = str(valor).strip()

    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)

    if m:

        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"

    m = re.match(r"^(\d{2})/(\d{2})/(\d{4})$", s)

    if m:

        return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"

    return ""





def normalizar_cpf_digitos(valor: Any) -> str:
    """Extrai dígitos do CPF, preservando zeros à esquerda (11 posições)."""
    if valor is None or valor == "":
        return ""
    if isinstance(valor, float):
        if not valor.is_integer():
            return re.sub(r"\D", "", str(valor).strip())
        valor = int(valor)
    if isinstance(valor, int):
        digits = str(abs(valor))
    else:
        digits = re.sub(r"\D", "", str(valor).strip())
    if not digits:
        return ""
    if len(digits) > 11:
        return digits
    return digits.zfill(11)


def formatar_cpf(cpf: str | None) -> str:
    """Formata CPF como 000.000.000-00."""
    if cpf is None or cpf == "":
        return ""
    if isinstance(cpf, str) and CPF_FORMATO.match(cpf.strip()):
        return cpf.strip()
    digits = normalizar_cpf_digitos(cpf)
    if len(digits) != 11:
        return str(cpf).strip()
    return f"{digits[:3]}.{digits[3:6]}.{digits[6:9]}-{digits[9:]}"


def cpf_valido(valor: Any) -> bool:
    if not valor or not str(valor).strip():
        return True
    if isinstance(valor, float):
        if not valor.is_integer():
            return False
        brutos = str(int(valor))
    elif isinstance(valor, int):
        brutos = str(abs(valor))
    else:
        brutos = re.sub(r"\D", "", str(valor).strip())
    return 9 <= len(brutos) <= 11





def formatar_rg(rg: str | None, dig: str | None = None) -> str:
    """Formata RG como 0.000.000-0, 0.000.000, 00.000.000-0 ou 00.000.000."""
    if not rg:
        return ""
    rg_s = str(rg).strip()
    dig_s = str(dig).strip().upper() if dig else ""

    # Já formatado e sem dígito extra a aplicar
    if RG_FORMATO.match(rg_s) and not dig_s:
        return rg_s

    # Se o texto já traz sufixo (-X), o corpo não inclui o dígito
    if "-" in rg_s:
        corpo, _, sufixo = rg_s.rpartition("-")
        sufixo = sufixo.strip().upper()
        if sufixo and not dig_s:
            dig_s = sufixo
        numeros = re.sub(r"\D", "", corpo)
    else:
        numeros = re.sub(r"\D", "", rg_s)

    if not numeros:
        return rg_s

    # Idempotente: se já estava formatado com o mesmo dígito, devolve o original
    if RG_FORMATO.match(rg_s):
        _, dig_existente = parse_rg_completo(rg_s)
        if (dig_existente or "") == (dig_s or ""):
            return rg_s

    corpo_fmt = _agrupar_digitos_rs_pv(numeros)
    if dig_s:
        return f"{corpo_fmt}-{dig_s}"
    return corpo_fmt


def parse_rg_completo(valor: Any) -> tuple[str | None, str | None]:
    """Separa RG formatado em número (sem máscara) e dígito verificador."""
    if valor is None or valor == "":
        return None, None
    texto = str(valor).strip()
    if not texto:
        return None, None

    dig: str | None = None
    corpo = texto
    if "-" in texto:
        corpo, _, sufixo = texto.rpartition("-")
        sufixo = sufixo.strip().upper()
        if sufixo:
            dig = sufixo

    numeros = re.sub(r"\D", "", corpo)
    if not numeros:
        return None, dig
    return numeros, dig


def rg_valido(valor: Any) -> bool:
    if not valor or not str(valor).strip():
        return True
    body, _ = parse_rg_completo(valor)
    if not body:
        return False
    return 7 <= len(body) <= 8





def formatar_valor_exibicao(valor: Any, campo: str = "") -> str:
    """Formata valor para exibição em telas."""
    from app.core.strings import normalizar_texto

    if campo in CAMPOS_DATA or isinstance(valor, (date, datetime)):
        if valor is None or valor == "":
            return ""
        return formatar_data(valor)

    texto = normalizar_texto(valor)
    if texto is None:
        return ""

    if campo == "rs_pv":
        return formatar_rs_pv(texto)

    if campo == "celular":
        return formatar_celular(texto)

    if campo == "cpf":
        return formatar_cpf(texto)

    if campo == "rg":
        return formatar_rg(texto)

    if campo in {"celular", "telefone", "telefone2"}:
        return formatar_celular(texto)

    return texto





def formatar_linha_servidor(row: dict, incluir_rg: bool = False) -> dict:

    """Aplica formatações de exibição em uma linha de dados."""

    out = dict(row)

    if out.get("cpf"):

        out["cpf"] = formatar_cpf(out["cpf"])

    if out.get("rs_pv"):

        out["rs_pv"] = formatar_rs_pv(out["rs_pv"])

    if out.get("celular"):

        out["celular"] = formatar_celular(out["celular"])

    if out.get("telefone"):

        out["telefone"] = formatar_celular(out["telefone"])

    if out.get("telefone2"):

        out["telefone2"] = formatar_celular(out["telefone2"])

    if incluir_rg and out.get("rg"):

        out["rg"] = formatar_rg(out.get("rg"), out.get("dig"))

    for campo in CAMPOS_DATA:

        if out.get(campo):

            out[campo] = formatar_data(out[campo])

    return out


