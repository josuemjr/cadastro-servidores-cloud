"""Serviço de auditoria — persistência PostgreSQL."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from loguru import logger
from sqlalchemy import delete, func, select

from app.core.config import Settings, get_settings
from app.core.constants import OperacaoAuditoria
from app.db.models import AuditoriaRow
from app.db.session import session_scope


class AuditoriaService:
    """Registra eventos de auditoria no PostgreSQL."""

    MAX_RECORDS = 5000

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()

    def _rotate_if_needed(self) -> None:
        """Remove os mais antigos se count > MAX_RECORDS."""
        with session_scope() as session:
            total = session.scalar(select(func.count()).select_from(AuditoriaRow)) or 0
            if total <= self.MAX_RECORDS:
                return
            excesso = int(total) - self.MAX_RECORDS
            ids = session.scalars(
                select(AuditoriaRow.id).order_by(AuditoriaRow.id.asc()).limit(excesso)
            ).all()
            if ids:
                session.execute(delete(AuditoriaRow).where(AuditoriaRow.id.in_(ids)))

    def registrar(
        self,
        usuario: str,
        ip: str,
        operacao: OperacaoAuditoria | str,
        registro: str = "",
        campo: str = "",
        valor_anterior: str = "",
        valor_novo: str = "",
        detalhes: str = "",
    ) -> None:
        """Registra evento de auditoria."""
        now = datetime.now()
        with session_scope() as session:
            session.add(
                AuditoriaRow(
                    data=now.strftime("%d/%m/%Y"),
                    hora=now.strftime("%H:%M:%S"),
                    usuario=usuario,
                    ip=ip,
                    operacao=operacao.value if isinstance(operacao, OperacaoAuditoria) else operacao,
                    registro=registro,
                    campo_alterado=campo,
                    valor_anterior=str(valor_anterior) if valor_anterior is not None else "",
                    valor_novo=str(valor_novo) if valor_novo is not None else "",
                    detalhes=detalhes,
                )
            )
        self._rotate_if_needed()
        logger.info(f"Auditoria: {operacao} por {usuario} - {registro}")

    def listar(self, limite: int = 200, operacao: str | None = None) -> list[dict]:
        """Lista registros de auditoria (mais recentes primeiro)."""
        with session_scope() as session:
            stmt = select(AuditoriaRow).order_by(AuditoriaRow.id.desc())
            if operacao:
                stmt = stmt.where(AuditoriaRow.operacao == operacao)
            rows = session.scalars(stmt.limit(limite)).all()
            return [r.to_dict() for r in rows]

    def registrar_alteracoes(
        self,
        usuario: str,
        ip: str,
        registro_id: str,
        anterior: dict[str, Any],
        novo: dict[str, Any],
    ) -> None:
        """Registra cada campo alterado."""
        for campo, valor_novo in novo.items():
            valor_ant = anterior.get(campo)
            if str(valor_ant or "") != str(valor_novo or ""):
                self.registrar(
                    usuario=usuario,
                    ip=ip,
                    operacao=OperacaoAuditoria.ALTERACAO,
                    registro=registro_id,
                    campo=campo,
                    valor_anterior=valor_ant,
                    valor_novo=valor_novo,
                )
