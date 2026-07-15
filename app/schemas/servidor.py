"""Schemas Pydantic de servidor."""

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator


class ServidorBase(BaseModel):
    perfil: str | None = None
    nome: str = Field(..., min_length=2, max_length=200)
    rg: str | None = None
    dig: str | None = None
    cpf: str | None = None
    nascimento: date | None = None
    sexo: str | None = None
    quadro: str | None = None
    cargo_funcao: str | None = None
    cat: str | None = None
    di: str | None = None
    rs_pv: str | None = None
    faixa_nivel: str | None = None
    tipo: str | None = None
    data: date | None = None
    escola_sede: str | None = None
    acumulacao: str | None = None
    jornada: str | None = None
    carga_horaria: str | None = None
    carga_suplementar: str | None = None
    noturno: str | None = None
    tipo_atribuicao: str | None = None
    disciplina: str | None = None
    turma: str | None = None
    turno: str | None = None
    afastamento: str | None = None
    funcao: str | None = None
    orgao: str | None = None
    municipio: str | None = None
    celular: str | None = None
    email_pessoal: str | None = None
    email_microsoft: str | None = None
    email_google: str | None = None
    contato: str | None = None
    parentesco: str | None = None
    telefone: str | None = None
    observacoes: str | None = None

    @field_validator("nascimento", "data", mode="before")
    @classmethod
    def parse_dates(cls, v: Any) -> date | None:
        if v is None or v == "":
            return None
        if isinstance(v, date) and not isinstance(v, datetime):
            return v
        if isinstance(v, datetime):
            return v.date()
        if isinstance(v, str):
            for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
                try:
                    return datetime.strptime(v, fmt).date()
                except ValueError:
                    continue
        return None


class ServidorCreate(ServidorBase):
    pass


class ServidorUpdate(ServidorBase):
    nome: str | None = Field(None, min_length=2, max_length=200)


class ServidorResponse(ServidorBase):
    id_servidor: str | None = None
    idade: int | None = None
    row_index: int | None = None
    ativo: bool = True

    model_config = {"from_attributes": True}


class ServidorListItem(BaseModel):
    id_servidor: str | None
    nome: str
    perfil: str | None
    cargo_funcao: str | None
    cat: str | None
    disciplina: str | None
    turma: str | None
    turno: str | None
    jornada: str | None
    sexo: str | None
    ativo: bool = True
