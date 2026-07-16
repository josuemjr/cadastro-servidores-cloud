"""Schemas Pydantic — regras versionadas da Contagem de Tempo."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.services.contagem_tempo_calculo import CODIGOS_DEDUCAO, LABELS_DEDUCAO

StatusRegra = Literal["rascunho", "ativa", "arquivada"]

FINALIDADES = ("liquido", "ats", "aposentadoria", "aposentadoria_especial")


class EfeitoSituacao(BaseModel):
    """Efeitos de uma situação/ausência nas finalidades da contagem."""

    desconta_liquido: bool = True
    conta_ats: bool = False
    conta_aposentadoria: bool = False
    conta_aposentadoria_especial: bool = False
    fundamento: str = ""

    def as_dict(self) -> dict[str, Any]:
        return self.model_dump()


class TipoSituacao(BaseModel):
    codigo: str
    nome: str
    ativo: bool = True
    permite_descricao: bool = False
    efeitos: EfeitoSituacao = Field(default_factory=EfeitoSituacao)

    @field_validator("codigo", mode="before")
    @classmethod
    def _codigo(cls, v: Any) -> str:
        return str(v or "").strip().upper()


class ParametrosEventual(BaseModel):
    dias_manuais: bool = True
    cats_incluidas: list[str] = Field(default_factory=lambda: ["V", "S"])


class ParametrosConversao(BaseModel):
    dias_por_ano: int = 365
    usar_calendario_nao_bissexto: bool = True


class ConfiguracaoRegra(BaseModel):
    """Configuração JSONB validada de uma versão de regra."""

    motor: str = "v2"
    fundamentacao: str = ""
    vigencia_inicio: str = ""
    vigencia_fim: str = ""
    cats_elegiveis_ats_apos: list[str] = Field(default_factory=lambda: ["A", "F", "P"])
    situacoes: list[TipoSituacao] = Field(default_factory=list)
    eventual: ParametrosEventual = Field(default_factory=ParametrosEventual)
    conversao: ParametrosConversao = Field(default_factory=ParametrosConversao)
    observacoes_homologacao: str = ""

    @field_validator("cats_elegiveis_ats_apos", mode="before")
    @classmethod
    def _cats(cls, v: Any) -> list[str]:
        if not v:
            return ["A", "F", "P"]
        return [str(x).strip().upper() for x in v if str(x).strip()]

    def as_dict(self) -> dict[str, Any]:
        return self.model_dump()

    def efeito_por_codigo(self, codigo: str) -> EfeitoSituacao:
        cod = str(codigo or "").strip().upper()
        for s in self.situacoes:
            if s.codigo == cod:
                return s.efeitos
        return EfeitoSituacao()


class RegraForm(BaseModel):
    versao: str = ""
    observacoes: str = ""
    configuracao: ConfiguracaoRegra = Field(default_factory=ConfiguracaoRegra)

    @field_validator("versao", mode="before")
    @classmethod
    def _versao(cls, v: Any) -> str:
        return str(v or "").strip()


def config_clone_v1_planilha() -> ConfiguracaoRegra:
    """
    Clona os efeitos efetivos da planilha ContagemTempo2024.
    - Todas as situações descontam do líquido.
    - FM e LS reincluem em aposentadoria (comum e especial).
    - ATS usa o líquido (sem reinclusão).
    """
    situacoes: list[TipoSituacao] = []
    for codigo in CODIGOS_DEDUCAO:
        reinclui_apos = codigo in ("FM", "LS")
        situacoes.append(
            TipoSituacao(
                codigo=codigo,
                nome=LABELS_DEDUCAO.get(codigo, codigo),
                ativo=True,
                permite_descricao=codigo.startswith("OUTROS"),
                efeitos=EfeitoSituacao(
                    desconta_liquido=True,
                    conta_ats=False,
                    conta_aposentadoria=reinclui_apos,
                    conta_aposentadoria_especial=reinclui_apos,
                    fundamento=(
                        "Reinclusão na aposentadoria conforme planilha ContagemTempo2024."
                        if reinclui_apos
                        else "Desconto no tempo líquido conforme planilha ContagemTempo2024."
                    ),
                ),
            )
        )
    return ConfiguracaoRegra(
        motor="v2",
        fundamentacao=(
            "Rascunho clonado da regra v1_excel_2024 (planilha ContagemTempo2024). "
            "Revisar e homologar antes de ativar."
        ),
        cats_elegiveis_ats_apos=["A", "F", "P"],
        situacoes=situacoes,
        eventual=ParametrosEventual(dias_manuais=True, cats_incluidas=["V", "S"]),
        conversao=ParametrosConversao(dias_por_ano=365, usar_calendario_nao_bissexto=True),
        observacoes_homologacao="Não ativar sem revisão do RH/jurídico.",
    )
