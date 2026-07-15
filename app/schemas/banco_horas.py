"""Schemas — Banco de Horas."""

from pydantic import BaseModel, Field, field_validator

from app.core.formatters import cpf_valido, formatar_cpf, normalizar_cpf_digitos
from app.services.banco_horas_tempo import parse_horas_para_minutos


class ContaBancoHorasForm(BaseModel):
    nome: str = Field(..., min_length=2, max_length=200)
    cpf: str = Field(..., min_length=11, max_length=18)
    cargo_funcao: str = Field(default="", max_length=200)
    saldo_inicial: str = Field(..., min_length=1, max_length=40)
    data_referencia: str = Field(..., min_length=1, max_length=32)
    observacoes: str = Field(default="", max_length=2000)

    @field_validator("nome", "cpf", "cargo_funcao", "saldo_inicial", "data_referencia", "observacoes", mode="before")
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

    @field_validator("saldo_inicial")
    @classmethod
    def validar_saldo(cls, v: str) -> str:
        parse_horas_para_minutos(v)  # valida
        return v


class MovimentoBancoHorasForm(BaseModel):
    cpf: str = Field(..., min_length=11, max_length=18)
    tipo: str = Field(..., min_length=1, max_length=20)
    data: str = Field(..., min_length=1, max_length=32)
    quantidade: str = Field(..., min_length=1, max_length=40)
    motivo: str = Field(..., min_length=1, max_length=200)
    observacao: str = Field(default="", max_length=2000)

    @field_validator("cpf", "tipo", "data", "quantidade", "motivo", "observacao", mode="before")
    @classmethod
    def strip_str(cls, v):
        return "" if v is None else str(v).strip()

    @field_validator("cpf")
    @classmethod
    def validar_cpf(cls, v: str) -> str:
        digits = normalizar_cpf_digitos(v)
        if len(digits) != 11 or not cpf_valido(v):
            raise ValueError("CPF inválido. Informe 11 dígitos.")
        return formatar_cpf(v) or v

    @field_validator("tipo")
    @classmethod
    def validar_tipo(cls, v: str) -> str:
        v = v.strip().capitalize()
        if v not in ("Crédito", "Débito"):
            # aceitar credito/debito sem acento
            low = v.lower()
            if low in ("credito", "crédito"):
                return "Crédito"
            if low in ("debito", "débito"):
                return "Débito"
            raise ValueError("Tipo deve ser Crédito ou Débito")
        return v

    @field_validator("quantidade")
    @classmethod
    def validar_qtd(cls, v: str) -> str:
        minutos = parse_horas_para_minutos(v)
        if minutos <= 0:
            raise ValueError("Quantidade deve ser maior que zero")
        return v
