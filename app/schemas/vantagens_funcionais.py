"""Schemas Pydantic — Vantagens Funcionais."""

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.formatters import cpf_valido, formatar_cpf, normalizar_cpf_digitos

NUMERO_ATS_OPCOES = tuple(f"{i}º" for i in range(1, 11))


def normalizar_numero_ats(valor: str) -> str:
    s = (valor or "").strip()
    if s in NUMERO_ATS_OPCOES:
        return s
    digits = "".join(ch for ch in s if ch.isdigit())
    if digits.isdigit():
        n = int(digits)
        if 1 <= n <= 10:
            return f"{n}º"
    raise ValueError("Nº ATS deve ser de 1º a 10º")


class VantagemAtsForm(BaseModel):
    nome: str = Field(..., min_length=2, max_length=200)
    cpf: str = Field(..., min_length=11, max_length=18)
    cargo_funcao: str = Field(..., min_length=1, max_length=200)
    data_ultimo_ats: str = Field(..., min_length=1, max_length=32)
    numero_ats: str = Field(..., min_length=1, max_length=10)
    observacoes: str = Field(default="", max_length=2000)

    @field_validator("nome", "cpf", "cargo_funcao", "data_ultimo_ats", "numero_ats", "observacoes", mode="before")
    @classmethod
    def strip_str(cls, v):
        return "" if v is None else str(v).strip()

    @field_validator("nome")
    @classmethod
    def upper_nome(cls, v: str) -> str:
        return v.upper()

    @field_validator("cpf")
    @classmethod
    def validar_cpf(cls, v: str) -> str:
        digits = normalizar_cpf_digitos(v)
        if len(digits) != 11 or not cpf_valido(v):
            raise ValueError("CPF inválido. Informe 11 dígitos.")
        return formatar_cpf(v) or v

    @field_validator("numero_ats")
    @classmethod
    def validar_numero_ats(cls, v: str) -> str:
        return normalizar_numero_ats(v)


class VantagemLpForm(BaseModel):
    nome: str = Field(..., min_length=2, max_length=200)
    cpf: str = Field(..., min_length=11, max_length=18)
    cargo_funcao: str = Field(..., min_length=1, max_length=200)
    data_ultima_lp_inicio: str = Field(..., min_length=1, max_length=32)
    data_ultima_lp_fim: str = Field(..., min_length=1, max_length=32)
    numero_lp: str = Field(..., min_length=1, max_length=40)
    observacoes: str = Field(default="", max_length=2000)

    @field_validator(
        "nome", "cpf", "cargo_funcao",
        "data_ultima_lp_inicio", "data_ultima_lp_fim",
        "numero_lp", "observacoes",
        mode="before",
    )
    @classmethod
    def strip_str(cls, v):
        return "" if v is None else str(v).strip()

    @field_validator("nome")
    @classmethod
    def upper_nome(cls, v: str) -> str:
        return v.upper()

    @field_validator("cpf")
    @classmethod
    def validar_cpf(cls, v: str) -> str:
        digits = normalizar_cpf_digitos(v)
        if len(digits) != 11 or not cpf_valido(v):
            raise ValueError("CPF inválido. Informe 11 dígitos.")
        return formatar_cpf(v) or v

    @model_validator(mode="after")
    def check_periodo(self):
        from app.core.dates import parse_date
        ini = parse_date(self.data_ultima_lp_inicio)
        fim = parse_date(self.data_ultima_lp_fim)
        if not ini or not fim:
            raise ValueError("Informe o período da última LP (início e término)")
        if fim < ini:
            raise ValueError("Término da LP anterior ao início")
        return self


class ParametrosForm(BaseModel):
    ats_anos: int = Field(..., ge=1, le=50)
    lp_anos: int = Field(..., ge=1, le=50)
    limiar_alerta_dias: int = Field(90, ge=1, le=365)
