"""Serviço Vantagens Funcionais — ATS, LP e parâmetros (PostgreSQL/JSONB)."""

from __future__ import annotations

import re
from datetime import datetime

from app.core.timeutil import now_br, stamp_br
from pathlib import Path
from typing import Any, Literal

import openpyxl
from loguru import logger
from openpyxl.styles import Alignment, Font
from sqlalchemy import delete, select

from app.core.config import Settings, get_settings
from app.core.dates import date_to_iso, parse_date
from app.core.formatters import formatar_cpf, formatar_data, normalizar_cpf_digitos
from app.core.ttl_cache import TtlCache
from app.db.models import (
    VantagensAts,
    VantagensHistoricoCalculo,
    VantagensIntercorrencia,
    VantagensLp,
    VantagensParametros,
)
from app.db.session import session_scope
from app.schemas.vantagens_funcionais import NUMERO_ATS_OPCOES, normalizar_numero_ats
from app.services.backup_service import BackupService
from app.services.vantagens_calculo import calcular_previsao

TipoVantagem = Literal["ats", "lp"]
ABAS = ("painel", "ats", "lp", "parametros")
_VF_CACHE = TtlCache(300.0)


def _default_parametros() -> dict[str, Any]:
    return {
        "ats_anos": 5,
        "lp_anos": 5,
        "limiar_alerta_dias": 90,
    }


def _default_data() -> dict[str, list]:
    return {"ats": [], "lp": [], "intercorrencias": [], "historico_calculo": []}


def _payload_sem_id(reg: dict) -> dict:
    data = dict(reg)
    data.pop("id", None)
    return data


class VantagensFuncionaisService:
    """CRUD e recálculo isolados — remoção do módulo não afeta outros services."""

    def __init__(self, settings: Settings | None = None, *, seed: bool = False):
        self.settings = settings or get_settings()
        self.backup_service = BackupService(self.settings)
        self._seeded = False
        if seed:
            self.ensure_seed()

    def ensure_seed(self) -> None:
        if self._seeded:
            return
        with session_scope() as session:
            if session.get(VantagensParametros, 1) is None:
                p = _default_parametros()
                session.add(
                    VantagensParametros(
                        id=1,
                        ats_anos=p["ats_anos"],
                        lp_anos=p["lp_anos"],
                        limiar_alerta_dias=p["limiar_alerta_dias"],
                    )
                )
        self._seeded = True

    def invalidar_cache(self) -> None:
        _VF_CACHE.clear()

    def get_parametros(self) -> dict:
        self.ensure_seed()
        cached = _VF_CACHE.get("params")
        if cached is not None:
            return dict(cached)
        with session_scope() as session:
            row = session.get(VantagensParametros, 1)
            if row is None:
                params = _default_parametros()
            else:
                params = row.to_dict()
        return dict(_VF_CACHE.set("params", params))

    def _load_core(self, *, use_cache: bool = True) -> dict:
        """ATS/LP/intercorrências — sem histórico (histórico é sob demanda)."""
        self.ensure_seed()
        if use_cache:
            cached = _VF_CACHE.get("core")
            if cached is not None:
                return cached
        data = {"ats": [], "lp": [], "intercorrencias": []}
        with session_scope() as session:
            data["ats"] = [r.to_dict() for r in session.scalars(select(VantagensAts)).all()]
            data["lp"] = [r.to_dict() for r in session.scalars(select(VantagensLp)).all()]
            data["intercorrencias"] = [
                {"id": r.id, **(r.payload or {})}
                for r in session.scalars(select(VantagensIntercorrencia)).all()
            ]
        if use_cache:
            _VF_CACHE.set("core", data)
        return data

    def _load_data(self, *, use_cache: bool = True) -> dict:
        """Carga completa (inclui histórico) — usada em escrita/recalc."""
        core = self._load_core(use_cache=use_cache)
        data = {
            "ats": list(core["ats"]),
            "lp": list(core["lp"]),
            "intercorrencias": list(core["intercorrencias"]),
            "historico_calculo": [],
        }
        with session_scope() as session:
            data["historico_calculo"] = [
                dict(r.payload or {})
                for r in session.scalars(
                    select(VantagensHistoricoCalculo).order_by(VantagensHistoricoCalculo.id.desc())
                ).all()
            ]
        return data

    def _ats_calculados(self) -> list[dict]:
        cached = _VF_CACHE.get("ats_calc")
        if cached is not None:
            return cached
        params = self.get_parametros()
        itens = [
            self._aplicar_calculo_ats(dict(x), params=params)
            for x in self._load_core()["ats"]
        ]
        return _VF_CACHE.set("ats_calc", itens)

    def _lp_calculados(self) -> list[dict]:
        cached = _VF_CACHE.get("lp_calc")
        if cached is not None:
            return cached
        params = self.get_parametros()
        itens = [
            self._aplicar_calculo_lp(dict(x), params=params)
            for x in self._load_core()["lp"]
        ]
        return _VF_CACHE.set("lp_calc", itens)

    def _save_data(self, data: dict) -> None:
        with session_scope() as session:
            session.execute(delete(VantagensAts))
            session.execute(delete(VantagensLp))
            session.execute(delete(VantagensIntercorrencia))
            session.execute(delete(VantagensHistoricoCalculo))
            for item in data.get("ats", []):
                rid = str(item.get("id") or "")
                if not rid:
                    continue
                session.add(VantagensAts(id=rid, payload=_payload_sem_id(item)))
            for item in data.get("lp", []):
                rid = str(item.get("id") or "")
                if not rid:
                    continue
                session.add(VantagensLp(id=rid, payload=_payload_sem_id(item)))
            for item in data.get("intercorrencias", []):
                rid = str(item.get("id") or "")
                if not rid:
                    continue
                session.add(VantagensIntercorrencia(id=rid, payload=_payload_sem_id(item)))
            for item in (data.get("historico_calculo") or [])[:2000]:
                session.add(VantagensHistoricoCalculo(payload=dict(item)))
        self.invalidar_cache()

    def _save_params(self, params: dict) -> None:
        with session_scope() as session:
            row = session.get(VantagensParametros, 1)
            if row is None:
                row = VantagensParametros(id=1)
                session.add(row)
            row.ats_anos = int(params["ats_anos"])
            row.lp_anos = int(params["lp_anos"])
            row.limiar_alerta_dias = int(params["limiar_alerta_dias"])
        self.invalidar_cache()

    def salvar_parametros(self, ats_anos: int, lp_anos: int, limiar_alerta_dias: int = 90) -> dict:
        params = self.get_parametros()
        params["ats_anos"] = int(ats_anos)
        params["lp_anos"] = int(lp_anos)
        params["limiar_alerta_dias"] = int(limiar_alerta_dias)
        self._save_params(params)
        self.recalcular_todos()
        self._apos_alteracao()
        return params

    def opcoes_numero_ats(self) -> tuple[str, ...]:
        return NUMERO_ATS_OPCOES

    def _apos_alteracao(self) -> None:
        self.invalidar_cache()
        try:
            self.backup_service.criar_backup_dados()
        except Exception as exc:
            logger.warning(f"Backup Vantagens Funcionais: {exc}")

    def _next_id(self, prefix: str) -> str:
        return self._next_id_from(self._load_core(), prefix)

    @staticmethod
    def _periodo_lp_campos(payload: dict) -> tuple[str, str, str]:
        ini = parse_date(payload.get("data_ultima_lp_inicio") or payload.get("data_ultima_lp"))
        fim = parse_date(payload.get("data_ultima_lp_fim") or payload.get("data_ultima_lp"))
        if not ini or not fim:
            raise ValueError("Informe o período da última LP (início e término)")
        if fim < ini:
            raise ValueError("Término da LP anterior ao início")
        return date_to_iso(ini) or "", date_to_iso(fim) or "", date_to_iso(fim) or ""

    @staticmethod
    def _enriquecer_periodo_lp(reg: dict) -> dict:
        out = dict(reg)
        ini = out.get("data_ultima_lp_inicio") or out.get("data_ultima_lp") or ""
        fim = out.get("data_ultima_lp_fim") or out.get("data_ultima_lp") or ""
        out["data_ultima_lp_inicio"] = ini
        out["data_ultima_lp_fim"] = fim
        if fim:
            out["data_ultima_lp"] = fim
        elif ini:
            out["data_ultima_lp"] = ini
        if ini and fim and ini != fim:
            out["periodo_lp"] = f"{formatar_data(ini) or ini} — {formatar_data(fim) or fim}"
        else:
            out["periodo_lp"] = formatar_data(fim or ini) or (fim or ini or "—")
        return out

    def _aplicar_calculo_ats(self, reg: dict, *, params: dict | None = None) -> dict:
        params = params if params is not None else self.get_parametros()
        base = parse_date(reg.get("data_ultimo_ats"))
        if not base:
            reg.update({
                "previsao_original": "",
                "proxima_prevista": "",
                "dias_restantes": None,
                "dias_impacto": 0,
                "situacao": "—",
            })
            return reg
        try:
            reg["numero_ats"] = normalizar_numero_ats(str(reg.get("numero_ats") or "1"))
        except ValueError:
            pass
        calc = calcular_previsao(
            base,
            int(params.get("ats_anos", 5)),
            0,
            limiar_proximo=int(params.get("limiar_alerta_dias", 90)),
            tipo="ats",
        )
        reg.update(calc)
        return reg

    def _aplicar_calculo_lp(self, reg: dict, *, params: dict | None = None) -> dict:
        params = params if params is not None else self.get_parametros()
        reg = self._enriquecer_periodo_lp(reg)
        base = parse_date(reg.get("data_ultima_lp"))
        if not base:
            reg.update({
                "previsao_original": "",
                "proxima_prevista": "",
                "dias_restantes": None,
                "dias_impacto": 0,
                "situacao": "—",
            })
            return reg
        calc = calcular_previsao(
            base,
            int(params.get("lp_anos", 5)),
            0,
            limiar_proximo=int(params.get("limiar_alerta_dias", 90)),
            tipo="lp",
        )
        reg.update(calc)
        return reg

    def _next_id_from(self, data: dict, prefix: str) -> str:
        todos = (
            data.get("ats", [])
            + data.get("lp", [])
            + data.get("intercorrencias", [])
        )
        hoje = now_br().strftime("%Y%m%d")
        base = f"{prefix}-{hoje}-"
        max_n = 0
        for item in todos:
            mid = str(item.get("id") or "")
            if mid.startswith(base):
                try:
                    max_n = max(max_n, int(mid.rsplit("-", 1)[-1]))
                except ValueError:
                    continue
        return f"{base}{max_n + 1:04d}"

    def recalcular_todos(self) -> None:
        data = self._load_data()
        params = self.get_parametros()
        data["ats"] = [self._aplicar_calculo_ats(dict(x), params=params) for x in data["ats"]]
        data["lp"] = [self._aplicar_calculo_lp(dict(x), params=params) for x in data["lp"]]
        self._save_data(data)

    def listar_ats(self, *, q: str = "") -> list[dict]:
        return self._filtrar([dict(x) for x in self._ats_calculados()], q)

    def get_ats(self, id_reg: str) -> dict | None:
        with session_scope() as session:
            row = session.get(VantagensAts, id_reg)
            if row is None:
                return None
            return self._aplicar_calculo_ats(row.to_dict())

    def create_ats(self, payload: dict, *, usuario: str) -> dict:
        now = now_br()
        reg = {
            "id": self._next_id("VF-ATS"),
            "nome": str(payload.get("nome") or "").strip().upper(),
            "cpf": formatar_cpf(payload.get("cpf")) or "",
            "cargo_funcao": str(payload.get("cargo_funcao") or "").strip(),
            "data_ultimo_ats": date_to_iso(parse_date(payload.get("data_ultimo_ats"))) or "",
            "numero_ats": normalizar_numero_ats(str(payload.get("numero_ats") or "")),
            "observacoes": str(payload.get("observacoes") or "").strip(),
            "usuario": usuario,
            "criado_em": now.strftime("%d/%m/%Y %H:%M:%S"),
            "atualizado_em": now.strftime("%d/%m/%Y %H:%M:%S"),
        }
        if not reg["data_ultimo_ats"]:
            raise ValueError("Data do último ATS inválida")
        reg = self._aplicar_calculo_ats(reg)
        with session_scope() as session:
            session.add(VantagensAts(id=reg["id"], payload=_payload_sem_id(reg)))
        self._apos_alteracao()
        return reg

    def update_ats(self, id_reg: str, payload: dict, *, usuario: str) -> dict:
        with session_scope() as session:
            row = session.get(VantagensAts, id_reg)
            if row is None:
                raise ValueError("Registro ATS não encontrado")
            ant = row.to_dict()
            reg = {
                **ant,
                "nome": str(payload.get("nome") or "").strip().upper(),
                "cpf": formatar_cpf(payload.get("cpf")) or "",
                "cargo_funcao": str(payload.get("cargo_funcao") or "").strip(),
                "data_ultimo_ats": date_to_iso(parse_date(payload.get("data_ultimo_ats"))) or "",
                "numero_ats": normalizar_numero_ats(str(payload.get("numero_ats") or "")),
                "observacoes": str(payload.get("observacoes") or "").strip(),
                "atualizado_em": stamp_br(),
                "atualizado_por": usuario,
            }
            reg.pop("matricula", None)
            if not reg["data_ultimo_ats"]:
                raise ValueError("Data do último ATS inválida")
            reg = self._aplicar_calculo_ats(reg)
            row.payload = _payload_sem_id(reg)
        self._apos_alteracao()
        return reg

    def delete_ats(self, id_reg: str) -> bool:
        with session_scope() as session:
            row = session.get(VantagensAts, id_reg)
            if row is None:
                return False
            session.delete(row)
        self._apos_alteracao()
        return True

    def listar_lp(self, *, q: str = "") -> list[dict]:
        return self._filtrar([dict(x) for x in self._lp_calculados()], q)

    def get_lp(self, id_reg: str) -> dict | None:
        with session_scope() as session:
            row = session.get(VantagensLp, id_reg)
            if row is None:
                return None
            return self._aplicar_calculo_lp(row.to_dict())

    def create_lp(self, payload: dict, *, usuario: str) -> dict:
        now = now_br()
        ini, fim, base = self._periodo_lp_campos(payload)
        reg = {
            "id": self._next_id("VF-LP"),
            "nome": str(payload.get("nome") or "").strip().upper(),
            "cpf": formatar_cpf(payload.get("cpf")) or "",
            "cargo_funcao": str(payload.get("cargo_funcao") or "").strip(),
            "data_ultima_lp_inicio": ini,
            "data_ultima_lp_fim": fim,
            "data_ultima_lp": base,
            "numero_lp": str(payload.get("numero_lp") or "").strip(),
            "observacoes": str(payload.get("observacoes") or "").strip(),
            "usuario": usuario,
            "criado_em": now.strftime("%d/%m/%Y %H:%M:%S"),
            "atualizado_em": now.strftime("%d/%m/%Y %H:%M:%S"),
        }
        reg = self._aplicar_calculo_lp(reg)
        with session_scope() as session:
            session.add(VantagensLp(id=reg["id"], payload=_payload_sem_id(reg)))
        self._apos_alteracao()
        return reg

    def update_lp(self, id_reg: str, payload: dict, *, usuario: str) -> dict:
        with session_scope() as session:
            row = session.get(VantagensLp, id_reg)
            if row is None:
                raise ValueError("Registro LP não encontrado")
            ant = row.to_dict()
            ini, fim, base = self._periodo_lp_campos(payload)
            reg = {
                **ant,
                "nome": str(payload.get("nome") or "").strip().upper(),
                "cpf": formatar_cpf(payload.get("cpf")) or "",
                "cargo_funcao": str(payload.get("cargo_funcao") or "").strip(),
                "data_ultima_lp_inicio": ini,
                "data_ultima_lp_fim": fim,
                "data_ultima_lp": base,
                "numero_lp": str(payload.get("numero_lp") or "").strip(),
                "observacoes": str(payload.get("observacoes") or "").strip(),
                "atualizado_em": stamp_br(),
                "atualizado_por": usuario,
            }
            reg = self._aplicar_calculo_lp(reg)
            row.payload = _payload_sem_id(reg)
        self._apos_alteracao()
        return reg

    def delete_lp(self, id_reg: str) -> bool:
        with session_scope() as session:
            row = session.get(VantagensLp, id_reg)
            if row is None:
                return False
            session.delete(row)
        self._apos_alteracao()
        return True

    def listar_historico(self, *, q: str = "", limite: int = 200) -> list[dict]:
        """Carrega só o histórico necessário (LIMIT no banco)."""
        limite = max(1, min(int(limite or 200), 2000))
        with session_scope() as session:
            rows = session.scalars(
                select(VantagensHistoricoCalculo)
                .order_by(VantagensHistoricoCalculo.id.desc())
                .limit(limite)
            ).all()
            itens = [dict(r.payload or {}) for r in rows]
        return self._filtrar(itens, q)

    def painel(self) -> dict[str, Any]:
        limiar = int(self.get_parametros().get("limiar_alerta_dias", 90))
        ats = self.listar_ats()
        lp = self.listar_lp()

        def bucket(itens: list[dict], dias: int) -> list[dict]:
            out = []
            for x in itens:
                dr = x.get("dias_restantes")
                if dr is None:
                    continue
                if 0 <= int(dr) <= dias:
                    out.append(x)
            return out

        def vencidos(itens: list[dict]) -> list[dict]:
            out = []
            for x in itens:
                dr = x.get("dias_restantes")
                if dr is not None and int(dr) < 0:
                    out.append(x)
            return out

        def adquiridos_lp(itens: list[dict]) -> list[dict]:
            return [x for x in itens if x.get("situacao") == "Adquirida"]

        ats_vencidos_lista = vencidos(ats)
        lp_adquiridas_lista = adquiridos_lp(lp)
        ats_a_vencer = sum(
            1 for x in ats
            if x.get("dias_restantes") is not None and 0 <= int(x["dias_restantes"]) <= limiar
        )
        lp_a_vencer = sum(
            1 for x in lp
            if x.get("dias_restantes") is not None and 0 < int(x["dias_restantes"]) <= limiar
        )
        total_ats = len(ats)
        total_lp = len(lp)

        return {
            "limiar_alerta_dias": limiar,
            "ats_30": bucket(ats, 30),
            "ats_60": bucket(ats, 60),
            "ats_90": bucket(ats, 90),
            "ats_vencidos_lista": ats_vencidos_lista,
            "lp_30": bucket(lp, 30),
            "lp_60": bucket(lp, 60),
            "lp_90": bucket(lp, 90),
            "lp_adquiridas_lista": lp_adquiridas_lista,
            "indicadores": {
                "ats_vencidos": len(ats_vencidos_lista),
                "ats_a_vencer": ats_a_vencer,
                "ats_em_andamento": max(0, total_ats - len(ats_vencidos_lista) - ats_a_vencer),
                "lp_adquiridas": len(lp_adquiridas_lista),
                "lp_a_vencer": lp_a_vencer,
                "lp_em_andamento": max(0, total_lp - len(lp_adquiridas_lista) - lp_a_vencer),
                "total_ats": total_ats,
                "total_lp": total_lp,
            },
        }

    def contar(self) -> dict[str, int]:
        data = self._load_core()
        return {"ats": len(data["ats"]), "lp": len(data["lp"])}

    @staticmethod
    def _filtrar(itens: list[dict], q: str) -> list[dict]:
        q_norm = (q or "").strip().upper()
        q_digits = re.sub(r"\D", "", q or "")
        if not q_norm and not q_digits:
            return itens
        out = []
        for item in itens:
            nome = (item.get("nome") or "").upper()
            cpf_d = normalizar_cpf_digitos(item.get("cpf"))
            if (q_norm and q_norm in nome) or (q_digits and q_digits in cpf_d):
                out.append(item)
        return out

    def exportar_excel(self, destino: Path, aba: str = "ats", *, q: str = "") -> Path:
        if aba == "lp":
            itens = self.listar_lp(q=q)
            headers = [
                "ID", "Nome", "CPF", "Cargo", "LP início", "LP término", "Nº LP",
                "Próxima prevista", "Dias restantes", "Situação", "Usuário",
            ]
            rows = [[
                x.get("id"), x.get("nome"), x.get("cpf"), x.get("cargo_funcao"),
                x.get("data_ultima_lp_inicio"), x.get("data_ultima_lp_fim"), x.get("numero_lp"),
                x.get("proxima_prevista"), x.get("dias_restantes"), x.get("situacao"), x.get("usuario"),
            ] for x in itens]
            titulo = "Licenca-Premio"
        else:
            itens = self.listar_ats(q=q)
            headers = [
                "ID", "Nome", "CPF", "Cargo", "Último ATS", "Nº ATS",
                "Próxima prevista", "Dias restantes", "Situação", "Usuário",
            ]
            rows = [[
                x.get("id"), x.get("nome"), x.get("cpf"), x.get("cargo_funcao"),
                x.get("data_ultimo_ats"), x.get("numero_ats"), x.get("proxima_prevista"),
                x.get("dias_restantes"), x.get("situacao"), x.get("usuario"),
            ] for x in itens]
            titulo = "ATS"
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = titulo[:31]
        ws.append(headers)
        for cell in ws[1]:
            cell.font = Font(bold=True)
            cell.alignment = Alignment(horizontal="center")
        for row in rows:
            ws.append(row)
        destino.parent.mkdir(parents=True, exist_ok=True)
        wb.save(destino)
        wb.close()
        return destino


_svc: VantagensFuncionaisService | None = None


def get_vantagens_funcionais_service() -> VantagensFuncionaisService:
    global _svc
    if _svc is None:
        _svc = VantagensFuncionaisService()
    return _svc
