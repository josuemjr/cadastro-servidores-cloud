"""Schemas do módulo pedagógico."""

from pydantic import BaseModel, Field


class AtribuicaoPedagogicaBase(BaseModel):
    turma: str = Field(..., min_length=1)
    disciplina: str = Field(..., min_length=1)
    id_servidor: str = Field(..., min_length=1)


class AtribuicaoPedagogicaCreate(AtribuicaoPedagogicaBase):
    pass


class AtribuicaoPedagogicaUpdate(BaseModel):
    turma: str | None = None
    disciplina: str | None = None
    id_servidor: str | None = None


class AtribuicaoPedagogicaResponse(AtribuicaoPedagogicaBase):
    id: str
    professor: str
