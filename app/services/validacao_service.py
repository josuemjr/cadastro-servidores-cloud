"""Serviço de validação de pendências e formulário de cadastro."""

from datetime import date, datetime

from app.core.constants import (
    FIELD_LABELS,
    PENDENCIAS_CAMPOS,
    PENDENCIAS_CAMPOS_AFASTAMENTO,
    PENDENCIAS_CAMPOS_COM_ATRIBUICAO,
    PENDENCIAS_CAMPOS_DOCENTE,
)
from app.core.formatters import celular_valido, cpf_valido, normalizar_cpf_digitos, rs_pv_valido
from app.core.strings import normalizar_texto
from app.models.servidor import Servidor
from app.services.servidor_service import ServidorService, get_servidor_service


class ValidacaoService:
    """Valida integridade dos dados do cadastro (formulário e pendências)."""

    _pendencias_cache: list[dict] | None = None
    _pendencias_cache_ts: float = 0.0
    _PENDENCIAS_TTL = 600.0

    def __init__(self, servidor_service: ServidorService | None = None):
        self.servidores = servidor_service or get_servidor_service()

    @classmethod
    def invalidar_cache_global(cls) -> None:
        cls._pendencias_cache = None
        cls._pendencias_cache_ts = 0.0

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

    def _dict_to_servidor_view(self, data: dict, *, id_servidor: str | None = None) -> Servidor:
        """Monta Servidor leve a partir do dict do formulário para regras condicionais."""
        campos = {f.name for f in Servidor.__dataclass_fields__.values()}
        kwargs = {k: data.get(k) for k in campos if k in data}
        kwargs.setdefault("row_index", 0)
        kwargs.setdefault("nome", data.get("nome") or "")
        if id_servidor:
            kwargs["id_servidor"] = id_servidor
        elif data.get("id_servidor"):
            kwargs["id_servidor"] = data.get("id_servidor")
        return Servidor(**kwargs)

    def _deve_verificar(self, srv: Servidor, campo: str) -> bool:
        """Aplica regras condicionais conforme o cadastro do servidor."""
        if campo in PENDENCIAS_CAMPOS_DOCENTE and not srv.is_docente:
            return False

        if campo in PENDENCIAS_CAMPOS_COM_ATRIBUICAO and self._sem_atribuicao(srv):
            return False

        if campo in PENDENCIAS_CAMPOS_AFASTAMENTO:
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

    def _erros_campos_obrigatorios(self, srv: Servidor) -> list[str]:
        """Mesmas regras de pendências — fonte única para formulário e relatório."""
        itens: list[str] = []
        for campo in PENDENCIAS_CAMPOS:
            if not self._deve_verificar(srv, campo):
                continue
            valor = getattr(srv, campo, None)
            if self._is_empty(valor):
                itens.append(self._descricao(campo))
        return itens

    def _erros_pedagogico(self, srv: Servidor) -> list[str]:
        """Garante disciplina/turma/turno alinhados ao módulo Pedagógico."""
        if not srv.is_docente or self._sem_atribuicao(srv):
            return []
        # Só valida o que já foi preenchido — campos vazios vão para Pendências
        if not (srv.disciplina or srv.turma or srv.turno):
            return []
        erros: list[str] = []
        from app.services.pedagogico_service import PedagogicoService

        ped = PedagogicoService()
        if srv.disciplina:
            disciplinas = {d.casefold() for d in ped.get_disciplinas()}
            if srv.disciplina.casefold() not in disciplinas:
                erros.append("Disciplina não cadastrada no Pedagógico")
        turmas = ped.get_turmas_registros() if srv.turma else []
        if srv.turma:
            nomes = [t for t in turmas if (t.get("nome") or "").casefold() == srv.turma.casefold()]
            if not nomes:
                erros.append("Turma não cadastrada no Pedagógico")
            elif len(nomes) > 1 and srv.turno:
                match = [
                    t for t in nomes
                    if (t.get("turno") or "").casefold() == (srv.turno or "").casefold()
                ]
                if not match:
                    erros.append("Turma/turno não correspondem a um registro do Pedagógico")
            elif len(nomes) > 1 and not srv.turno:
                erros.append("Informe o turno para identificar a turma no Pedagógico")
        if srv.turno:
            turnos = {t.casefold() for t in ped.get_turnos()}
            if srv.turno.casefold() not in turnos:
                erros.append("Turno inválido (use as opções do Pedagógico)")
        return erros

    def verificar_pendencias(
        self,
        apenas_docentes_disciplina: bool = False,
        servidores: list[Servidor] | None = None,
        *,
        use_cache: bool = True,
    ) -> list[dict]:
        """Retorna uma linha por servidor, com todas as pendências agregadas."""
        import time

        from_db = servidores is None
        if from_db and use_cache and self._pendencias_cache is not None:
            if (time.monotonic() - self._pendencias_cache_ts) <= self._PENDENCIAS_TTL:
                return self._pendencias_cache

        if from_db:
            servidores = self.servidores.get_all()
        resultado: list[dict] = []
        for srv in servidores or []:
            itens = self._erros_campos_obrigatorios(srv)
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
        if from_db and use_cache:
            ValidacaoService._pendencias_cache = resultado
            ValidacaoService._pendencias_cache_ts = time.monotonic()
        return resultado

    def contar_pendencias(self, servidores: list[Servidor] | None = None) -> int:
        pends = self.verificar_pendencias(servidores=servidores)
        return sum(int(p.get("total") or 0) for p in pends)

    def validar_servidor(
        self,
        data: dict,
        *,
        modo: str = "incluir",
        id_servidor: str | None = None,
    ) -> list[str]:
        """Validação para incluir/alterar: nome, formatos e unicidade de CPF.

        Campos incompletos não bloqueiam o salvamento — aparecem em Pendências.
        """
        erros: list[str] = []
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

        srv = self._dict_to_servidor_view(data, id_servidor=id_servidor)
        # Só valida consistência pedagógica dos campos já preenchidos
        erros.extend(self._erros_pedagogico(srv))

        digits = normalizar_cpf_digitos(cpf) if cpf else ""
        if digits and len(digits) == 11:
            excluir = id_servidor if modo == "alterar" else None
            if self.servidores.cpf_em_uso(digits, excluir_id=excluir):
                erros.append("CPF já cadastrado para outro servidor ativo")

        # Remove duplicatas preservando ordem
        vistos: set[str] = set()
        unicos: list[str] = []
        for e in erros:
            if e not in vistos:
                vistos.add(e)
                unicos.append(e)
        return unicos
