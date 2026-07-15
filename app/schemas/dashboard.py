"""Schemas de dashboard."""

from pydantic import BaseModel


class KPIs(BaseModel):
    total_servidores: int = 0
    total_funcionarios: int = 0
    total_docentes: int = 0
    total_masculino: int = 0
    total_feminino: int = 0
    total_efetivos: int = 0
    total_admitidos: int = 0
    total_contratados: int = 0
    total_diretores: int = 0
    total_vice_diretores: int = 0
    total_coordenadores_cgp: int = 0
    total_gerentes: int = 0
    total_aoe: int = 0
    total_aniversariantes_mes: int = 0


class GraficoItem(BaseModel):
    label: str
    value: int


class DashboardData(BaseModel):
    kpis: KPIs
    por_sexo: list[GraficoItem]
    por_categoria: list[GraficoItem]
    por_raca_cor: list[GraficoItem]
    por_escolaridade: list[GraficoItem]
    por_deficiencia: list[GraficoItem]
    por_turno: list[GraficoItem]
