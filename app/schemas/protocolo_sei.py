"""Schemas Pydantic do Protocolo SEI."""

from pydantic import BaseModel, Field, field_validator


class ProtocoloSeiForm(BaseModel):
    """Payload de inclusão/alteração via formulário HTML."""

    n_registro_sei: str = Field(..., min_length=1, max_length=80)
    data: str = Field(..., min_length=1, max_length=32)
    assunto: str = Field(..., min_length=1, max_length=500)
    interessado: str = Field(..., min_length=1, max_length=300)
    destinatario: str = Field(default="", max_length=300)
    origem: str = Field(default="", max_length=300)
    observacoes: str = Field(default="", max_length=2000)
    status: str = Field(default="", max_length=80)
    conclusao: str | None = Field(default=None, max_length=32)

    @field_validator(
        "n_registro_sei", "data", "assunto", "interessado",
        "destinatario", "origem", "observacoes", "status",
        mode="before",
    )
    @classmethod
    def strip_str(cls, v):
        if v is None:
            return ""
        return str(v).strip()

    @field_validator("conclusao", mode="before")
    @classmethod
    def empty_conclusao(cls, v):
        if v is None or str(v).strip() == "":
            return None
        return str(v).strip()
