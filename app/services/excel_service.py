"""Serviço principal de leitura/escrita Excel."""

import os
import re
from copy import copy
from datetime import date, datetime
from pathlib import Path
from typing import Any

import openpyxl
import pandas as pd
from loguru import logger
from openpyxl.utils import get_column_letter
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.core.formatters import formatar_celular, formatar_cpf, formatar_rs_pv, normalizar_cpf_digitos
from app.core.strings import normalizar_texto
from app.core.constants import (
    COL,
    DATA_START_ROW,
    EDITABLE_FIELDS,
    FORMULA_COLUMNS,
    HEADER_ROW,
    SHEET_CADASTRO,
    format_servidor_id,
)
from app.db.models import ServidorMeta
from app.db.session import session_scope
from app.models.servidor import Servidor
from app.services.backup_service import BackupService
from app.services.idade_service import aplicar_idade_calculada


class ExcelLockedError(Exception):
    """Arquivo Excel em uso por outro processo."""


class ExcelReadOnlyError(Exception):
    """Modo somente leitura ativo."""


class ExcelService:
    """Repository Pattern para o arquivo Excel."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.backup_service = BackupService(self.settings)
        self.settings.data_dir.mkdir(parents=True, exist_ok=True)
        self._read_only = False

    # ── Metadados (exclusão lógica) ──────────────────────────────────────

    def _load_meta(self) -> dict[str, dict]:
        with session_scope() as session:
            rows = session.scalars(select(ServidorMeta)).all()
            return {r.id_servidor: {"ativo": r.ativo} for r in rows}

    def _save_meta(self, meta: dict[str, dict]) -> None:
        from sqlalchemy import delete

        with session_scope() as session:
            session.execute(delete(ServidorMeta))
            for id_servidor, info in meta.items():
                session.add(
                    ServidorMeta(
                        id_servidor=str(id_servidor),
                        ativo=bool((info or {}).get("ativo", True)),
                    )
                )

    def is_ativo(self, id_servidor: str | None) -> bool:
        if not id_servidor:
            return True
        with session_scope() as session:
            row = session.get(ServidorMeta, id_servidor)
            if row is None:
                return True
            return bool(row.ativo)

    def set_ativo(self, id_servidor: str, ativo: bool) -> None:
        with session_scope() as session:
            row = session.get(ServidorMeta, id_servidor)
            if row is None:
                session.add(ServidorMeta(id_servidor=id_servidor, ativo=ativo))
            else:
                row.ativo = ativo

    # ── Concorrência ─────────────────────────────────────────────────────

    def _check_lock(self) -> None:
        path = self.settings.excel_path
        if not path.exists():
            raise FileNotFoundError(f"Arquivo Excel não encontrado: {path}")
        try:
            with open(path, "r+b"):
                pass
            self._read_only = False
        except PermissionError:
            self._read_only = True
            logger.warning("Excel em uso - modo somente leitura")

    def is_read_only(self) -> bool:
        self._check_lock()
        return self._read_only

    def ensure_writable(self) -> None:
        self._check_lock()
        if self._read_only:
            raise ExcelLockedError(
                "O arquivo Excel está aberto em outro programa. "
                "Feche o arquivo para permitir gravação."
            )

    # ── Conversão de valores ─────────────────────────────────────────────

    @staticmethod
    def _cell_to_value(value: Any) -> Any:
        if isinstance(value, datetime):
            return value.date()
        return value

    @staticmethod
    def _value_to_cell(value: Any) -> Any:
        if value is None or value == "":
            return None
        if isinstance(value, date) and not isinstance(value, datetime):
            return datetime.combine(value, datetime.min.time())
        return value

    @staticmethod
    def _normalize_str(value: Any) -> str | None:
        return normalizar_texto(value)

    @staticmethod
    def _compute_id_servidor(ws, row: int) -> str | None:
        """Recalcula ID SERV-XXXX quando o cache da fórmula Excel não está disponível."""
        nome = ws.cell(row, COL["nome"]).value
        if not nome or not str(nome).strip():
            return None
        count = 0
        for r in range(DATA_START_ROW, row + 1):
            n = ws.cell(r, COL["nome"]).value
            if n and str(n).strip():
                count += 1
        return format_servidor_id(count)

    def _row_to_servidor(self, ws, row: int, data_values: dict | None = None) -> Servidor | None:
        nome = ws.cell(row, COL["nome"]).value
        if data_values:
            nome = data_values.get("nome", nome)
        if not nome or not str(nome).strip():
            return None

        def get(field: str):
            if data_values and field in data_values:
                return data_values[field]
            return self._cell_to_value(ws.cell(row, COL[field]).value)

        id_srv = self._normalize_str(get("id_servidor"))
        if not id_srv:
            id_srv = self._compute_id_servidor(ws, row)
        servidor = Servidor(
            row_index=row,
            id_servidor=id_srv,
            perfil=self._normalize_str(get("perfil")),
            nome=str(nome).strip().upper(),
            rg=self._normalize_str(get("rg")),
            dig=self._normalize_str(get("dig")),
            cpf=formatar_cpf(get("cpf")) or None,
            nascimento=get("nascimento") if isinstance(get("nascimento"), date) else self._parse_date(get("nascimento")),
            idade=None,
            sexo=self._normalize_str(get("sexo")),
            raca_cor=self._normalize_str(get("raca_cor")),
            deficiencia=self._normalize_str(get("deficiencia")),
            deficiencia_tipo=self._normalize_str(get("deficiencia_tipo")),
            deficiencia_detalhe=self._normalize_str(get("deficiencia_detalhe")),
            deficiencia_multipla=self._normalize_str(get("deficiencia_multipla")),
            deficiencia_multipla_descricao=self._normalize_str(get("deficiencia_multipla_descricao")),
            escolaridade_grau=self._normalize_str(get("escolaridade_grau")),
            escolaridade_situacao=self._normalize_str(get("escolaridade_situacao")),
            quadro=self._normalize_str(get("quadro")),
            cargo_funcao=self._normalize_str(get("cargo_funcao")),
            cat=self._normalize_str(get("cat")),
            di=self._normalize_str(get("di")),
            rs_pv=formatar_rs_pv(self._normalize_str(get("rs_pv")) or "") or None,
            faixa_nivel=self._normalize_str(get("faixa_nivel")),
            tipo=self._normalize_str(get("tipo")),
            data=get("data") if isinstance(get("data"), date) else self._parse_date(get("data")),
            escola_sede=self._normalize_str(get("escola_sede")),
            acumulacao=self._normalize_str(get("acumulacao")),
            jornada=self._normalize_str(get("jornada")),
            carga_horaria=self._normalize_str(get("carga_horaria")),
            carga_suplementar=self._normalize_str(get("carga_suplementar")),
            noturno=self._normalize_str(get("noturno")),
            tipo_atribuicao=self._normalize_str(get("tipo_atribuicao")),
            disciplina=self._normalize_str(get("disciplina")),
            turma=self._normalize_str(get("turma")),
            turno=self._normalize_str(get("turno")),
            afastamento=self._normalize_str(get("afastamento")),
            funcao=self._normalize_str(get("funcao")),
            orgao=self._normalize_str(get("orgao")),
            municipio=self._normalize_str(get("municipio")),
            celular=formatar_celular(self._normalize_str(get("celular")) or "") or None,
            email_pessoal=self._normalize_str(get("email_pessoal")),
            email_microsoft=self._normalize_str(get("email_microsoft")),
            email_google=self._normalize_str(get("email_google")),
            contato=self._normalize_str(get("contato")),
            parentesco=self._normalize_str(get("parentesco")),
            telefone=self._normalize_str(get("telefone")),
            contato2=self._normalize_str(get("contato2")),
            parentesco2=self._normalize_str(get("parentesco2")),
            telefone2=self._normalize_str(get("telefone2")),
            observacoes=self._normalize_str(get("observacoes")),
            ativo=self.is_ativo(id_srv),
        )
        return aplicar_idade_calculada(servidor)

    @staticmethod
    def _parse_date(value: Any) -> date | None:
        if value is None or value == "":
            return None
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        s = str(value).strip()
        m = re.match(r"^(\d{2})/(\d{2})/(\d{4})$", s)
        if m:
            try:
                return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            except ValueError:
                return None
        m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
        if m:
            try:
                return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                return None
        return None

    # ── Leitura ──────────────────────────────────────────────────────────

    def _load_workbook(self, data_only: bool = True):
        return openpyxl.load_workbook(
            self.settings.excel_path,
            data_only=data_only,
            keep_vba=True,
        )

    def get_all(self, apenas_ativos: bool = True) -> list[Servidor]:
        """Retorna todos os servidores da planilha."""
        self._check_lock()
        wb = self._load_workbook(data_only=True)
        ws = wb[SHEET_CADASTRO]
        servidores = []
        for row in range(DATA_START_ROW, ws.max_row + 1):
            srv = self._row_to_servidor(ws, row)
            if srv:
                if apenas_ativos and not srv.ativo:
                    continue
                servidores.append(srv)
        wb.close()
        return servidores

    def get_by_id(self, id_servidor: str) -> Servidor | None:
        for srv in self.get_all(apenas_ativos=False):
            if srv.id_servidor == id_servidor:
                return srv
        return None

    def get_by_row(self, row_index: int) -> Servidor | None:
        wb = self._load_workbook(data_only=True)
        ws = wb[SHEET_CADASTRO]
        srv = self._row_to_servidor(ws, row_index)
        wb.close()
        return srv

    def search(
        self,
        termo: str | None = None,
        id_servidor: str | None = None,
        cpf: str | None = None,
        rg: str | None = None,
        apenas_ativos: bool = True,
    ) -> list[Servidor]:
        results = self.get_all(apenas_ativos=apenas_ativos)
        if id_servidor:
            return [s for s in results if s.id_servidor and id_servidor.upper() in s.id_servidor.upper()]
        if cpf:
            cpf_clean = normalizar_cpf_digitos(cpf)
            return [
                s for s in results
                if s.cpf and normalizar_cpf_digitos(s.cpf) == cpf_clean
            ]
        if rg:
            return [s for s in results if s.rg and str(s.rg) == str(rg).strip()]
        if termo:
            t = termo.upper()
            return [s for s in results if t in (s.nome or "").upper()]
        return results

    def get_listas(self) -> dict[str, list[str]]:
        """Retorna listas suspensas (JSON + pedagógico)."""
        from app.services.lista_service import get_lista_service

        return get_lista_service().montar_listas_formulario(servidor_service=self)

    def get_dataframe(self, apenas_ativos: bool = True) -> pd.DataFrame:
        """Retorna DataFrame pandas para análises."""
        servidores = self.get_all(apenas_ativos=apenas_ativos)
        return pd.DataFrame([s.to_dict() for s in servidores])

    def get_next_id(self) -> str:
        """Gera próximo ID SERV-XXXX baseado no maior existente."""
        max_num = 0
        for srv in self.get_all(apenas_ativos=False):
            if srv.id_servidor:
                m = re.search(r"SERV-(\d+)", srv.id_servidor)
                if m:
                    max_num = max(max_num, int(m.group(1)))
        return format_servidor_id(max_num + 1)

    def _find_empty_row(self, ws) -> int:
        for row in range(DATA_START_ROW, ws.max_row + 1):
            if not ws.cell(row, COL["nome"]).value:
                return row
        return ws.max_row + 1

    def _copy_formulas(self, ws, from_row: int, to_row: int) -> None:
        """Copia fórmulas de ID e IDADE para nova linha."""
        for field in FORMULA_COLUMNS:
            col = COL[field]
            src = ws.cell(from_row, col)
            dst = ws.cell(to_row, col)
            if src.data_type == "f" and src.value:
                formula = str(src.value)
                formula = re.sub(
                    rf"(?<![A-Z]){from_row}(?![0-9])",
                    str(to_row),
                    formula,
                )
                dst.value = formula
            if src.has_style:
                dst.font = copy(src.font)
                dst.border = copy(src.border)
                dst.fill = copy(src.fill)
                dst.number_format = copy(src.number_format)
                dst.protection = copy(src.protection)
                dst.alignment = copy(src.alignment)

    def _write_row(self, ws, row: int, data: dict[str, Any], template_row: int = DATA_START_ROW) -> None:
        for field in EDITABLE_FIELDS:
            if field not in data:
                continue
            col = COL[field]
            ws.cell(row, col).value = self._value_to_cell(data.get(field))
        self._copy_formulas(ws, template_row, row)

    # ── Escrita legada (Excel não é mais banco do dia a dia) ──────────────

    def create(self, data: dict[str, Any]) -> Servidor:
        """Desativado: use ServidorService. Excel é apenas backup/importação."""
        raise RuntimeError(
            "Escrita direta no Excel foi desativada. Use o cadastro JSON (ServidorService)."
        )

    def update(self, row_index: int, data: dict[str, Any]) -> Servidor:
        """Desativado: use ServidorService. Excel é apenas backup/importação."""
        raise RuntimeError(
            "Escrita direta no Excel foi desativada. Use o cadastro JSON (ServidorService)."
        )

    def delete_logical(self, id_servidor: str) -> bool:
        """Desativado: use ServidorService. Excel é apenas backup/importação."""
        raise RuntimeError(
            "Escrita direta no Excel foi desativada. Use o cadastro JSON (ServidorService)."
        )

    def restore(self, id_servidor: str) -> bool:
        """Reativa servidor excluído logicamente (metadados locais)."""
        self.set_ativo(id_servidor, True)
        return True

    def normalizar_rs_pv_planilha(self) -> int:
        """Desativado: normalização RS/PV ocorre no cadastro JSON."""
        raise RuntimeError(
            "Escrita direta no Excel foi desativada. Use o cadastro JSON (ServidorService)."
        )

    def normalizar_celular_planilha(self) -> int:
        """Desativado: normalização de celular ocorre no cadastro JSON."""
        raise RuntimeError(
            "Escrita direta no Excel foi desativada. Use o cadastro JSON (ServidorService)."
        )

    def export_to_excel_bytes(self, servidores: list[Servidor]) -> bytes:
        """Exporta lista para novo Excel temporário."""
        import io
        df = pd.DataFrame([s.to_dict() for s in servidores])
        buffer = io.BytesIO()
        df.to_excel(buffer, index=False, engine="openpyxl")
        buffer.seek(0)
        return buffer.read()


_excel_service: ExcelService | None = None


def get_excel_service() -> ExcelService:
    global _excel_service
    if _excel_service is None:
        _excel_service = ExcelService()
    return _excel_service
