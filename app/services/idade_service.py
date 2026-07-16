"""Cálculo centralizado de idades a partir da data de nascimento.

Todas as telas e relatórios devem usar este módulo para garantir
consistência, inclusive após inclusões, alterações ou exclusões no Excel.
"""

from datetime import date

from app.core.timeutil import today_br
from typing import NamedTuple

from app.core.constants import MESES
from app.models.servidor import Servidor


class Idades(NamedTuple):
    """Par idade atual / idade no próximo aniversário / ano do próximo aniversário."""

    atual: int
    completar: int
    ano_completar: int


def _data_aniversario(ano: int, nascimento: date) -> date:
    """Monta data de aniversário no ano informado (trata 29/02)."""
    try:
        return date(ano, nascimento.month, nascimento.day)
    except ValueError:
        # 29/02 em ano não bissexto → 28/02
        return date(ano, nascimento.month, 28)


def proximo_aniversario(nascimento: date, referencia: date | None = None) -> date:
    """Retorna a data do próximo aniversário a partir da referência."""
    ref = referencia or today_br()
    candidato = _data_aniversario(ref.year, nascimento)
    if candidato < ref:
        candidato = _data_aniversario(ref.year + 1, nascimento)
    return candidato


def calcular_idade_atual(
    nascimento: date | None,
    referencia: date | None = None,
) -> int | None:
    """Idade em anos completos na data de referência."""
    if not nascimento:
        return None
    ref = referencia or today_br()
    aniversario_ja_passou = (ref.month, ref.day) >= (nascimento.month, nascimento.day)
    return ref.year - nascimento.year - (0 if aniversario_ja_passou else 1)


def calcular_idade_proximo_aniversario(
    nascimento: date | None,
    referencia: date | None = None,
) -> int | None:
    """Idade que o servidor completará no próximo aniversário."""
    if not nascimento:
        return None
    ref = referencia or today_br()
    prox = proximo_aniversario(nascimento, ref)
    return prox.year - nascimento.year


def dias_ate_proximo_aniversario(
    nascimento: date | None,
    referencia: date | None = None,
) -> int | None:
    """Quantos dias faltam até o próximo aniversário (0 se for hoje)."""
    if not nascimento:
        return None
    ref = referencia or today_br()
    return (proximo_aniversario(nascimento, ref) - ref).days


def calcular_idades(
    nascimento: date | None,
    referencia: date | None = None,
) -> Idades | None:
    """Calcula idade atual e idade no próximo aniversário."""
    if not nascimento:
        return None
    ref = referencia or today_br()
    atual = calcular_idade_atual(nascimento, ref)
    prox = proximo_aniversario(nascimento, ref)
    completar = prox.year - nascimento.year
    if atual is None:
        return None
    return Idades(atual=atual, completar=completar, ano_completar=prox.year)


def aplicar_idade_calculada(servidor: Servidor, referencia: date | None = None) -> Servidor:
    """Atualiza o campo idade do servidor com valor calculado (não usa fórmula Excel)."""
    idade = calcular_idade_atual(servidor.nascimento, referencia)
    if idade is not None:
        servidor.idade = idade
    return servidor


def servidor_para_aniversariante(
    servidor: Servidor,
    referencia: date | None = None,
) -> dict | None:
    """Monta registro de aniversariante com idades sempre recalculadas."""
    if not servidor.nascimento or not servidor.ativo:
        return None

    idades = calcular_idades(servidor.nascimento, referencia)
    if not idades:
        return None

    nasc = servidor.nascimento
    ref = referencia or today_br()
    return {
        "id_servidor": servidor.id_servidor,
        "dia": nasc.day,
        "mes": MESES[nasc.month - 1],
        "mes_num": nasc.month,
        "nome": servidor.nome,
        "cargo_funcao": servidor.cargo_funcao,
        "idade_atual": idades.atual,
        "idade_completar": idades.completar,
        "ano_completar": idades.ano_completar,
        "completar_exibicao": f"{idades.completar} em {idades.ano_completar}",
        "dias_faltam": dias_ate_proximo_aniversario(nasc, ref),
    }
