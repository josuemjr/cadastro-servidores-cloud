"""Serviço de regras versionadas da Contagem de Tempo."""

from __future__ import annotations

from copy import deepcopy
from typing import Any
from uuid import uuid4

from loguru import logger
from sqlalchemy import select, update

from app.core.config import Settings, get_settings
from app.core.timeutil import stamp_br
from app.db.models import ContagemRegra
from app.db.session import session_scope
from app.schemas.contagem_regras import ConfiguracaoRegra, RegraForm, config_clone_v1_planilha
from app.services.backup_service import BackupService

STATUS_RASCUNHO = "rascunho"
STATUS_ATIVA = "ativa"
STATUS_ARQUIVADA = "arquivada"
VERSAO_RASCUNHO_SEED = "v2_rascunho_2026"

_svc: ContagemRegrasService | None = None


class ContagemRegrasService:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.backup_service = BackupService(self.settings)
        self._seeded = False

    def ensure_seed(self) -> None:
        if self._seeded:
            return
        with session_scope() as session:
            existe = session.scalars(select(ContagemRegra).limit(1)).first()
            if existe is None:
                cfg = config_clone_v1_planilha()
                session.add(
                    ContagemRegra(
                        id=f"CR-{uuid4().hex[:10].upper()}",
                        versao=VERSAO_RASCUNHO_SEED,
                        status=STATUS_RASCUNHO,
                        configuracao=cfg.as_dict(),
                        criado_por="sistema",
                        criado_em=stamp_br(),
                        atualizado_em=stamp_br(),
                        observacoes="Seed automático — clone da planilha v1_excel_2024 (não ativo).",
                    )
                )
                logger.info("Seed Contagem: rascunho {} criado", VERSAO_RASCUNHO_SEED)
        self._seeded = True

    def _apos(self) -> None:
        try:
            self.backup_service.criar_backup_dados()
        except Exception as exc:
            logger.warning(f"Backup Contagem regras: {exc}")

    def listar(self) -> list[dict[str, Any]]:
        self.ensure_seed()
        with session_scope() as session:
            rows = session.scalars(
                select(ContagemRegra).order_by(
                    ContagemRegra.status.asc(),
                    ContagemRegra.versao.desc(),
                )
            ).all()
            return [r.to_dict() for r in rows]

    def get(self, regra_id: str) -> dict[str, Any] | None:
        self.ensure_seed()
        with session_scope() as session:
            row = session.get(ContagemRegra, regra_id)
            return row.to_dict() if row else None

    def get_por_versao(self, versao: str) -> dict[str, Any] | None:
        self.ensure_seed()
        with session_scope() as session:
            row = session.scalars(
                select(ContagemRegra).where(ContagemRegra.versao == versao)
            ).first()
            return row.to_dict() if row else None

    def get_ativa(self) -> dict[str, Any] | None:
        self.ensure_seed()
        with session_scope() as session:
            row = session.scalars(
                select(ContagemRegra).where(ContagemRegra.status == STATUS_ATIVA)
            ).first()
            return row.to_dict() if row else None

    def snapshot_ativa_ou_v1(self) -> dict[str, Any]:
        """
        Retorna snapshot para cálculo:
        - se houver regra ativa v2 → usa ela
        - senão → motor v1 embutido (sem regra_id)
        """
        ativa = self.get_ativa()
        if ativa and (ativa.get("configuracao") or {}).get("motor") == "v2":
            return {
                "regra_id": ativa["id"],
                "versao_regra": ativa["versao"],
                "motor": "v2",
                "configuracao": deepcopy(ativa.get("configuracao") or {}),
            }
        return {
            "regra_id": None,
            "versao_regra": "v1_excel_2024",
            "motor": "v1",
            "configuracao": None,
        }

    def criar_rascunho(
        self,
        *,
        versao: str,
        base_id: str | None = None,
        usuario: str = "",
        observacoes: str = "",
    ) -> dict[str, Any]:
        self.ensure_seed()
        versao = (versao or "").strip()
        if not versao:
            raise ValueError("Informe o código da versão")
        if self.get_por_versao(versao):
            raise ValueError(f"Já existe regra com versão {versao}")

        if base_id:
            base = self.get(base_id)
            if not base:
                raise ValueError("Regra base não encontrada")
            cfg = ConfiguracaoRegra.model_validate(base.get("configuracao") or {})
        else:
            cfg = config_clone_v1_planilha()

        rid = f"CR-{uuid4().hex[:10].upper()}"
        with session_scope() as session:
            session.add(
                ContagemRegra(
                    id=rid,
                    versao=versao,
                    status=STATUS_RASCUNHO,
                    configuracao=cfg.as_dict(),
                    criado_por=usuario or None,
                    atualizado_por=usuario or None,
                    criado_em=stamp_br(),
                    atualizado_em=stamp_br(),
                    observacoes=observacoes or "",
                )
            )
        self._apos()
        return self.get(rid) or {}

    def salvar_rascunho(self, regra_id: str, form: RegraForm | dict, *, usuario: str = "") -> dict[str, Any]:
        self.ensure_seed()
        if isinstance(form, dict):
            form = RegraForm.model_validate(form)
        cfg = ConfiguracaoRegra.model_validate(form.configuracao.model_dump())
        with session_scope() as session:
            row = session.get(ContagemRegra, regra_id)
            if row is None:
                raise ValueError("Regra não encontrada")
            if row.status != STATUS_RASCUNHO:
                raise ValueError("Somente rascunhos podem ser editados")
            nova_versao = (form.versao or row.versao).strip()
            if nova_versao != row.versao:
                outro = session.scalars(
                    select(ContagemRegra).where(ContagemRegra.versao == nova_versao)
                ).first()
                if outro and outro.id != regra_id:
                    raise ValueError(f"Já existe regra com versão {nova_versao}")
                row.versao = nova_versao
            row.configuracao = cfg.as_dict()
            row.observacoes = form.observacoes or row.observacoes or ""
            row.atualizado_por = usuario or None
            row.atualizado_em = stamp_br()
        self._apos()
        return self.get(regra_id) or {}

    def ativar(self, regra_id: str, *, usuario: str = "") -> dict[str, Any]:
        self.ensure_seed()
        with session_scope() as session:
            row = session.get(ContagemRegra, regra_id)
            if row is None:
                raise ValueError("Regra não encontrada")
            if row.status == STATUS_ARQUIVADA:
                raise ValueError("Regra arquivada não pode ser ativada")
            # valida config
            ConfiguracaoRegra.model_validate(row.configuracao or {})
            agora = stamp_br()
            session.execute(
                update(ContagemRegra)
                .where(ContagemRegra.status == STATUS_ATIVA)
                .values(status=STATUS_ARQUIVADA, atualizado_em=agora, atualizado_por=usuario or None)
            )
            row.status = STATUS_ATIVA
            row.ativado_por = usuario or None
            row.ativado_em = agora
            row.atualizado_por = usuario or None
            row.atualizado_em = agora
        self._apos()
        return self.get(regra_id) or {}

    def arquivar(self, regra_id: str, *, usuario: str = "") -> dict[str, Any]:
        self.ensure_seed()
        with session_scope() as session:
            row = session.get(ContagemRegra, regra_id)
            if row is None:
                raise ValueError("Regra não encontrada")
            if row.status == STATUS_ATIVA:
                raise ValueError("Desative ativando outra regra antes de arquivar a vigente")
            row.status = STATUS_ARQUIVADA
            row.atualizado_por = usuario or None
            row.atualizado_em = stamp_br()
        self._apos()
        return self.get(regra_id) or {}


def get_contagem_regras_service() -> ContagemRegrasService:
    global _svc
    if _svc is None:
        _svc = ContagemRegrasService()
    return _svc
