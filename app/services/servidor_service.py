"""Serviço de cadastro de servidores — persistência PostgreSQL."""

from __future__ import annotations

import re
import time
from datetime import date
from typing import Any, Sequence

from loguru import logger
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import load_only

from app.core.config import Settings, get_settings
from app.core.constants import DATA_START_ROW, EDITABLE_FIELDS, format_servidor_id
from app.core.dates import date_to_iso, parse_date
from app.core.formatters import formatar_celular, formatar_cpf, formatar_rs_pv, normalizar_cpf_digitos, parse_rg_completo
from app.core.strings import normalizar_texto
from app.db.models import ServidorRow
from app.db.session import session_scope
from app.models.servidor import Servidor
from app.services.backup_service import BackupService
from app.services.idade_service import aplicar_idade_calculada


CAMPOS_DATA = frozenset({"nascimento", "data"})
CAMPOS_LISTA = {
    "perfil": "perfil",
    "sexo": "sexo",
    "raca_cor": "raca_cor",
    "deficiencia": "sim_nao",
    "deficiencia_tipo": "deficiencia_tipo",
    "deficiencia_multipla": "sim_nao",
    "escolaridade_grau": "escolaridade_grau",
    "escolaridade_situacao": "escolaridade_situacao",
    "quadro": "quadro",
    "cargo_funcao": "cargo",
    "cat": "cat",
    "tipo": "tipo",
    "jornada": "jornada",
    "tipo_atribuicao": "tipo_atribuicao",
    "turno": "turno",
    "parentesco": "parentesco",
    "parentesco2": "parentesco",
    "acumulacao": "sim_nao",
    "afastamento": "sim_nao",
}

_SERVIDOR_COLS = {c.name for c in ServidorRow.__table__.columns}
_CACHE_TTL_LOCAL = 45.0
_CACHE_TTL_CLOUD = 600.0

_COLS_LISTAGEM = (
    ServidorRow.id_servidor,
    ServidorRow.nome,
    ServidorRow.rg,
    ServidorRow.dig,
    ServidorRow.cpf,
    ServidorRow.perfil,
    ServidorRow.cargo_funcao,
    ServidorRow.cat,
    ServidorRow.ativo,
)
_COLS_ANIVERSARIO = (
    ServidorRow.id_servidor,
    ServidorRow.nome,
    ServidorRow.nascimento,
    ServidorRow.perfil,
    ServidorRow.cargo_funcao,
    ServidorRow.ativo,
)
_COLS_DOCENTE = (
    ServidorRow.id_servidor,
    ServidorRow.nome,
    ServidorRow.perfil,
    ServidorRow.cargo_funcao,
    ServidorRow.ativo,
)
_COLS_BUSCA = (
    ServidorRow.id_servidor,
    ServidorRow.nome,
    ServidorRow.cpf,
    ServidorRow.rg,
    ServidorRow.dig,
    ServidorRow.perfil,
    ServidorRow.cargo_funcao,
    ServidorRow.cat,
    ServidorRow.quadro,
    ServidorRow.nascimento,
    ServidorRow.escola_sede,
    ServidorRow.ativo,
)
_COLS_DASHBOARD = (
    ServidorRow.id_servidor,
    ServidorRow.nome,
    ServidorRow.perfil,
    ServidorRow.cargo_funcao,
    ServidorRow.cat,
    ServidorRow.ativo,
    ServidorRow.sexo,
    ServidorRow.tipo,
    ServidorRow.nascimento,
    ServidorRow.raca_cor,
    ServidorRow.deficiencia,
    ServidorRow.deficiencia_tipo,
    ServidorRow.escolaridade_grau,
    ServidorRow.turno,
)
_COLS_LIVRO = (
    ServidorRow.id_servidor,
    ServidorRow.nome,
    ServidorRow.rg,
    ServidorRow.dig,
    ServidorRow.cpf,
    ServidorRow.perfil,
    ServidorRow.cargo_funcao,
    ServidorRow.cat,
    ServidorRow.faixa_nivel,
    ServidorRow.jornada,
    ServidorRow.carga_horaria,
    ServidorRow.carga_suplementar,
    ServidorRow.noturno,
    ServidorRow.tipo_atribuicao,
    ServidorRow.disciplina,
    ServidorRow.turma,
    ServidorRow.turno,
    ServidorRow.escola_sede,
    ServidorRow.ativo,
)
_COLS_GERENCIAL = (
    ServidorRow.id_servidor,
    ServidorRow.nome,
    ServidorRow.perfil,
    ServidorRow.cargo_funcao,
    ServidorRow.celular,
    ServidorRow.email_pessoal,
    ServidorRow.email_microsoft,
    ServidorRow.contato,
    ServidorRow.parentesco,
    ServidorRow.telefone,
    ServidorRow.contato2,
    ServidorRow.parentesco2,
    ServidorRow.telefone2,
    ServidorRow.disciplina,
    ServidorRow.turma,
    ServidorRow.turno,
    ServidorRow.ativo,
)


class ServidorService:
    """Repository de servidores em PostgreSQL."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.backup_service = BackupService(self.settings)
        self._cache: dict[str, tuple[float, list[Servidor]]] = {}

    def invalidar_cache(self) -> None:
        self._cache.clear()
        try:
            from app.services.lista_service import get_lista_service

            get_lista_service().invalidar_cache_formulario()
        except Exception:
            pass
        try:
            from app.services.validacao_service import ValidacaoService

            ValidacaoService.invalidar_cache_global()
        except Exception:
            pass

    def _cache_ttl(self) -> float:
        return _CACHE_TTL_CLOUD if self.settings.is_cloud_runtime else _CACHE_TTL_LOCAL

    def _cache_get(self, key: str) -> list[Servidor] | None:
        item = self._cache.get(key)
        if not item:
            return None
        ts, data = item
        if (time.monotonic() - ts) > self._cache_ttl():
            self._cache.pop(key, None)
            return None
        return data

    def _cache_set(self, key: str, data: list[Servidor]) -> list[Servidor]:
        self._cache[key] = (time.monotonic(), data)
        return data

    @staticmethod
    def _normalize_str(value: Any) -> str | None:
        return normalizar_texto(value)

    def _canonico_lista(self, chave_lista: str, valor: str | None) -> str | None:
        if not valor:
            return None
        from app.services.lista_service import get_lista_service

        itens = get_lista_service().get_lista(chave_lista)
        for item in itens:
            if item.lower() == valor.lower():
                return item
        return valor

    def _canonico_disciplina_turma(self, campo: str, valor: str | None, *, turno: str | None = None) -> str | None:
        if not valor:
            return None
        from app.services.pedagogico_service import PedagogicoService

        ped = PedagogicoService()
        if campo == "disciplina":
            opcoes = ped.get_disciplinas()
            for item in opcoes:
                if item.lower() == valor.lower():
                    return item
            return valor
        turmas = ped.get_turmas_registros()
        matches = [t for t in turmas if (t.get("nome") or "").lower() == valor.lower()]
        if turno:
            by_turno = [
                t for t in matches
                if (t.get("turno") or "").lower() == turno.lower()
            ]
            if by_turno:
                return by_turno[0]["nome"]
        if matches:
            return matches[0]["nome"]
        return valor

    def _aplicar_formatos(self, data: dict[str, Any]) -> dict[str, Any]:
        out = dict(data)
        if out.get("nome"):
            out["nome"] = str(out["nome"]).strip().upper()
        if out.get("rs_pv"):
            fmt = formatar_rs_pv(out["rs_pv"])
            out["rs_pv"] = fmt if fmt else out["rs_pv"]
        if out.get("celular"):
            fmt = formatar_celular(out["celular"])
            out["celular"] = fmt if fmt else out["celular"]
        if out.get("cpf"):
            fmt = formatar_cpf(out["cpf"])
            out["cpf"] = fmt if fmt else out["cpf"]
            digits = normalizar_cpf_digitos(out["cpf"])
            out["cpf_digitos"] = digits if digits and len(digits) == 11 else None
        elif "cpf" in out:
            out["cpf_digitos"] = None
        if out.get("rg") is not None:
            rg_texto = str(out["rg"]).strip()
            if rg_texto and ("." in rg_texto or "-" in rg_texto):
                body, dig_parsed = parse_rg_completo(rg_texto)
                out["rg"] = body
                if dig_parsed is not None:
                    out["dig"] = dig_parsed
            elif rg_texto:
                out["rg"] = re.sub(r"\D", "", rg_texto) or rg_texto

        if (out.get("deficiencia") or "").strip().lower() != "sim":
            out["deficiencia_tipo"] = None
            out["deficiencia_detalhe"] = None
        else:
            tipo = (out.get("deficiencia_tipo") or "").strip()
            if tipo not in {"Auditiva", "Física", "Visual"}:
                out["deficiencia_detalhe"] = None
        if (out.get("deficiencia_multipla") or "").strip().lower() != "sim":
            out["deficiencia_multipla_descricao"] = None

        for campo, chave_lista in CAMPOS_LISTA.items():
            if out.get(campo):
                out[campo] = self._canonico_lista(chave_lista, str(out[campo]))
        detalhe = out.get("deficiencia_detalhe")
        tipo = out.get("deficiencia_tipo")
        if detalhe and tipo == "Auditiva":
            out["deficiencia_detalhe"] = self._canonico_lista("deficiencia_auditiva", str(detalhe))
        elif detalhe and tipo == "Física":
            out["deficiencia_detalhe"] = self._canonico_lista("deficiencia_fisica", str(detalhe))
        elif detalhe and tipo == "Visual":
            out["deficiencia_detalhe"] = self._canonico_lista("deficiencia_visual", str(detalhe))

        turno_val = out.get("turno")
        if out.get("disciplina"):
            out["disciplina"] = self._canonico_disciplina_turma("disciplina", str(out["disciplina"]))
        if out.get("turma"):
            out["turma"] = self._canonico_disciplina_turma(
                "turma", str(out["turma"]), turno=str(turno_val) if turno_val else None
            )
        for campo in EDITABLE_FIELDS:
            if campo in CAMPOS_DATA or campo == "id_servidor":
                continue
            if campo in out:
                out[campo] = self._normalize_str(out[campo])
        return out

    @staticmethod
    def _row_to_legacy_dict(row: ServidorRow) -> dict[str, Any]:
        d = row.to_dict()
        for campo in CAMPOS_DATA:
            val = d.get(campo)
            if isinstance(val, date):
                d[campo] = val.isoformat()
        return d

    def _dict_to_servidor(self, raw: dict[str, Any], row_index: int) -> Servidor:
        srv = Servidor(
            row_index=row_index,
            id_servidor=self._normalize_str(raw.get("id_servidor")),
            perfil=self._normalize_str(raw.get("perfil")),
            nome=str(raw.get("nome") or "").strip().upper(),
            rg=self._normalize_str(raw.get("rg")),
            dig=self._normalize_str(raw.get("dig")),
            cpf=self._normalize_str(raw.get("cpf")),
            nascimento=parse_date(raw.get("nascimento")),
            idade=raw.get("idade"),
            sexo=self._normalize_str(raw.get("sexo")),
            raca_cor=self._normalize_str(raw.get("raca_cor")),
            deficiencia=self._normalize_str(raw.get("deficiencia")),
            deficiencia_tipo=self._normalize_str(raw.get("deficiencia_tipo")),
            deficiencia_detalhe=self._normalize_str(raw.get("deficiencia_detalhe")),
            deficiencia_multipla=self._normalize_str(raw.get("deficiencia_multipla")),
            deficiencia_multipla_descricao=self._normalize_str(raw.get("deficiencia_multipla_descricao")),
            escolaridade_grau=self._normalize_str(raw.get("escolaridade_grau")),
            escolaridade_situacao=self._normalize_str(raw.get("escolaridade_situacao")),
            quadro=self._normalize_str(raw.get("quadro")),
            cargo_funcao=self._normalize_str(raw.get("cargo_funcao")),
            cat=self._normalize_str(raw.get("cat")),
            di=self._normalize_str(raw.get("di")),
            rs_pv=self._normalize_str(raw.get("rs_pv")),
            faixa_nivel=self._normalize_str(raw.get("faixa_nivel")),
            tipo=self._normalize_str(raw.get("tipo")),
            data=parse_date(raw.get("data")),
            escola_sede=self._normalize_str(raw.get("escola_sede")),
            acumulacao=self._normalize_str(raw.get("acumulacao")),
            jornada=self._normalize_str(raw.get("jornada")),
            carga_horaria=self._normalize_str(raw.get("carga_horaria")),
            carga_suplementar=self._normalize_str(raw.get("carga_suplementar")),
            noturno=self._normalize_str(raw.get("noturno")),
            tipo_atribuicao=self._normalize_str(raw.get("tipo_atribuicao")),
            disciplina=self._normalize_str(raw.get("disciplina")),
            turma=self._normalize_str(raw.get("turma")),
            turno=self._normalize_str(raw.get("turno")),
            afastamento=self._normalize_str(raw.get("afastamento")),
            funcao=self._normalize_str(raw.get("funcao")),
            orgao=self._normalize_str(raw.get("orgao")),
            municipio=self._normalize_str(raw.get("municipio")),
            celular=self._normalize_str(raw.get("celular")),
            email_pessoal=self._normalize_str(raw.get("email_pessoal")),
            email_microsoft=self._normalize_str(raw.get("email_microsoft")),
            email_google=self._normalize_str(raw.get("email_google")),
            contato=self._normalize_str(raw.get("contato")),
            parentesco=self._normalize_str(raw.get("parentesco")),
            telefone=self._normalize_str(raw.get("telefone")),
            contato2=self._normalize_str(raw.get("contato2")),
            parentesco2=self._normalize_str(raw.get("parentesco2")),
            telefone2=self._normalize_str(raw.get("telefone2")),
            observacoes=self._normalize_str(raw.get("observacoes")),
            ativo=bool(raw.get("ativo", True)),
        )
        return aplicar_idade_calculada(srv)

    def _servidor_to_dict(self, srv: Servidor) -> dict[str, Any]:
        d: dict[str, Any] = {}
        if srv.id_servidor:
            d["id_servidor"] = srv.id_servidor
        for field in EDITABLE_FIELDS:
            val = getattr(srv, field, None)
            if field in CAMPOS_DATA:
                d[field] = date_to_iso(val if isinstance(val, date) else parse_date(val))
            else:
                d[field] = val
        d["ativo"] = srv.ativo
        return d

    def _dict_to_row_kwargs(self, registro: dict[str, Any]) -> dict[str, Any]:
        kwargs: dict[str, Any] = {}
        # Garante cpf_digitos alinhado ao CPF formatado
        if "cpf" in registro and "cpf_digitos" not in registro:
            digits = normalizar_cpf_digitos(registro.get("cpf"))
            registro = dict(registro)
            registro["cpf_digitos"] = digits if digits and len(digits) == 11 else None
        for col in _SERVIDOR_COLS:
            if col not in registro and col != "ativo":
                continue
            val = registro.get(col)
            if col in CAMPOS_DATA:
                kwargs[col] = parse_date(val)
            elif col == "ativo":
                kwargs[col] = bool(registro.get("ativo", True))
            elif col == "nome":
                kwargs[col] = str(val or "").strip()
            else:
                kwargs[col] = val
        if "nome" not in kwargs:
            kwargs["nome"] = ""
        if "ativo" not in kwargs:
            kwargs["ativo"] = True
        return kwargs

    def cpf_em_uso(self, cpf_digitos: str, *, excluir_id: str | None = None) -> bool:
        """True se outro servidor ativo já usa este CPF (11 dígitos)."""
        digits = (cpf_digitos or "").strip()
        if not digits or len(digits) != 11:
            return False
        with session_scope() as session:
            stmt = select(ServidorRow.id_servidor).where(
                ServidorRow.ativo.is_(True),
                ServidorRow.cpf_digitos == digits,
            )
            if excluir_id:
                stmt = stmt.where(ServidorRow.id_servidor != excluir_id)
            return session.scalars(stmt).first() is not None

    def contar(self, *, apenas_ativos: bool | None = None) -> int:
        with session_scope() as session:
            stmt = select(ServidorRow.id_servidor)
            if apenas_ativos is True:
                stmt = stmt.where(ServidorRow.ativo.is_(True))
            elif apenas_ativos is False:
                stmt = stmt.where(ServidorRow.ativo.is_(False))
            return len(session.scalars(stmt).all())

    def preview_importacao_excel(self, excel_service) -> dict[str, Any]:
        """Contagens e avisos antes de restaurar do Excel."""
        servidores = excel_service.get_all(apenas_ativos=False)
        cpfs: dict[str, int] = {}
        for srv in servidores:
            digits = normalizar_cpf_digitos(srv.cpf)
            if digits and len(digits) == 11:
                cpfs[digits] = cpfs.get(digits, 0) + 1
        duplicados = sum(1 for n in cpfs.values() if n > 1)
        return {
            "excel_total": len(servidores),
            "excel_ativos": sum(1 for s in servidores if s.ativo),
            "db_total": self.contar(apenas_ativos=None),
            "db_ativos": self.contar(apenas_ativos=True),
            "cpf_duplicados_excel": duplicados,
        }

    def _load_rows(
        self,
        *,
        apenas_ativos: bool | None = None,
        columns: Sequence | None = None,
    ) -> list[ServidorRow]:
        stmt = select(ServidorRow).order_by(ServidorRow.id_servidor)
        if apenas_ativos is True:
            stmt = stmt.where(ServidorRow.ativo.is_(True))
        elif apenas_ativos is False:
            stmt = stmt.where(ServidorRow.ativo.is_(False))
        if columns:
            stmt = stmt.options(load_only(*columns))
        with session_scope() as session:
            rows = list(session.scalars(stmt).all())
            session.expunge_all()
            return rows

    @staticmethod
    def _servidor_from_loaded_row(row: ServidorRow, row_index: int, fields: Sequence[str]) -> Servidor:
        kwargs: dict[str, Any] = {"row_index": row_index, "ativo": True}
        for field in fields:
            if field == "ativo":
                kwargs["ativo"] = bool(getattr(row, "ativo", True))
            elif field == "nome":
                kwargs["nome"] = str(getattr(row, "nome", "") or "").strip().upper()
            elif field == "nascimento":
                kwargs["nascimento"] = getattr(row, "nascimento", None)
            else:
                val = getattr(row, field, None)
                kwargs[field] = normalizar_texto(val) if isinstance(val, str) or val is None else val
        return Servidor(**kwargs)

    def is_read_only(self) -> bool:
        return False

    def ensure_writable(self) -> None:
        return None

    def get_all(self, apenas_ativos: bool = True) -> list[Servidor]:
        key = f"all:{apenas_ativos}"
        cached = self._cache_get(key)
        if cached is not None:
            return cached
        servidores = []
        rows = self._load_rows(apenas_ativos=True if apenas_ativos else None)
        for i, row in enumerate(rows):
            if not row.nome:
                continue
            servidores.append(self._dict_to_servidor(self._row_to_legacy_dict(row), DATA_START_ROW + i))
        return self._cache_set(key, servidores)

    def list_for_consulta(self, visao: str = "ativos") -> list[Servidor]:
        """Lista otimizada para a tela de consulta (colunas essenciais + filtro SQL)."""
        key = f"consulta:{visao}"
        cached = self._cache_get(key)
        if cached is not None:
            return cached
        if visao == "inativos":
            rows = self._load_rows(apenas_ativos=False, columns=_COLS_LISTAGEM)
        elif visao == "todos":
            rows = self._load_rows(apenas_ativos=None, columns=_COLS_LISTAGEM)
        else:
            rows = self._load_rows(apenas_ativos=True, columns=_COLS_LISTAGEM)
        fields = ("id_servidor", "nome", "rg", "dig", "cpf", "perfil", "cargo_funcao", "cat", "ativo")
        servidores = [
            self._servidor_from_loaded_row(row, DATA_START_ROW + i, fields)
            for i, row in enumerate(rows)
            if (row.nome or "").strip()
        ]
        return self._cache_set(key, servidores)

    def list_for_aniversariantes(self) -> list[Servidor]:
        key = "aniversariantes"
        cached = self._cache_get(key)
        if cached is not None:
            return cached
        rows = self._load_rows(apenas_ativos=True, columns=_COLS_ANIVERSARIO)
        fields = ("id_servidor", "nome", "nascimento", "perfil", "cargo_funcao", "ativo")
        servidores = [
            self._servidor_from_loaded_row(row, DATA_START_ROW + i, fields)
            for i, row in enumerate(rows)
            if (row.nome or "").strip() and row.nascimento
        ]
        return self._cache_set(key, servidores)

    def list_docentes(self) -> list[Servidor]:
        key = "docentes"
        cached = self._cache_get(key)
        if cached is not None:
            return cached
        rows = self._load_rows(apenas_ativos=True, columns=_COLS_DOCENTE)
        fields = ("id_servidor", "nome", "perfil", "cargo_funcao", "ativo")
        servidores = [
            self._servidor_from_loaded_row(row, DATA_START_ROW + i, fields)
            for i, row in enumerate(rows)
            if (row.nome or "").strip()
        ]
        docentes = [s for s in servidores if s.is_docente]
        docentes.sort(key=lambda s: s.nome)
        return self._cache_set(key, docentes)

    def list_for_dashboard(self) -> list[Servidor]:
        """Colunas usadas nos KPIs/gráficos — bem mais leve que get_all()."""
        key = "dashboard"
        cached = self._cache_get(key)
        if cached is not None:
            return cached
        rows = self._load_rows(apenas_ativos=True, columns=_COLS_DASHBOARD)
        fields = (
            "id_servidor", "nome", "perfil", "cargo_funcao", "cat", "ativo",
            "sexo", "tipo", "nascimento", "raca_cor", "deficiencia",
            "deficiencia_tipo", "escolaridade_grau", "turno",
        )
        servidores = [
            self._servidor_from_loaded_row(row, DATA_START_ROW + i, fields)
            for i, row in enumerate(rows)
            if (row.nome or "").strip()
        ]
        return self._cache_set(key, servidores)

    def list_for_livro_ponto(self) -> list[Servidor]:
        key = "livro"
        cached = self._cache_get(key)
        if cached is not None:
            return cached
        rows = self._load_rows(apenas_ativos=True, columns=_COLS_LIVRO)
        fields = (
            "id_servidor", "nome", "rg", "dig", "cpf", "perfil", "cargo_funcao",
            "cat", "faixa_nivel", "jornada", "carga_horaria", "carga_suplementar",
            "noturno", "tipo_atribuicao", "disciplina", "turma", "turno",
            "escola_sede", "ativo",
        )
        servidores = [
            self._servidor_from_loaded_row(row, DATA_START_ROW + i, fields)
            for i, row in enumerate(rows)
            if (row.nome or "").strip()
        ]
        return self._cache_set(key, servidores)

    def list_for_gerencial(self) -> list[Servidor]:
        key = "gerencial"
        cached = self._cache_get(key)
        if cached is not None:
            return cached
        rows = self._load_rows(apenas_ativos=True, columns=_COLS_GERENCIAL)
        fields = (
            "id_servidor", "nome", "perfil", "cargo_funcao", "celular",
            "email_pessoal", "email_microsoft", "contato", "parentesco",
            "telefone", "contato2", "parentesco2", "telefone2",
            "disciplina", "turma", "turno", "ativo",
        )
        servidores = [
            self._servidor_from_loaded_row(row, DATA_START_ROW + i, fields)
            for i, row in enumerate(rows)
            if (row.nome or "").strip()
        ]
        return self._cache_set(key, servidores)

    def busca_rapida(self, q: str, *, limite: int = 40) -> list[Servidor]:
        """Busca por nome/CPF/ID sem carregar o cadastro inteiro."""
        termo = (q or "").strip()
        if not termo:
            return []
        like = f"%{termo}%"
        stmt = (
            select(ServidorRow)
            .options(load_only(*_COLS_BUSCA))
            .where(
                ServidorRow.ativo.is_(True),
                or_(
                    ServidorRow.nome.ilike(like),
                    ServidorRow.id_servidor.ilike(like),
                    ServidorRow.cpf.ilike(like),
                ),
            )
            .order_by(ServidorRow.nome)
            .limit(limite)
        )
        with session_scope() as session:
            rows = list(session.scalars(stmt).all())
            session.expunge_all()
        fields = (
            "id_servidor", "nome", "cpf", "rg", "dig", "perfil",
            "cargo_funcao", "cat", "quadro", "nascimento", "escola_sede", "ativo",
        )
        return [
            self._servidor_from_loaded_row(row, DATA_START_ROW + i, fields)
            for i, row in enumerate(rows)
            if (row.nome or "").strip()
        ]

    def get_by_id(self, id_servidor: str) -> Servidor | None:
        with session_scope() as session:
            row = session.get(ServidorRow, id_servidor)
            if row is None:
                return None
            data = self._row_to_legacy_dict(row)
        return self._dict_to_servidor(data, DATA_START_ROW)

    def get_by_row(self, row_index: int) -> Servidor | None:
        idx = row_index - DATA_START_ROW
        rows = self._load_rows(apenas_ativos=None)
        if idx < 0 or idx >= len(rows):
            return None
        return self._dict_to_servidor(self._row_to_legacy_dict(rows[idx]), row_index)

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
            body, dig_busca = parse_rg_completo(rg)
            term_rg = body or re.sub(r"\D", "", str(rg).strip())
            resultados = []
            for s in results:
                if not s.rg:
                    continue
                if str(s.rg) != term_rg:
                    continue
                if dig_busca and s.dig and s.dig.upper() != dig_busca.upper():
                    continue
                resultados.append(s)
            return resultados
        if termo:
            t = termo.upper()
            return [s for s in results if t in (s.nome or "").upper()]
        return results

    def get_listas(self) -> dict[str, list[str]]:
        from app.services.lista_service import get_lista_service

        return get_lista_service().montar_listas_formulario(servidor_service=self)

    def get_listas_cargo(self) -> dict[str, list[str]]:
        """Listas leves (só cargo) para módulos que não precisam do Pedagógico."""
        from app.services.lista_service import get_lista_service

        return get_lista_service().montar_listas_cargo()

    def get_next_id(self) -> str:
        max_num = 0
        with session_scope() as session:
            ids = session.scalars(select(ServidorRow.id_servidor)).all()
        for sid in ids:
            if not sid:
                continue
            m = re.search(r"SERV-(\d+)", sid)
            if m:
                max_num = max(max_num, int(m.group(1)))
        return format_servidor_id(max_num + 1)

    def _apos_alteracao_dados(self) -> None:
        """Na nuvem o disco é efêmero — não bloqueia o request com export Excel."""
        if self.settings.is_cloud_runtime:
            return
        self.backup_service.marcar_excel_pendente()
        self.backup_service.criar_backup_excel_se_pendente()

    def _backup_antes_escrita(self) -> None:
        if self.settings.is_cloud_runtime:
            return
        self.backup_service.criar_backup_dados()

    def create(self, data: dict[str, Any]) -> Servidor:
        self._backup_antes_escrita()
        data = self._aplicar_formatos(data)
        novo_id = data.get("id_servidor") or self.get_next_id()
        registro = {k: None for k in EDITABLE_FIELDS}
        for k in EDITABLE_FIELDS:
            if k in data:
                registro[k] = data.get(k)
        registro["id_servidor"] = novo_id
        registro["ativo"] = bool(data.get("ativo", True))
        kwargs = self._dict_to_row_kwargs(registro)
        with session_scope() as session:
            session.add(ServidorRow(**kwargs))
        self.invalidar_cache()
        self._apos_alteracao_dados()
        logger.info(f"Servidor criado: {novo_id}")
        srv = self.get_by_id(novo_id)
        assert srv is not None
        return srv

    def update(self, id_servidor: str, data: dict[str, Any]) -> Servidor:
        from app.core.constants import CAMPOS_EMERGENCIA, CAMPOS_PESSOAIS_EXTRA

        self._backup_antes_escrita()
        data = self._aplicar_formatos(data)
        with session_scope() as session:
            row = session.get(ServidorRow, id_servidor)
            if row is None:
                raise ValueError(f"Servidor não encontrado: {id_servidor}")
            registro = self._row_to_legacy_dict(row)
            campos_ok = set(EDITABLE_FIELDS) | set(CAMPOS_EMERGENCIA) | set(CAMPOS_PESSOAIS_EXTRA)
            for k, v in data.items():
                if k in campos_ok:
                    if k in CAMPOS_DATA:
                        registro[k] = date_to_iso(parse_date(v))
                    else:
                        registro[k] = v
            for campo in (*CAMPOS_EMERGENCIA, *CAMPOS_PESSOAIS_EXTRA):
                if campo not in registro:
                    registro[campo] = data.get(campo)
            if "ativo" in data:
                registro["ativo"] = bool(data["ativo"])
            kwargs = self._dict_to_row_kwargs(registro)
            for col, val in kwargs.items():
                if col == "id_servidor":
                    continue
                setattr(row, col, val)
            if "ativo" in data:
                row.ativo = bool(data["ativo"])
        self.invalidar_cache()
        self._apos_alteracao_dados()
        srv = self.get_by_id(id_servidor)
        assert srv is not None
        return srv

    def update_by_row(self, row_index: int, data: dict[str, Any]) -> Servidor:
        srv = self.get_by_row(row_index)
        if not srv or not srv.id_servidor:
            raise ValueError(f"Linha não encontrada: {row_index}")
        return self.update(srv.id_servidor, data)

    def delete_logical(self, id_servidor: str) -> bool:
        if self.get_by_id(id_servidor) is None:
            return False
        self._backup_antes_escrita()
        with session_scope() as session:
            row = session.get(ServidorRow, id_servidor)
            if row is None:
                return False
            row.ativo = False
        self.invalidar_cache()
        self._apos_alteracao_dados()
        return True

    def restore(self, id_servidor: str) -> bool:
        if self.get_by_id(id_servidor) is None:
            return False
        self._backup_antes_escrita()
        with session_scope() as session:
            row = session.get(ServidorRow, id_servidor)
            if row is None:
                return False
            row.ativo = True
        self.invalidar_cache()
        self._apos_alteracao_dados()
        return True

    def importar_do_excel(self, excel_service, *, confirmar: bool = False) -> int:
        """Importa servidores do Excel para o banco (restauração de emergência)."""
        if not confirmar:
            raise ValueError("Confirmação obrigatória: digite RESTAURAR para confirmar")
        servidores = excel_service.get_all(apenas_ativos=False)
        registros = []
        for i, srv in enumerate(servidores):
            d = self._servidor_to_dict(srv)
            if not d.get("id_servidor"):
                d["id_servidor"] = format_servidor_id(i + 1)
            d["ativo"] = srv.ativo
            registros.append(self._aplicar_formatos(d))
        self._backup_antes_escrita()
        with session_scope() as session:
            session.execute(delete(ServidorRow))
            for reg in registros:
                session.add(ServidorRow(**self._dict_to_row_kwargs(reg)))
        self.invalidar_cache()
        self._apos_alteracao_dados()
        logger.info(f"Importados {len(registros)} servidores do Excel")
        return len(registros)

    def export_to_excel_bytes(self) -> bytes:
        import io

        import pandas as pd

        df = pd.DataFrame([s.to_dict() for s in self.get_all(apenas_ativos=False)])
        buffer = io.BytesIO()
        df.to_excel(buffer, index=False, engine="openpyxl")
        buffer.seek(0)
        return buffer.read()


_servidor_service: ServidorService | None = None


def get_servidor_service() -> ServidorService:
    global _servidor_service
    if _servidor_service is None:
        _servidor_service = ServidorService()
    return _servidor_service
