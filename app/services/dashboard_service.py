"""Serviço de dashboard e KPIs."""

import unicodedata
from collections import Counter
from datetime import date

from app.core.timeutil import today_br

from app.models.servidor import Servidor
from app.schemas.dashboard import DashboardData, GraficoItem, KPIs
from app.schemas.filtros import FiltroServidor
from app.services.aniversariante_service import AniversarianteService, MES_ATUAL
from app.services.servidor_service import ServidorService, get_servidor_service


def _normalizar_texto(valor: str | None) -> str:
    texto = (valor or "").strip().lower()
    texto = unicodedata.normalize("NFD", texto)
    return "".join(c for c in texto if unicodedata.category(c) != "Mn")


def _tipo_igual(tipo: str | None, *variantes: str) -> bool:
    atual = _normalizar_texto(tipo)
    return any(atual == _normalizar_texto(v) for v in variantes)



class DashboardService:
    """Calcula KPIs e dados para gráficos."""

    def __init__(self, servidor_service: ServidorService | None = None):
        self.servidores = servidor_service or get_servidor_service()
        self.aniversariantes = AniversarianteService(self.servidores)

    def filtrar(self, servidores: list[Servidor], filtro: FiltroServidor) -> list[Servidor]:
        result = servidores
        if filtro.apenas_ativos:
            result = [s for s in result if s.ativo]
        if filtro.nome:
            t = filtro.nome.upper()
            result = [s for s in result if t in (s.nome or "").upper()]
        if filtro.cargo:
            t = filtro.cargo.upper()
            result = [s for s in result if t in (s.cargo_funcao or "").upper()]
        if filtro.categoria:
            result = [s for s in result if (s.cat or "").upper() == filtro.categoria.upper()]
        if filtro.disciplina:
            result = [s for s in result if filtro.disciplina.lower() in (s.disciplina or "").lower()]
        if filtro.turma:
            result = [s for s in result if filtro.turma.lower() in (s.turma or "").lower()]
        if filtro.turno:
            result = [s for s in result if filtro.turno.lower() in (s.turno or "").lower()]
        if filtro.jornada:
            result = [s for s in result if filtro.jornada.lower() in (s.jornada or "").lower()]
        if filtro.sexo:
            result = [s for s in result if (s.sexo or "").lower() == filtro.sexo.lower()]
        if filtro.perfil:
            result = [s for s in result if (s.perfil or "").lower() == filtro.perfil.lower()]
        if filtro.busca:
            t = filtro.busca.upper()
            result = [
                s for s in result
                if t in (s.nome or "").upper()
                or t in (s.cargo_funcao or "").upper()
                or t in (s.id_servidor or "").upper()
            ]
        return result

    @staticmethod
    def _is_diretor(cargo: str | None) -> bool:
        c = (cargo or "").upper()
        return "DIRETOR" in c and "VICE" not in c

    @staticmethod
    def _is_vice_diretor(cargo: str | None) -> bool:
        c = (cargo or "").upper()
        return "VICE" in c and "DIRETOR" in c

    @staticmethod
    def _is_coordenador_cgp(cargo: str | None) -> bool:
        c = _normalizar_texto(cargo)
        if not c:
            return False
        if "cgp" in c:
            return True
        if "coord" not in c:
            return False
        return "pedag" in c or "gestao pedagog" in c or "gest pedag" in c

    def get_dashboard(self) -> DashboardData:
        servidores = self.servidores.list_for_dashboard()
        return self.build_dashboard(servidores)

    def build_dashboard(self, servidores: list[Servidor]) -> DashboardData:
        mes_atual = today_br().month
        kpis = KPIs(
            total_servidores=len(servidores),
            total_funcionarios=sum(1 for s in servidores if s.is_funcionario),
            total_docentes=sum(1 for s in servidores if s.is_docente),
            total_masculino=sum(1 for s in servidores if (s.sexo or "").lower() == "masculino"),
            total_feminino=sum(1 for s in servidores if (s.sexo or "").lower() == "feminino"),
            total_efetivos=sum(1 for s in servidores if _tipo_igual(s.tipo, "nomeação", "nomeacao")),
            total_admitidos=sum(1 for s in servidores if _tipo_igual(s.tipo, "admissão", "admissao")),
            total_contratados=sum(1 for s in servidores if _tipo_igual(s.tipo, "contrato")),
            total_diretores=sum(1 for s in servidores if self._is_diretor(s.cargo_funcao)),
            total_vice_diretores=sum(1 for s in servidores if self._is_vice_diretor(s.cargo_funcao)),
            total_coordenadores_cgp=sum(1 for s in servidores if self._is_coordenador_cgp(s.cargo_funcao)),
            total_gerentes=sum(1 for s in servidores if "GERENTE" in (s.cargo_funcao or "").upper()),
            total_aoe=sum(1 for s in servidores if "AGENTE DE ORG" in (s.cargo_funcao or "").upper()),
            total_aniversariantes_mes=sum(
                1 for s in servidores
                if s.nascimento and s.nascimento.month == mes_atual
            ),
        )
        return DashboardData(
            kpis=kpis,
            por_sexo=self._contar(servidores, lambda s: s.sexo or "N/I"),
            por_categoria=self._contar(servidores, lambda s: s.cat or "N/I"),
            por_raca_cor=self._contar(servidores, lambda s: s.raca_cor or "N/I"),
            por_escolaridade=self._contar(servidores, lambda s: s.escolaridade_grau or "N/I"),
            por_deficiencia=self._contar(servidores, self._label_deficiencia),
            por_turno=self._contar(servidores, lambda s: s.turno or "N/I"),
        )

    @staticmethod
    def _label_deficiencia(srv: Servidor) -> str:
        defic = (srv.deficiencia or "").strip()
        if defic.lower() == "sim":
            tipo = (srv.deficiencia_tipo or "").strip()
            return tipo if tipo else "Sim (sem tipo)"
        if defic:
            return defic
        return "N/I"

    @staticmethod
    def _contar(servidores: list[Servidor], key_fn) -> list[GraficoItem]:
        counter = Counter(key_fn(s) for s in servidores)
        items = sorted(counter.items(), key=lambda x: -x[1])[:15]
        return [GraficoItem(label=k, value=v) for k, v in items]

    def get_aniversariantes(self, mes: int | None = MES_ATUAL) -> list[dict]:
        """Delega ao serviço dedicado (dados sempre frescos do Excel)."""
        return self.aniversariantes.listar(mes)
