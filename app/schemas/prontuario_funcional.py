"""Schemas Pydantic do Prontuário Funcional."""

from pydantic import BaseModel, Field, field_validator

from app.core.formatters import cpf_valido, formatar_cpf, normalizar_cpf_digitos

MOTIVOS = (
    "Transferência de sede",
    "Remoção",
    "Admissão",
    "Contratação",
    "Nomeação",
)
STATUS_REGISTRADO = "registrado"
STATUS_CONFIRMADO = "confirmado"
STATUS_OPCOES = (STATUS_REGISTRADO, STATUS_CONFIRMADO)


class ProntuarioFuncionalForm(BaseModel):
    """Payload de inclusão/alteração via formulário HTML. Só o nome é obrigatório."""

    nome: str = Field(..., min_length=2, max_length=200)
    cpf: str = Field(default="", max_length=18)
    cargo_funcao: str = Field(default="", max_length=200)
    unidade_escolar: str = Field(default="", max_length=300)
    motivo: str = Field(default="", max_length=80)
    a_partir_de: str = Field(default="", max_length=32)
    observacoes: str = Field(default="", max_length=2000)

    @field_validator(
        "nome", "cpf", "cargo_funcao", "unidade_escolar",
        "motivo", "a_partir_de", "observacoes",
        mode="before",
    )
    @classmethod
    def strip_str(cls, v):
        if v is None:
            return ""
        return str(v).strip()

    @field_validator("nome")
    @classmethod
    def upper_nome(cls, v: str) -> str:
        return v.upper()

    @field_validator("cpf")
    @classmethod
    def validar_cpf(cls, v: str) -> str:
        if not v:
            return ""
        digits = normalizar_cpf_digitos(v)
        if len(digits) != 11 or not cpf_valido(v):
            raise ValueError("CPF inválido. Informe 11 dígitos.")
        return formatar_cpf(v) or v

    @field_validator("motivo")
    @classmethod
    def validar_motivo(cls, v: str) -> str:
        if not v:
            return ""
        if v not in MOTIVOS:
            raise ValueError(
                "Motivo inválido. Use Transferência de sede, Remoção, "
                "Admissão, Contratação ou Nomeação."
            )
        return v
