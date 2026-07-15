"""Serviço de validação de pendências."""

from datetime import date, datetime

from app.core.constants import (
    FIELD_LABELS,
    PENDENCIAS_CAMPOS,
    PENDENCIAS_CAMPOS_AFASTAMENTO,
    PENDENCIAS_CAMPOS_COM_ATRIBUICAO,
    PENDENCIAS_CAMPOS_DOCENTE,
)
from app.core.formatters import cpf_valido, celular_valido, rs_pv_valido
from app.core.strings import normalizar_texto
from app.models.servidor import Servidor
from app.services.servidor_service import ServidorService, get_servidor_service


class ValidacaoService:
    """Valida integridade dos dados da planilha."""

    def __init__(self, servidor_service: ServidorService | None = None):
        self.servidores = servidor_service or get_servidor_service()

    @staticmethod
    def _is_empty(value) -> bool:
        """Considera vazio None, branco, datas ausentes e literais None/null."""
        if value is None:
            return True
        if isinstance(value, (date, datetime)):
            return False
        return normalizar_texto(value) is None

    @staticmethod
    def _descricao(campo: str) -> str:
        label = FIELD_LABELS.get(campo, campo)
        return f"{label} vazio"

    @staticmethod
    def _eh_sim(valor) -> bool:
        return (normalizar_texto(valor) or "").lower() == "sim"

    @staticmethod
    def _sem_atribuicao(srv: Servidor) -> bool:
        tipo = (normalizar_texto(srv.tipo_atribuicao) or "").lower()
        if not tipo:
            return False
        return tipo in {"sem atribuição", "sem atribuicao", "sem atribuiçao"}

    def _deve_verificar(self, srv: Servidor, campo: str) -> bool:
        """Aplica regras condicionais conforme o cadastro do servidor."""
        if campo in PENDENCIAS_CAMPOS_DOCENTE and not srv.is_docente:
            return False

        if campo in PENDENCIAS_CAMPOS_COM_ATRIBUICAO and self._sem_atribuicao(srv):
            return False

        if campo in PENDENCIAS_CAMPOS_AFASTAMENTO:
            # Só exige detalhes quando o servidor está afastado (Sim)
            return self._eh_sim(srv.afastamento)

        if campo == "deficiencia_tipo":
            return self._eh_sim(srv.deficiencia)

        if campo == "deficiencia_detalhe":
            if not self._eh_sim(srv.deficiencia):
                return False
            tipo = normalizar_texto(srv.deficiencia_tipo) or ""
            return tipo in {"Auditiva", "Física", "Visual"}

        if campo == "deficiencia_multipla_descricao":
            return self._eh_sim(srv.deficiencia_multipla)

        return True

    def verificar_pendencias(
        self,
        apenas_docentes_disciplina: bool = False,
        servidores: list[Servidor] | None = None,
    ) -> list[dict]:
        """Retorna uma linha por servidor, com todas as pendências agregadas."""
        if servidores is None:
            self.servidores.invalidar_cache()
            servidores = self.servidores.get_all()
        resultado: list[dict] = []
        for srv in servidores:
            itens: list[str] = []
            for campo in PENDENCIAS_CAMPOS:
                if not self._deve_verificar(srv, campo):
                    continue
                valor = getattr(srv, campo, None)
                if self._is_empty(valor):
                    itens.append(self._descricao(campo))
            if not itens:
                continue
            resultado.append({
                "id_servidor": srv.id_servidor,
                "servidor": srv.nome,
                "pendencias": itens,
                "pendencia": "; ".join(itens),
                "total": len(itens),
                "perfil": srv.perfil,
            })
        resultado.sort(key=lambda row: (row.get("servidor") or "").casefold())
        return resultado

    def contar_pendencias(self, servidores: list[Servidor] | None = None) -> int:
        pends = self.verificar_pendencias(servidores=servidores)
        return sum(int(p.get("total") or 0) for p in pends)

    def validar_servidor(self, data: dict) -> list[str]:
        erros = []
        if not data.get("nome"):
            erros.append("Nome é obrigatório")
        cpf = data.get("cpf")
        if cpf and not cpf_valido(cpf):
            erros.append("CPF inválido (use o padrão 000.000.000-00)")
        rs_pv = data.get("rs_pv")
        if rs_pv and not rs_pv_valido(rs_pv):
            erros.append("RS/PV inválido (use o padrão 0.000.000/00)")
        celular = data.get("celular")
        if celular and not celular_valido(celular):
            erros.append("Celular inválido (use o padrão (00) 00000-0000)")
        return erros
