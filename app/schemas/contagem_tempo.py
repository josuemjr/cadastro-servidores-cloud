"""Schemas Pydantic — Contagem de Tempo."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.core.formatters import normalizar_cpf_digitos
from app.services.contagem_tempo_calculo import CODIGOS_DEDUCAO


class DeducoesForm(BaseModel):
    FM: int = 0
    J: int = 0
    LF: int = 0
    LS: int = 0
    I: int = 0
    LSV: int = 0
    IE: int = 0
    OUTROS_1: int = 0
    OUTROS_2: int = 0
    CONC: int = 0

    @field_validator("*", mode="before")
    @classmethod
    def _nao_negativo(cls, v: Any) -> int:
        if v is None or v == "":
            return 0
        try:
            return max(0, int(v))
        except (TypeError, ValueError):
            return 0

    def as_dict(self) -> dict[str, int]:
        return {c: int(getattr(self, c)) for c in CODIGOS_DEDUCAO}


class PeriodoForm(BaseModel):
    origem: str = "comum"
    cargo_funcao: str = ""
    unidade_escolar: str = ""
    cat: str = ""
    quadro: str = ""
    campo: str = ""
    inicio: str = ""
    fim: str = ""
    dias_informados: int | None = None
    deducoes: DeducoesForm = Field(default_factory=DeducoesForm)
    outros_1_desc: str = ""
    outros_2_desc: str = ""
    observacao: str = ""

    @field_validator("origem", mode="before")
    @classmethod
    def _origem(cls, v: Any) -> str:
        s = str(v or "comum").strip().lower()
        return "eventual" if s == "eventual" else "comum"

    @field_validator("cat", "quadro", "campo", mode="before")
    @classmethod
    def _strip_upper(cls, v: Any) -> str:
        return str(v or "").strip().upper()

    @field_validator("dias_informados", mode="before")
    @classmethod
    def _dias_ev(cls, v: Any) -> int | None:
        if v is None or v == "":
            return None
        try:
            return max(0, int(v))
        except (TypeError, ValueError):
            return None

    def as_dict(self) -> dict[str, Any]:
        return {
            "origem": self.origem,
            "cargo_funcao": (self.cargo_funcao or "").strip(),
            "unidade_escolar": (self.unidade_escolar or "").strip(),
            "cat": self.cat,
            "quadro": self.quadro,
            "campo": self.campo,
            "inicio": (self.inicio or "").strip(),
            "fim": (self.fim or "").strip(),
            "dias_informados": self.dias_informados,
            "deducoes": self.deducoes.as_dict(),
            "outros_1_desc": (self.outros_1_desc or "").strip(),
            "outros_2_desc": (self.outros_2_desc or "").strip(),
            "observacao": (self.observacao or "").strip(),
        }


class FichaContagemForm(BaseModel):
    id_servidor: str = ""
    nome: str = ""
    cpf: str = ""
    cargo_funcao: str = ""
    cat: str = ""
    quadro: str = ""
    nascimento: str = ""
    unidade_atual: str = ""
    observacoes: str = ""
    periodos: list[PeriodoForm] = Field(default_factory=list)

    @field_validator("cpf", mode="before")
    @classmethod
    def _cpf(cls, v: Any) -> str:
        dig = normalizar_cpf_digitos(str(v or ""))
        return dig or str(v or "").strip()

    @field_validator("cat", "quadro", mode="before")
    @classmethod
    def _upper(cls, v: Any) -> str:
        return str(v or "").strip().upper()

    def as_dict(self) -> dict[str, Any]:
        return {
            "id_servidor": (self.id_servidor or "").strip(),
            "nome": (self.nome or "").strip(),
            "cpf": self.cpf,
            "cargo_funcao": (self.cargo_funcao or "").strip(),
            "cat": self.cat,
            "quadro": self.quadro,
            "nascimento": (self.nascimento or "").strip(),
            "unidade_atual": (self.unidade_atual or "").strip(),
            "observacoes": (self.observacoes or "").strip(),
            "periodos": [p.as_dict() for p in self.periodos],
        }


CATALOGOS_PADRAO = {
    "cargo_funcao": [
        "AG ORG ESCOLAR",
        "AG SERV ESCOLAR",
        "ASSIST ADM ESCOLAR",
        "ASSIST DIR ESCOLA",
        "COORD PEDAGÓGICO",
        "DIR DE ESCOLA",
        "DIR REG DE ENSINO",
        "ESTAGIÁRIO",
        "INSP DE ALUNOS",
        "PEB-I / PROF I",
        "PEB-II / PROF II",
        "PROF ENS. FUND. E MÉDIO",
        "SEC DE ESCOLA",
        "SUP DE ENSINO",
    ],
    "cat": ["A", "F", "L", "O", "P", "S", "V"],
    "quadro": ["QAE", "QM", "QSE"],
    "campo": ["AULA", "CLASSE"],
}
