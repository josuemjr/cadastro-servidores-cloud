"""Serviço de backup automático dos dados."""

from __future__ import annotations

import json
import shutil
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from loguru import logger
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.core.constants import LISTAS_GERENCIADAS
from app.db.models import (
    BackupMeta,
    BancoHorasConta,
    BancoHorasMovimento,
    ListaItem,
    PedagogicoAtribuicao,
    PedagogicoDisciplina,
    PedagogicoTurma,
    ProtocoloSeiRow,
    ProntuarioFuncionalRow,
    ServidorMeta,
    ServidorRow,
    UsuarioRow,
    VantagensAts,
    VantagensHistoricoCalculo,
    VantagensIntercorrencia,
    VantagensLp,
    VantagensParametros,
)
from app.db.session import session_scope
from app.services.pedagogico_service import DISCIPLINAS_PADRAO


class BackupService:
    """Gerencia backups dos dados (export JSON + Excel)."""

    ARQUIVOS_DADOS = (
        "servidores.json",
        "listas.json",
        "pedagogico.json",
        "protocolo_sei.json",
        "prontuario_funcional.json",
        "vantagens_funcionais.json",
        "vantagens_parametros.json",
        "banco_horas.json",
        "usuarios.json",
        "servidores_meta.json",
    )
    META_FILE = "backup_meta.json"
    EXCEL_THROTTLE_HOURS = 1

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()

    def _default_meta(self) -> dict:
        return {
            "excel_pendente": False,
            "ultimo_excel_em": None,
            "sei_pendente": False,
            "ultimo_sei_em": None,
        }

    def _load_meta(self) -> dict:
        with session_scope() as session:
            row = session.get(BackupMeta, 1)
            if row is None:
                return self._default_meta()
            return row.to_dict()

    def _save_meta(self, meta: dict) -> None:
        with session_scope() as session:
            row = session.get(BackupMeta, 1)
            if row is None:
                row = BackupMeta(id=1)
                session.add(row)
            row.excel_pendente = bool(meta.get("excel_pendente", False))
            row.ultimo_excel_em = meta.get("ultimo_excel_em")
            row.sei_pendente = bool(meta.get("sei_pendente", False))
            row.ultimo_sei_em = meta.get("ultimo_sei_em")

    def marcar_excel_pendente(self) -> None:
        meta = self._load_meta()
        meta["excel_pendente"] = True
        self._save_meta(meta)

    def ultimo_backup_excel_em(self) -> datetime | None:
        meta = self._load_meta()
        ts = meta.get("ultimo_excel_em")
        if ts:
            try:
                return datetime.fromisoformat(ts)
            except ValueError:
                pass
        mais_recente: datetime | None = None
        for f in self.settings.backups_dir.glob("cadastro_*.xlsx"):
            try:
                ts_str = f.stem.replace("cadastro_", "")
                dt = datetime.strptime(ts_str, "%Y%m%d_%H%M%S")
                if mais_recente is None or dt > mais_recente:
                    mais_recente = dt
            except ValueError:
                continue
        return mais_recente

    def excel_esta_pendente(self) -> bool:
        return bool(self._load_meta().get("excel_pendente"))

    def status_excel(self) -> dict:
        ultimo = self.ultimo_backup_excel_em()
        return {
            "pendente": self.excel_esta_pendente(),
            "ultimo_em": ultimo.strftime("%d/%m/%Y %H:%M:%S") if ultimo else None,
        }

    def criar_backup_excel_cadastro(self) -> Path:
        from app.services.excel_export_service import ExcelExportService

        self.settings.backups_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = self.settings.backups_dir / f"cadastro_{timestamp}.xlsx"
        ExcelExportService(self.settings).gerar_arquivo(dest)
        meta = self._load_meta()
        meta["excel_pendente"] = False
        meta["ultimo_excel_em"] = datetime.now().isoformat(timespec="seconds")
        self._save_meta(meta)
        self._limpar_antigos(prefix="cadastro_")
        return dest

    def criar_backup_excel_se_pendente(
        self,
        *,
        max_age_hours: float | None = None,
        forcar_diario: bool = False,
    ) -> Path | None:
        if self.settings.is_cloud_runtime:
            return None
        max_age = max_age_hours if max_age_hours is not None else self.EXCEL_THROTTLE_HOURS
        pendente = self.excel_esta_pendente()
        ultimo = self.ultimo_backup_excel_em()
        agora = datetime.now()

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
            dest = self.criar_backup_excel_cadastro()
            logger.info(f"Backup Excel automático: {dest.name}")
            return dest
        except Exception as exc:
            logger.warning(f"Falha no backup Excel automático (CRUD segue): {exc}")
            return None

    def marcar_sei_pendente(self) -> None:
        meta = self._load_meta()
        meta["sei_pendente"] = True
        self._save_meta(meta)

    def ultimo_backup_sei_em(self) -> datetime | None:
        meta = self._load_meta()
        ts = meta.get("ultimo_sei_em")
        if ts:
            try:
                return datetime.fromisoformat(ts)
            except ValueError:
                pass
        mais_recente: datetime | None = None
        for f in self.settings.backups_dir.glob("protocolo_sei_*.xlsx"):
            try:
                ts_str = f.stem.replace("protocolo_sei_", "")
                dt = datetime.strptime(ts_str, "%Y%m%d_%H%M%S")
                if mais_recente is None or dt > mais_recente:
                    mais_recente = dt
            except ValueError:
                continue
        return mais_recente

    def sei_esta_pendente(self) -> bool:
        return bool(self._load_meta().get("sei_pendente"))

    def status_sei(self) -> dict:
        ultimo = self.ultimo_backup_sei_em()
        return {
            "pendente": self.sei_esta_pendente(),
            "ultimo_em": ultimo.strftime("%d/%m/%Y %H:%M:%S") if ultimo else None,
        }

    def criar_backup_excel_protocolo_sei(self) -> Path:
        from app.services.protocolo_sei_service import get_protocolo_sei_service

        self.settings.backups_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = self.settings.backups_dir / f"protocolo_sei_{timestamp}.xlsx"
        get_protocolo_sei_service().exportar_excel(dest)
        meta = self._load_meta()
        meta["sei_pendente"] = False
        meta["ultimo_sei_em"] = datetime.now().isoformat(timespec="seconds")
        self._save_meta(meta)
        self._limpar_antigos(prefix="protocolo_sei_")
        return dest

    def criar_backup_sei_se_pendente(
        self,
        *,
        max_age_hours: float | None = None,
        forcar_diario: bool = False,
    ) -> Path | None:
        if self.settings.is_cloud_runtime:
            return None
        from app.services.protocolo_sei_service import get_protocolo_sei_service

        try:
            return get_protocolo_sei_service()._tentar_backup_excel_throttled(
                forcar_diario=forcar_diario,
            )
        except Exception as exc:
            logger.warning(f"Falha no backup Excel Protocolo SEI (CRUD segue): {exc}")
            return None

    @staticmethod
    def _json_default(value: Any) -> Any:
        if isinstance(value, (datetime, date)):
            return value.isoformat()
        raise TypeError(f"Tipo não serializável: {type(value)!r}")

    def _export_estado_atual(self) -> dict[str, Any]:
        """Monta payloads JSON legados a partir do PostgreSQL."""
        with session_scope() as session:
            servidores = []
            for row in session.scalars(select(ServidorRow).order_by(ServidorRow.id_servidor)).all():
                d = row.to_dict()
                for campo in ("nascimento", "data"):
                    if isinstance(d.get(campo), date):
                        d[campo] = d[campo].isoformat()
                servidores.append(d)

            listas = {chave: [] for chave in LISTAS_GERENCIADAS}
            for item in session.scalars(
                select(ListaItem).order_by(ListaItem.chave, ListaItem.ordem, ListaItem.id)
            ).all():
                if item.chave in listas:
                    listas[item.chave].append(item.valor)

            disciplinas = list(session.scalars(select(PedagogicoDisciplina.nome)).all())
            if not disciplinas:
                disciplinas = list(DISCIPLINAS_PADRAO)
            pedagogico = {
                "turmas": [t.to_dict() for t in session.scalars(select(PedagogicoTurma)).all()],
                "disciplinas": disciplinas,
                "atribuicoes": [a.to_dict() for a in session.scalars(select(PedagogicoAtribuicao)).all()],
            }

            protocolo = {"enviados": [], "recebidos": []}
            for row in session.scalars(select(ProtocoloSeiRow)).all():
                if row.tipo in protocolo:
                    protocolo[row.tipo].append(row.to_dict())

            prontuario = {"recebidos": [], "enviados": []}
            for row in session.scalars(select(ProntuarioFuncionalRow)).all():
                if row.tipo in prontuario:
                    prontuario[row.tipo].append(row.to_dict())

            vantagens = {
                "ats": [r.to_dict() for r in session.scalars(select(VantagensAts)).all()],
                "lp": [r.to_dict() for r in session.scalars(select(VantagensLp)).all()],
                "intercorrencias": [
                    {"id": r.id, **(r.payload or {})}
                    for r in session.scalars(select(VantagensIntercorrencia)).all()
                ],
                "historico_calculo": [
                    dict(r.payload or {})
                    for r in session.scalars(select(VantagensHistoricoCalculo)).all()
                ],
            }
            params_row = session.get(VantagensParametros, 1)
            vantagens_params = params_row.to_dict() if params_row else {
                "ats_anos": 5, "lp_anos": 5, "limiar_alerta_dias": 90,
            }

            banco = {
                "contas": [r.to_dict() for r in session.scalars(select(BancoHorasConta)).all()],
                "movimentos": [r.to_dict() for r in session.scalars(select(BancoHorasMovimento)).all()],
            }

            usuarios = {
                u.username: u.to_dict()
                for u in session.scalars(select(UsuarioRow)).all()
            }
            meta_serv = {
                m.id_servidor: {"ativo": m.ativo}
                for m in session.scalars(select(ServidorMeta)).all()
            }

        return {
            "servidores.json": {"servidores": servidores},
            "listas.json": listas,
            "pedagogico.json": pedagogico,
            "protocolo_sei.json": protocolo,
            "prontuario_funcional.json": prontuario,
            "vantagens_funcionais.json": vantagens,
            "vantagens_parametros.json": vantagens_params,
            "banco_horas.json": banco,
            "usuarios.json": usuarios,
            "servidores_meta.json": meta_serv,
        }

    def criar_backup_dados(self) -> Path:
        """Exporta o estado atual do banco para arquivos JSON em pasta de backup."""
        if self.settings.is_cloud_runtime:
            logger.info("Backup JSON local ignorado em runtime de nuvem (disco efêmero).")
            self.settings.backups_dir.mkdir(parents=True, exist_ok=True)
            return self.settings.backups_dir
        self.settings.backups_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest_dir = self.settings.backups_dir / f"dados_{timestamp}"
        dest_dir.mkdir(parents=True, exist_ok=True)
        try:
            payloads = self._export_estado_atual()
            for nome in self.ARQUIVOS_DADOS:
                data = payloads.get(nome)
                if data is None:
                    continue
                (dest_dir / nome).write_text(
                    json.dumps(data, ensure_ascii=False, indent=2, default=self._json_default) + "\n",
                    encoding="utf-8",
                )
        except Exception as exc:
            logger.warning(f"Falha ao exportar dados do banco para backup: {exc}")
            # fallback: copia JSON legado se ainda existir em data/
            for nome in self.ARQUIVOS_DADOS:
                origem = self.settings.data_dir / nome
                if origem.exists() and not (dest_dir / nome).exists():
                    shutil.copy2(origem, dest_dir / nome)
        logger.info(f"Backup de dados criado: {dest_dir.name}")
        self._limpar_antigos(prefix="dados_")
        return dest_dir

    def criar_backup(self) -> Path | None:
        if self.settings.excel_path.exists():
            return self._criar_backup_excel()
        return self.criar_backup_dados()

    def _criar_backup_excel(self) -> Path:
        self.settings.backups_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = self.settings.backups_dir / f"backup_{timestamp}.xlsx"
        shutil.copy2(self.settings.excel_path, dest)
        logger.info(f"Backup Excel criado: {dest.name}")
        self._limpar_antigos(prefix="backup_")
        return dest

    def _limpar_antigos(self, prefix: str) -> None:
        limite = datetime.now() - timedelta(days=self.settings.backup_retention_days)
        for f in self.settings.backups_dir.glob(f"{prefix}*"):
            try:
                if prefix == "dados_":
                    ts_str = f.name.replace("dados_", "")
                else:
                    ts_str = f.stem.replace(prefix, "")
                ts = datetime.strptime(ts_str, "%Y%m%d_%H%M%S")
                if ts < limite:
                    if f.is_dir():
                        shutil.rmtree(f)
                    else:
                        f.unlink()
                    logger.info(f"Backup removido: {f.name}")
            except (ValueError, OSError):
                continue

    def listar_backups(self) -> list[dict]:
        backups = []
        for f in sorted(self.settings.backups_dir.glob("cadastro_*.xlsx"), reverse=True):
            try:
                ts_str = f.stem.replace("cadastro_", "")
                ts = datetime.strptime(ts_str, "%Y%m%d_%H%M%S")
                backups.append({
                    "nome": f.name,
                    "tipo": "Excel Cadastro",
                    "data": ts.strftime("%d/%m/%Y"),
                    "hora": ts.strftime("%H:%M:%S"),
                    "tamanho_kb": round(f.stat().st_size / 1024, 1),
                    "baixavel": True,
                })
            except ValueError:
                continue
        for f in sorted(self.settings.backups_dir.glob("protocolo_sei_*.xlsx"), reverse=True):
            try:
                ts_str = f.stem.replace("protocolo_sei_", "")
                ts = datetime.strptime(ts_str, "%Y%m%d_%H%M%S")
                backups.append({
                    "nome": f.name,
                    "tipo": "Excel Protocolo SEI",
                    "data": ts.strftime("%d/%m/%Y"),
                    "hora": ts.strftime("%H:%M:%S"),
                    "tamanho_kb": round(f.stat().st_size / 1024, 1),
                    "baixavel": True,
                })
            except ValueError:
                continue
        for f in sorted(self.settings.backups_dir.glob("backup_*.xlsx"), reverse=True):
            try:
                ts_str = f.stem.replace("backup_", "")
                ts = datetime.strptime(ts_str, "%Y%m%d_%H%M%S")
                backups.append({
                    "nome": f.name,
                    "tipo": "Excel",
                    "data": ts.strftime("%d/%m/%Y"),
                    "hora": ts.strftime("%H:%M:%S"),
                    "tamanho_kb": round(f.stat().st_size / 1024, 1),
                    "baixavel": True,
                })
            except ValueError:
                continue
        for d in sorted(self.settings.backups_dir.glob("dados_*"), reverse=True):
            if not d.is_dir():
                continue
            try:
                ts_str = d.name.replace("dados_", "")
                ts = datetime.strptime(ts_str, "%Y%m%d_%H%M%S")
                tamanho = sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
                backups.append({
                    "nome": d.name,
                    "tipo": "Dados JSON",
                    "data": ts.strftime("%d/%m/%Y"),
                    "hora": ts.strftime("%H:%M:%S"),
                    "tamanho_kb": round(tamanho / 1024, 1),
                    "baixavel": True,
                })
            except ValueError:
                continue
        backups.sort(key=lambda b: (b["data"], b["hora"]), reverse=True)
        return backups

    def resolver_caminho_backup(self, nome: str) -> Path:
        nome = nome.strip()
        if not nome or "/" in nome or "\\" in nome or ".." in nome:
            raise ValueError("Nome de backup inválido")
        permitidos = ("cadastro_", "protocolo_sei_", "backup_", "dados_")
        if not nome.startswith(permitidos):
            raise ValueError("Backup não encontrado")
        alvo = (self.settings.backups_dir / nome).resolve()
        base = self.settings.backups_dir.resolve()
        if not str(alvo).startswith(str(base)):
            raise ValueError("Backup não encontrado")
        if not alvo.exists():
            raise ValueError("Backup não encontrado")
        return alvo

    def excluir_backup(self, nome: str) -> None:
        alvo = self.resolver_caminho_backup(nome)
        if alvo.is_dir():
            shutil.rmtree(alvo)
        else:
            alvo.unlink()
        logger.info(f"Backup excluído manualmente: {nome}")
