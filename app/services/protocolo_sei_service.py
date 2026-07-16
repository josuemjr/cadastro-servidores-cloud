"""Serviço de Protocolo SEI — persistência PostgreSQL."""

from __future__ import annotations

import re
import shutil
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

import openpyxl
from loguru import logger
from sqlalchemy import delete, select

from app.core.config import Settings, get_settings
from app.core.dates import date_to_iso, parse_date
from app.core.timeutil import now_br, today_br
from app.core.ttl_cache import TtlCache
from app.db.models import ProtocoloSeiRow
from app.db.session import session_scope
from app.services.backup_service import BackupService

_SEI_CACHE = TtlCache(300.0)

TipoProtocolo = Literal["enviados", "recebidos"]

SHEET_ENVIADOS = "SEI - ENVIADOS"
SHEET_RECEBIDOS = "SEI - RECEBIDOS"

STATUS_OPCOES = ("Concluído", "Devolvido", "Em andamento", "Pendente")

STATUS_ICONE = {
    "Concluído": "✅",
    "Em andamento": "⏳",
    "Pendente": "⚠️",
    "Devolvido": "↩️",
}

STATUS_BADGE_CLASS = {
    "Concluído": "sei-status-concluido",
    "Em andamento": "sei-status-andamento",
    "Pendente": "sei-status-pendente",
    "Devolvido": "sei-status-devolvido",
}

ABAS_ATIVAS = ("enviados", "recebidos")
ABAS_TODAS = ("enviados", "recebidos", "concluidos")

CAMPOS_COMUNS = (
    "n_registro_sei",
    "data",
    "assunto",
    "interessado",
    "observacoes",
    "status",
    "conclusao",
)

CAMPO_EXTRA = {
    "enviados": "destinatario",
    "recebidos": "origem",
}


class ProtocoloSeiService:
    """CRUD de protocolos SEI enviados e recebidos."""

    def __init__(self, settings: Settings | None = None, *, seed: bool = False):
        self.settings = settings or get_settings()
        self.backup_service = BackupService(self.settings)
        self._seeded = False
        if seed:
            self.ensure_seed()

    def _default_data(self) -> dict[str, list[dict]]:
        return {"enviados": [], "recebidos": []}

    def ensure_seed(self) -> None:
        """Importa Excel SEI na primeira execução se a tabela estiver vazia."""
        if self._seeded:
            return
        with session_scope() as session:
            existe = session.scalar(select(ProtocoloSeiRow.id).limit(1))
            if existe is not None:
                self._seeded = True
                return
        if self.settings.protocolo_sei_excel_path.exists():
            try:
                data = self._ler_excel(self.settings.protocolo_sei_excel_path)
                self._save(data)
                logger.info(
                    f"Protocolo SEI importado do Excel: "
                    f"{len(data['enviados'])} enviados, {len(data['recebidos'])} recebidos"
                )
            except Exception as exc:
                logger.warning(f"Falha ao importar Protocolo SEI do Excel: {exc}")
        self._seeded = True

    def invalidar_cache(self) -> None:
        _SEI_CACHE.clear()

    def _load(self, *, use_cache: bool = True) -> dict[str, list[dict]]:
        self.ensure_seed()
        if use_cache:
            cached = _SEI_CACHE.get("all")
            if cached is not None:
                return cached

        data = self._default_data()
        with session_scope() as session:
            rows = session.scalars(
                select(ProtocoloSeiRow)
                .where(ProtocoloSeiRow.ativo.is_(True))
                .order_by(ProtocoloSeiRow.id)
            ).all()
            for row in rows:
                if row.tipo in data:
                    data[row.tipo].append(self._normalizar_registro(row.tipo, row.to_dict()))
        if use_cache:
            _SEI_CACHE.set("all", data)
        return data

    def _save(self, data: dict[str, list[dict]]) -> None:
        with session_scope() as session:
            session.execute(delete(ProtocoloSeiRow))
            for tipo in ("enviados", "recebidos"):
                for item in data.get(tipo, []):
                    reg = self._normalizar_registro(tipo, item)
                    session.add(self._dict_to_row(tipo, reg))
        self.invalidar_cache()

    def _dict_to_row(self, tipo: str, reg: dict) -> ProtocoloSeiRow:
        return ProtocoloSeiRow(
            id=reg["id"],
            tipo=tipo,
            n_registro_sei=reg.get("n_registro_sei") or "",
            data=parse_date(reg.get("data")),
            assunto=reg.get("assunto"),
            interessado=reg.get("interessado"),
            destinatario=reg.get("destinatario") if tipo == "enviados" else None,
            origem=reg.get("origem") if tipo == "recebidos" else None,
            observacoes=reg.get("observacoes"),
            status=reg.get("status") or "Pendente",
            conclusao=parse_date(reg.get("conclusao")),
            ativo=bool(reg.get("ativo", True)),
        )

    def _apos_alteracao(self) -> None:
        self.invalidar_cache()
        self.backup_service.criar_backup_dados()
        self.backup_service.marcar_sei_pendente()
        self._tentar_backup_excel_throttled()

    def _tentar_backup_excel_throttled(self, *, forcar_diario: bool = False) -> Path | None:
        from datetime import timedelta

        max_age = self.backup_service.EXCEL_THROTTLE_HOURS
        pendente = self.backup_service.sei_esta_pendente()
        ultimo = self.backup_service.ultimo_backup_sei_em()
        agora = now_br()
        precisa = False
        if ultimo is None:
            precisa = True
        elif forcar_diario and ultimo.date() < agora.date():
            precisa = True
        elif pendente and (agora - ultimo) >= timedelta(hours=max_age):
            precisa = True
        if not precisa:
            return None
        try:
            self.settings.backups_dir.mkdir(parents=True, exist_ok=True)
            timestamp = agora.strftime("%Y%m%d_%H%M%S")
            dest = self.settings.backups_dir / f"protocolo_sei_{timestamp}.xlsx"
            self.exportar_excel(dest)
            meta = self.backup_service._load_meta()
            meta["sei_pendente"] = False
            meta["ultimo_sei_em"] = agora.isoformat(timespec="seconds")
            self.backup_service._save_meta(meta)
            self.backup_service._limpar_antigos(prefix="protocolo_sei_")
            return dest
        except Exception as exc:
            logger.warning(f"Falha no backup Excel Protocolo SEI (CRUD segue): {exc}")
            return None

    @staticmethod
    def _normalizar_registro(tipo: str, raw: dict) -> dict:
        extra = CAMPO_EXTRA[tipo]
        reg = {
            "id": str(raw.get("id") or "").strip(),
            "n_registro_sei": str(raw.get("n_registro_sei") or "").strip(),
            "data": date_to_iso(parse_date(raw.get("data"))),
            "assunto": str(raw.get("assunto") or "").strip(),
            "interessado": str(raw.get("interessado") or "").strip(),
            extra: str(raw.get(extra) or "").strip(),
            "observacoes": str(raw.get("observacoes") or "").strip(),
            "status": str(raw.get("status") or "").strip() or "Em andamento",
            "conclusao": date_to_iso(parse_date(raw.get("conclusao"))),
        }
        if reg["status"] not in STATUS_OPCOES:
            reg["status"] = "Em andamento"
        return reg

    def listar(self, tipo: str, *, q: str = "") -> list[dict]:
        if tipo == "concluidos":
            itens: list[dict] = []
            for origem in ABAS_ATIVAS:
                for item in self._load().get(origem, []):
                    if item.get("status") == "Concluído":
                        d = dict(item)
                        d["tipo"] = origem
                        itens.append(d)
        elif tipo in ABAS_ATIVAS:
            itens = [
                dict(item, tipo=tipo)
                for item in self._load().get(tipo, [])
                if item.get("status") != "Concluído"
            ]
        else:
            itens = []

        itens.sort(
            key=lambda x: (x.get("conclusao") or x.get("data") or "", x.get("id") or ""),
            reverse=True,
        )
        termo = (q or "").strip().lower()
        if not termo:
            return itens
        out = []
        for item in itens:
            origem = item.get("tipo") or tipo
            extra = CAMPO_EXTRA.get(origem, "destinatario")
            blob = " ".join(
                str(item.get(k) or "")
                for k in ("id", "n_registro_sei", "assunto", "interessado",
                          extra, "observacoes", "status")
            ).lower()
            if termo in blob:
                out.append(item)
        return out

    def contar_abas(self) -> dict[str, int]:
        data = self._load()
        enviados = sum(1 for i in data.get("enviados", []) if i.get("status") != "Concluído")
        recebidos = sum(1 for i in data.get("recebidos", []) if i.get("status") != "Concluído")
        concluidos = sum(
            1
            for origem in ABAS_ATIVAS
            for i in data.get(origem, [])
            if i.get("status") == "Concluído"
        )
        return {"enviados": enviados, "recebidos": recebidos, "concluidos": concluidos}

    def localizar(self, id_protocolo: str) -> tuple[str, dict] | None:
        for tipo in ABAS_ATIVAS:
            item = self.get_by_id(tipo, id_protocolo)
            if item:
                return tipo, item
        return None

    def get_by_id(self, tipo: TipoProtocolo, id_protocolo: str) -> dict | None:
        with session_scope() as session:
            row = session.get(ProtocoloSeiRow, id_protocolo)
            if row is None or row.tipo != tipo:
                return None
            return self._normalizar_registro(tipo, row.to_dict())

    def _next_id_enviado(self, data_ref: date | None) -> str:
        d = data_ref or today_br()
        prefix = f"SEI-{d.strftime('%d%m%Y')}-"
        max_n = 0
        for item in self._load().get("enviados", []):
            mid = str(item.get("id") or "")
            if mid.startswith(prefix):
                m = re.search(r"-(\d+)$", mid)
                if m:
                    max_n = max(max_n, int(m.group(1)))
        return f"{prefix}{max_n + 1:04d}"

    def _next_id_recebido(self) -> str:
        max_n = 0
        for item in self._load().get("recebidos", []):
            mid = str(item.get("id") or "").strip()
            if mid.isdigit():
                max_n = max(max_n, int(mid))
        return str(max_n + 1)

    def _validar(self, tipo: TipoProtocolo, data: dict) -> dict:
        reg = self._normalizar_registro(tipo, data)
        if not reg["n_registro_sei"]:
            raise ValueError("Informe o Nº Registro SEI")
        if not reg["interessado"]:
            raise ValueError("Informe o interessado")
        if not reg["assunto"]:
            raise ValueError("Informe o assunto")
        if not reg["data"]:
            raise ValueError("Informe a data")
        if reg["conclusao"]:
            reg["status"] = "Concluído"
        else:
            status_raw = str(data.get("status") or "").strip()
            if not status_raw:
                raise ValueError("Selecione o status")
            if status_raw not in STATUS_OPCOES:
                raise ValueError("Status inválido")
            reg["status"] = status_raw
        return reg

    def create(self, tipo: TipoProtocolo, data: dict) -> dict:
        reg = self._validar(tipo, data)
        if tipo == "enviados":
            reg["id"] = data.get("id") or self._next_id_enviado(parse_date(reg["data"]))
        else:
            reg["id"] = str(data.get("id") or self._next_id_recebido())
        with session_scope() as session:
            if session.get(ProtocoloSeiRow, reg["id"]) is not None:
                raise ValueError(f"ID já existe: {reg['id']}")
            session.add(self._dict_to_row(tipo, reg))
        self._apos_alteracao()
        logger.info(f"Protocolo SEI {tipo} criado: {reg['id']}")
        return reg

    def update(self, tipo: TipoProtocolo, id_protocolo: str, data: dict) -> dict:
        with session_scope() as session:
            row = session.get(ProtocoloSeiRow, id_protocolo)
            if row is None or row.tipo != tipo:
                raise ValueError(f"Protocolo não encontrado: {id_protocolo}")
            atual = self._normalizar_registro(tipo, row.to_dict())
            reg = self._validar(tipo, {**atual, **data, "id": id_protocolo})
            reg["id"] = id_protocolo
            novo = self._dict_to_row(tipo, reg)
            row.n_registro_sei = novo.n_registro_sei
            row.data = novo.data
            row.assunto = novo.assunto
            row.interessado = novo.interessado
            row.destinatario = novo.destinatario
            row.origem = novo.origem
            row.observacoes = novo.observacoes
            row.status = novo.status
            row.conclusao = novo.conclusao
        self._apos_alteracao()
        logger.info(f"Protocolo SEI {tipo} alterado: {id_protocolo}")
        return reg

    def delete(self, tipo: TipoProtocolo, id_protocolo: str) -> bool:
        with session_scope() as session:
            row = session.get(ProtocoloSeiRow, id_protocolo)
            if row is None or row.tipo != tipo or not row.ativo:
                return False
            row.ativo = False
        self._apos_alteracao()
        logger.info(f"Protocolo SEI {tipo} excluído (lógico): {id_protocolo}")
        return True

    def restaurar(self, tipo: TipoProtocolo, id_protocolo: str) -> bool:
        with session_scope() as session:
            row = session.get(ProtocoloSeiRow, id_protocolo)
            if row is None or row.tipo != tipo or row.ativo:
                return False
            row.ativo = True
        self._apos_alteracao()
        logger.info(f"Protocolo SEI {tipo} restaurado: {id_protocolo}")
        return True

    def limpar_tudo(self) -> dict[str, int]:
        raw = self._load()
        totais = {
            "enviados": len(raw.get("enviados", [])),
            "recebidos": len(raw.get("recebidos", [])),
        }
        if totais["enviados"] or totais["recebidos"]:
            self.backup_service.criar_backup_dados()
        with session_scope() as session:
            rows = session.scalars(
                select(ProtocoloSeiRow).where(ProtocoloSeiRow.ativo.is_(True))
            ).all()
            for row in rows:
                row.ativo = False
        self._apos_alteracao()
        logger.info(
            f"Protocolo SEI limpo (lógico): {totais['enviados']} enviados, "
            f"{totais['recebidos']} recebidos removidos"
        )
        return totais

    def importar_do_excel(self, caminho: Path | None = None) -> dict[str, int]:
        path = caminho or self.settings.protocolo_sei_excel_path
        if not path.exists():
            raise FileNotFoundError(f"Arquivo Excel não encontrado: {path}")
        data = self._ler_excel(path)
        self.backup_service.criar_backup_dados()
        self._save(data)
        self._apos_alteracao()
        return {"enviados": len(data["enviados"]), "recebidos": len(data["recebidos"])}

    def _ler_excel(self, path: Path) -> dict[str, list[dict]]:
        wb = openpyxl.load_workbook(path, data_only=True)
        try:
            enviados = self._ler_aba(wb, SHEET_ENVIADOS, "enviados")
            recebidos = self._ler_aba(wb, SHEET_RECEBIDOS, "recebidos")
        finally:
            wb.close()
        return {"enviados": enviados, "recebidos": recebidos}

    def _ler_aba(self, wb: openpyxl.Workbook, sheet_name: str, tipo: str) -> list[dict]:
        if sheet_name not in wb.sheetnames:
            return []
        ws = wb[sheet_name]
        extra = CAMPO_EXTRA[tipo]
        itens = []
        for row in range(2, ws.max_row + 1):
            id_val = ws.cell(row, 2).value
            n_reg = ws.cell(row, 3).value
            assunto = ws.cell(row, 5).value
            if not any(v is not None and str(v).strip() for v in (id_val, n_reg, assunto)):
                continue
            raw = {
                "id": id_val,
                "n_registro_sei": n_reg,
                "data": ws.cell(row, 4).value,
                "assunto": assunto,
                "interessado": ws.cell(row, 6).value,
                extra: ws.cell(row, 7).value,
                "observacoes": ws.cell(row, 8).value,
                "status": ws.cell(row, 9).value,
                "conclusao": ws.cell(row, 10).value,
            }
            reg = self._normalizar_registro(tipo, raw)
            if not reg["id"]:
                d = parse_date(reg["data"]) or today_br()
                if tipo == "enviados":
                    reg["id"] = f"SEI-{d.strftime('%d%m%Y')}-{len(itens) + 1:04d}"
                else:
                    reg["id"] = str(len(itens) + 1)
            itens.append(reg)
        return itens

    def exportar_excel(self, destino: Path) -> Path:
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mktemp(suffix=".xlsx"))
        template = self.settings.protocolo_sei_excel_path
        try:
            if template.exists():
                shutil.copy2(template, tmp)
                wb = openpyxl.load_workbook(tmp, data_only=False)
            else:
                wb = self._criar_workbook_basico()
            data = self._load()
            self._preencher_aba(wb, SHEET_ENVIADOS, "enviados", data["enviados"])
            self._preencher_aba(wb, SHEET_RECEBIDOS, "recebidos", data["recebidos"])
            wb.save(tmp)
            wb.close()
            shutil.move(str(tmp), str(destino))
        except Exception:
            tmp.unlink(missing_ok=True)
            raise
        logger.info(f"Protocolo SEI exportado: {destino.name}")
        return destino

    def _criar_workbook_basico(self) -> openpyxl.Workbook:
        wb = openpyxl.Workbook()
        ws_e = wb.active
        ws_e.title = SHEET_ENVIADOS
        headers_e = [None, "ID", "Nº Registro SEI", "Data", "Assunto", "Interessado",
                     "Destinatário", "Observações", "Status", "Conclusão"]
        for col, h in enumerate(headers_e, start=1):
            if h:
                ws_e.cell(1, col).value = h
        ws_r = wb.create_sheet(SHEET_RECEBIDOS)
        headers_r = [None, "ID", "Nº Registro SEI", "Data", "Assunto", "Interessado",
                     "Origem", "Observações", "Status", "Conclusão"]
        for col, h in enumerate(headers_r, start=1):
            if h:
                ws_r.cell(1, col).value = h
        return wb

    def _preencher_aba(
        self,
        wb: openpyxl.Workbook,
        sheet_name: str,
        tipo: str,
        itens: list[dict],
    ) -> None:
        if sheet_name not in wb.sheetnames:
            return
        ws = wb[sheet_name]
        if ws.tables:
            ws.tables.clear()
        ws.auto_filter.ref = None
        extra = CAMPO_EXTRA[tipo]
        for row in range(2, max(ws.max_row, len(itens) + 1) + 1):
            for col in range(1, 11):
                ws.cell(row, col).value = None
        for i, item in enumerate(itens):
            row = 2 + i
            status = item.get("status") or ""
            ws.cell(row, 1).value = STATUS_ICONE.get(status, "")
            id_val = item.get("id")
            ws.cell(row, 2).value = int(id_val) if tipo == "recebidos" and str(id_val).isdigit() else id_val
            ws.cell(row, 3).value = item.get("n_registro_sei") or None
            ws.cell(row, 4).value = self._cell_date(item.get("data"))
            ws.cell(row, 5).value = item.get("assunto") or None
            ws.cell(row, 6).value = item.get("interessado") or None
            ws.cell(row, 7).value = item.get(extra) or None
            ws.cell(row, 8).value = item.get("observacoes") or None
            ws.cell(row, 9).value = status or None
            ws.cell(row, 10).value = self._cell_date(item.get("conclusao"))

    @staticmethod
    def _cell_date(value: Any) -> datetime | None:
        d = parse_date(value)
        if not d:
            return None
        return datetime.combine(d, datetime.min.time())


_svc: ProtocoloSeiService | None = None


def get_protocolo_sei_service() -> ProtocoloSeiService:
    global _svc
    if _svc is None:
        _svc = ProtocoloSeiService()
    return _svc
