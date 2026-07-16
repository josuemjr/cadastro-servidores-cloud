"""Serviço de Prontuário Funcional — persistência PostgreSQL."""

from __future__ import annotations

import re
from datetime import datetime

from app.core.timeutil import now_br, stamp_br
from pathlib import Path
from typing import Literal

import openpyxl
from loguru import logger
from openpyxl.styles import Alignment, Font
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.core.dates import date_to_iso, parse_date
from app.core.formatters import formatar_cpf, normalizar_cpf_digitos
from app.core.ttl_cache import TtlCache
from app.db.models import ProntuarioFuncionalRow
from app.db.session import session_scope
from app.schemas.prontuario_funcional import (
    MOTIVOS,
    STATUS_CONFIRMADO,
    STATUS_OPCOES,
    STATUS_REGISTRADO,
)
from app.services.backup_service import BackupService

TipoMovimento = Literal["recebidos", "enviados"]

ABAS = ("recebidos", "enviados", "historico")
_PF_CACHE = TtlCache(600.0)

CAMPOS = (
    "nome",
    "cpf",
    "cargo_funcao",
    "unidade_escolar",
    "motivo",
    "a_partir_de",
    "observacoes",
)


class ProntuarioFuncionalService:
    """CRUD de recebimento e envio de prontuários funcionais."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.backup_service = BackupService(self.settings)

    def _default_data(self) -> dict[str, list[dict]]:
        return {"recebidos": [], "enviados": []}

    def invalidar_cache(self) -> None:
        _PF_CACHE.clear()

    def _load(self, *, use_cache: bool = True) -> dict[str, list[dict]]:
        if use_cache:
            cached = _PF_CACHE.get("all")
            if cached is not None:
                return cached
        data = self._default_data()
        with session_scope() as session:
            rows = session.scalars(select(ProntuarioFuncionalRow).order_by(ProntuarioFuncionalRow.id)).all()
            for row in rows:
                if row.tipo in data:
                    data[row.tipo].append(self._normalizar(row.to_dict()))
        if use_cache:
            _PF_CACHE.set("all", data)
        return data

    def _save(self, data: dict[str, list[dict]]) -> None:
        from sqlalchemy import delete

        with session_scope() as session:
            session.execute(delete(ProntuarioFuncionalRow))
            for tipo in ("recebidos", "enviados"):
                for item in data.get(tipo, []):
                    reg = self._normalizar(item)
                    session.add(self._dict_to_row(tipo, reg))
        self.invalidar_cache()

    def _dict_to_row(self, tipo: str, reg: dict) -> ProntuarioFuncionalRow:
        return ProntuarioFuncionalRow(
            id=reg["id"],
            tipo=tipo,
            nome=reg.get("nome") or "",
            cpf=reg.get("cpf") or None,
            cargo_funcao=reg.get("cargo_funcao"),
            unidade_escolar=reg.get("unidade_escolar"),
            motivo=reg.get("motivo"),
            a_partir_de=reg.get("a_partir_de") or "",
            observacoes=reg.get("observacoes"),
            usuario=reg.get("usuario"),
            criado_em=reg.get("criado_em"),
            atualizado_em=reg.get("atualizado_em"),
            atualizado_por=reg.get("atualizado_por"),
            status=reg.get("status") or STATUS_REGISTRADO,
            confirmado_em=reg.get("confirmado_em"),
            confirmado_por=reg.get("confirmado_por"),
        )

    def _upsert_row(self, tipo: str, reg: dict) -> None:
        with session_scope() as session:
            row = session.get(ProntuarioFuncionalRow, reg["id"])
            novo = self._dict_to_row(tipo, reg)
            if row is None:
                session.add(novo)
            else:
                for col in (
                    "tipo", "nome", "cpf", "cargo_funcao", "unidade_escolar", "motivo",
                    "a_partir_de", "observacoes", "usuario", "criado_em", "atualizado_em",
                    "atualizado_por", "status", "confirmado_em", "confirmado_por",
                ):
                    setattr(row, col, getattr(novo, col))

    def _apos_alteracao(self) -> None:
        self.invalidar_cache()
        # Na nuvem o disco é efêmero — evita I/O síncrono no request.
        if self.settings.is_cloud_runtime:
            return
        try:
            self.backup_service.criar_backup_dados()
        except Exception as exc:
            logger.warning(f"Backup após Prontuário Funcional falhou: {exc}")

    def _normalizar(self, item: dict) -> dict:
        out = dict(item)
        out["id"] = str(out.get("id") or "").strip()
        out["nome"] = str(out.get("nome") or "").strip().upper()
        cpf = out.get("cpf")
        out["cpf"] = formatar_cpf(cpf) if cpf else ""
        out["cargo_funcao"] = str(out.get("cargo_funcao") or "").strip()
        out["unidade_escolar"] = str(out.get("unidade_escolar") or "").strip()
        out["motivo"] = str(out.get("motivo") or "").strip()
        out["a_partir_de"] = date_to_iso(parse_date(out.get("a_partir_de"))) or ""
        out["observacoes"] = str(out.get("observacoes") or "").strip()
        out["usuario"] = str(out.get("usuario") or "").strip()
        out["criado_em"] = str(out.get("criado_em") or "").strip()
        out["atualizado_em"] = str(out.get("atualizado_em") or "").strip()
        status = str(out.get("status") or "").strip().lower()
        if status not in STATUS_OPCOES:
            status = STATUS_CONFIRMADO
        out["status"] = status
        out["confirmado_em"] = str(out.get("confirmado_em") or "").strip()
        out["confirmado_por"] = str(out.get("confirmado_por") or "").strip()
        out["status_label"] = (
            "Confirmado" if status == STATUS_CONFIRMADO else "Registrado"
        )
        return out

    def _next_id(self, tipo: TipoMovimento) -> str:
        prefix = "PF-RCV" if tipo == "recebidos" else "PF-ENV"
        hoje = now_br().strftime("%Y%m%d")
        base = f"{prefix}-{hoje}-"
        max_n = 0
        for lista in self._load().values():
            for item in lista:
                mid = str(item.get("id") or "")
                if mid.startswith(base):
                    try:
                        max_n = max(max_n, int(mid.rsplit("-", 1)[-1]))
                    except ValueError:
                        continue
        return f"{base}{max_n + 1:04d}"

    def contar(self) -> dict[str, int]:
        data = self._load()
        return {
            "recebidos": len(data["recebidos"]),
            "enviados": len(data["enviados"]),
            "historico": len(data["recebidos"]) + len(data["enviados"]),
        }

    def listar(
        self,
        tipo: str = "recebidos",
        *,
        q: str = "",
        motivo: str = "",
        unidade: str = "",
        data_ini: str = "",
        data_fim: str = "",
        status: str = "",
    ) -> list[dict]:
        data = self._load()
        if tipo == "historico":
            itens: list[dict] = []
            for t in ("recebidos", "enviados"):
                for item in data[t]:
                    row = dict(item)
                    row["tipo"] = t
                    row["tipo_label"] = "Recebido" if t == "recebidos" else "Enviado"
                    itens.append(row)
        elif tipo in ("recebidos", "enviados"):
            itens = [dict(x) for x in data[tipo]]
            for row in itens:
                row["tipo"] = tipo
                row["tipo_label"] = "Recebido" if tipo == "recebidos" else "Enviado"
        else:
            itens = []

        q_norm = q.strip().upper()
        q_digits = re.sub(r"\D", "", q)
        motivo_f = motivo.strip()
        unidade_f = unidade.strip().upper()
        status_f = status.strip().lower()
        d_ini = parse_date(data_ini)
        d_fim = parse_date(data_fim)

        filtrados: list[dict] = []
        for item in itens:
            if status_f == STATUS_REGISTRADO and item.get("status") != STATUS_REGISTRADO:
                continue
            if status_f == STATUS_CONFIRMADO and item.get("status") != STATUS_CONFIRMADO:
                continue
            if motivo_f and item.get("motivo") != motivo_f:
                continue
            if unidade_f and unidade_f not in (item.get("unidade_escolar") or "").upper():
                continue
            data_ref = parse_date(item.get("a_partir_de"))
            if d_ini and data_ref and data_ref < d_ini:
                continue
            if d_fim and data_ref and data_ref > d_fim:
                continue
            if q_norm or q_digits:
                nome = (item.get("nome") or "").upper()
                cpf_digits = normalizar_cpf_digitos(item.get("cpf"))
                match_nome = bool(q_norm) and q_norm in nome
                match_cpf = bool(q_digits) and q_digits in cpf_digits
                if not (match_nome or match_cpf):
                    continue
            filtrados.append(item)

        filtrados.sort(
            key=lambda x: (x.get("a_partir_de") or "", x.get("criado_em") or "", x.get("id") or ""),
            reverse=True,
        )
        return filtrados

    def get_by_id(self, tipo: TipoMovimento, id_reg: str) -> dict | None:
        with session_scope() as session:
            row = session.get(ProntuarioFuncionalRow, id_reg)
            if row is None or row.tipo != tipo:
                return None
            return self._normalizar(row.to_dict())

    def historico_por_cpf(self, cpf: str) -> list[dict]:
        digits = normalizar_cpf_digitos(cpf)
        if not digits:
            return []
        return self.listar("historico", q=digits)

    def create(self, tipo: TipoMovimento, data: dict, *, usuario: str) -> dict:
        if tipo not in ("recebidos", "enviados"):
            raise ValueError("Tipo inválido")
        if not str(data.get("nome") or "").strip():
            raise ValueError("Nome do servidor é obrigatório")
        now = now_br()
        reg = self._normalizar({
            **{k: data.get(k) for k in CAMPOS},
            "id": self._next_id(tipo),
            "usuario": usuario,
            "criado_em": now.strftime("%d/%m/%Y %H:%M:%S"),
            "atualizado_em": now.strftime("%d/%m/%Y %H:%M:%S"),
            "status": STATUS_REGISTRADO,
            "confirmado_em": "",
            "confirmado_por": "",
        })
        if reg["motivo"] and reg["motivo"] not in MOTIVOS:
            raise ValueError("Motivo inválido")
        self._upsert_row(tipo, reg)
        self._apos_alteracao()
        logger.info(f"Prontuário {tipo} incluído: {reg['id']}")
        return reg

    def update(self, tipo: TipoMovimento, id_reg: str, data: dict, *, usuario: str) -> dict:
        anterior = self.get_by_id(tipo, id_reg)
        if anterior is None:
            raise ValueError("Registro não encontrado")
        if not str(data.get("nome") or "").strip():
            raise ValueError("Nome do servidor é obrigatório")
        now = now_br()
        reg = self._normalizar({
            **anterior,
            **{k: data.get(k, anterior.get(k)) for k in CAMPOS},
            "id": id_reg,
            "usuario": anterior.get("usuario") or usuario,
            "atualizado_por": usuario,
            "criado_em": anterior.get("criado_em") or now.strftime("%d/%m/%Y %H:%M:%S"),
            "atualizado_em": now.strftime("%d/%m/%Y %H:%M:%S"),
            "status": anterior.get("status") or STATUS_REGISTRADO,
            "confirmado_em": anterior.get("confirmado_em") or "",
            "confirmado_por": anterior.get("confirmado_por") or "",
        })
        if reg["motivo"] and reg["motivo"] not in MOTIVOS:
            raise ValueError("Motivo inválido")
        self._upsert_row(tipo, reg)
        self._apos_alteracao()
        logger.info(f"Prontuário {tipo} alterado: {id_reg}")
        return reg

    def confirmar(self, tipo: TipoMovimento, id_reg: str, *, usuario: str) -> dict:
        if tipo not in ("recebidos", "enviados"):
            raise ValueError("Tipo inválido")
        anterior = self.get_by_id(tipo, id_reg)
        if anterior is None:
            raise ValueError("Registro não encontrado")
        agora = stamp_br()
        reg = self._normalizar({
            **anterior,
            "status": STATUS_CONFIRMADO,
            "confirmado_em": agora,
            "confirmado_por": usuario,
            "atualizado_em": agora,
            "atualizado_por": usuario,
        })
        self._upsert_row(tipo, reg)
        self._apos_alteracao()
        logger.info(f"Prontuário {tipo} confirmado: {id_reg}")
        return reg

    def delete(self, tipo: TipoMovimento, id_reg: str) -> bool:
        with session_scope() as session:
            row = session.get(ProntuarioFuncionalRow, id_reg)
            if row is None or row.tipo != tipo:
                return False
            session.delete(row)
        self._apos_alteracao()
        logger.info(f"Prontuário {tipo} excluído: {id_reg}")
        return True

    def exportar_excel(
        self,
        destino: Path,
        tipo: str = "historico",
        *,
        q: str = "",
        motivo: str = "",
        unidade: str = "",
        data_ini: str = "",
        data_fim: str = "",
    ) -> Path:
        itens = self.listar(
            tipo, q=q, motivo=motivo, unidade=unidade,
            data_ini=data_ini, data_fim=data_fim,
        )
        wb = openpyxl.Workbook()
        ws = wb.active
        titulo = {
            "recebidos": "Prontuários Recebidos",
            "enviados": "Prontuários Enviados",
            "historico": "Histórico Prontuário Funcional",
        }.get(tipo, "Prontuário Funcional")
        ws.title = titulo[:31]
        headers = [
            "ID", "Tipo", "Nome", "CPF", "Cargo/Função", "Unidade Escolar",
            "Motivo", "A partir de", "Status", "Confirmado em", "Confirmado por",
            "Observações", "Registrado em",
        ]
        ws.append(headers)
        for cell in ws[1]:
            cell.font = Font(bold=True)
            cell.alignment = Alignment(horizontal="center")
        for item in itens:
            ws.append([
                item.get("id"),
                item.get("tipo_label") or item.get("tipo"),
                item.get("nome"),
                item.get("cpf"),
                item.get("cargo_funcao"),
                item.get("unidade_escolar"),
                item.get("motivo"),
                item.get("a_partir_de"),
                item.get("status_label") or item.get("status"),
                item.get("confirmado_em"),
                item.get("confirmado_por"),
                item.get("observacoes"),
                item.get("criado_em"),
            ])
        destino.parent.mkdir(parents=True, exist_ok=True)
        wb.save(destino)
        wb.close()
        return destino


_svc: ProntuarioFuncionalService | None = None


def get_prontuario_funcional_service() -> ProntuarioFuncionalService:
    global _svc
    if _svc is None:
        _svc = ProntuarioFuncionalService()
    return _svc
