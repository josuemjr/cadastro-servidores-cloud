"""Schemas de filtros."""

from pydantic import BaseModel


class FiltroServidor(BaseModel):
    nome: str | None = None
    cargo: str | None = None
    categoria: str | None = None
    disciplina: str | None = None
    turma: str | None = None
    turno: str | None = None
    jornada: str | None = None
    sexo: str | None = None
    perfil: str | None = None
    busca: str | None = None
    apenas_ativos: bool = True


class FiltroAniversariante(BaseModel):
    mes: int | None = None  # None = todos, 0 = mês atual


class FiltroAtribuicao(BaseModel):
    professor: str | None = None
    disciplina: str | None = None
    turma: str | None = None
    turno: str | None = None
