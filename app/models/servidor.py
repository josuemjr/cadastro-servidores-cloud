"""Modelos de domínio."""

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from app.core.constants import CARGOS_DOCENTES


@dataclass
class Servidor:
    """Entidade servidor mapeada da planilha."""

    row_index: int
    id_servidor: str | None = None
    perfil: str | None = None
    nome: str = ""
    rg: str | None = None
    dig: str | None = None
    cpf: str | None = None
    nascimento: date | None = None
    idade: int | None = None
    sexo: str | None = None
    raca_cor: str | None = None
    deficiencia: str | None = None
    deficiencia_tipo: str | None = None
    deficiencia_detalhe: str | None = None
    deficiencia_multipla: str | None = None
    deficiencia_multipla_descricao: str | None = None
    escolaridade_grau: str | None = None
    escolaridade_situacao: str | None = None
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
    contato2: str | None = None
    parentesco2: str | None = None
    telefone2: str | None = None
    observacoes: str | None = None
    ativo: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}

    @property
    def is_docente(self) -> bool:
        """Docente por perfil Professor ou cargo típico de magistério (PEB, PEFM, PDI…)."""
        perfil = (self.perfil or "").strip().casefold()
        if perfil == "professor":
            return True
        cargo = (self.cargo_funcao or "").strip().upper()
        if not cargo:
            return False
        if cargo in {c.upper() for c in CARGOS_DOCENTES}:
            return True
        return cargo.startswith(("PEB", "PEFM", "PDI"))

    @property
    def is_funcionario(self) -> bool:
        return (self.perfil or "").lower() == "servidor"
