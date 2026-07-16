"""Serviço de aniversariantes."""

from datetime import date

from app.core.timeutil import today_br

from app.services.idade_service import servidor_para_aniversariante
from app.services.servidor_service import ServidorService, get_servidor_service

# Constantes de filtro de mês (alinhadas à URL ?mes=)
MES_TODOS = -1
MES_ATUAL = 0


class AniversarianteService:
    """Lista aniversariantes ativos com idades recalculadas."""

    def __init__(self, servidor_service: ServidorService | None = None):
        self.servidores = servidor_service or get_servidor_service()

    def listar(self, mes: int | None = MES_ATUAL, referencia: date | None = None) -> list[dict]:
        """Retorna aniversariantes ativos com idades recalculadas.

        Args:
            mes: -1 todos, 0 mês atual, 1-12 mês específico.
            referencia: data base para cálculo (padrão: hoje).
        """
        ref = referencia or today_br()
        servidores = self.servidores.list_for_aniversariantes()
        resultado: list[dict] = []

        for servidor in servidores:
            if not servidor.nascimento:
                continue

            if mes is not None and mes > 0 and servidor.nascimento.month != mes:
                continue
            if mes == MES_ATUAL and servidor.nascimento.month != ref.month:
                continue

            item = servidor_para_aniversariante(servidor, ref)
            if item:
                resultado.append(item)

        resultado.sort(key=lambda x: (x["mes_num"], x["dia"], x["nome"]))
        return resultado
