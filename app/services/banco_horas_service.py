"""Serviço Banco de Horas — persistência PostgreSQL/JSONB."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

import openpyxl
from loguru import logger
from openpyxl.styles import Alignment, Font
from sqlalchemy import delete, select

from app.core.config import Settings, get_settings
from app.core.dates import date_to_iso, parse_date
from app.core.formatters import formatar_cpf, normalizar_cpf_digitos
from app.core.ttl_cache import TtlCache
from app.db.models import BancoHorasConta, BancoHorasMovimento
from app.db.session import session_scope
from app.services.backup_service import BackupService
from app.services.banco_horas_tempo import formatar_minutos, parse_horas_para_minutos

ABAS = ("saldos", "movimentar", "consulta", "historico")
_BH_CACHE = TtlCache(300.0)


def _payload_sem_keys(reg: dict, *keys: str) -> dict:
    data = dict(reg)
    for k in keys:
        data.pop(k, None)
    return data


class BancoHorasService:
    """Saldo = inicial + créditos − débitos (em minutos)."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.backup_service = BackupService(self.settings)

    def _default(self) -> dict:
        return {"contas": [], "movimentos": []}

    def invalidar_cache(self) -> None:
        _BH_CACHE.clear()

    def _load(self, *, use_cache: bool = True) -> dict:
        if use_cache:
            cached = _BH_CACHE.get("all")
            if cached is not None:
                return cached
        with session_scope() as session:
            contas = [
                r.to_dict()
                for r in session.scalars(
                    select(BancoHorasConta).where(BancoHorasConta.ativo.is_(True))
                ).all()
            ]
            movimentos = [
                r.to_dict()
                for r in session.scalars(
                    select(BancoHorasMovimento).where(BancoHorasMovimento.ativo.is_(True))
                ).all()
            ]
        data = {"contas": contas, "movimentos": movimentos}
        if use_cache:
            _BH_CACHE.set("all", data)
        return data

    def _save(self, data: dict) -> None:
        with session_scope() as session:
            session.execute(delete(BancoHorasConta))
            session.execute(delete(BancoHorasMovimento))
            for c in data.get("contas", []):
                cid = str(c.get("id") or "")
                cpf = str(c.get("cpf") or "")
                if not cid or not cpf:
                    continue
                session.add(
                    BancoHorasConta(
                        id=cid,
                        cpf=cpf,
                        payload=_payload_sem_keys(c, "id", "cpf"),
                    )
                )
            for m in data.get("movimentos", []):
                mid = str(m.get("id") or "")
                cpf = str(m.get("cpf") or "")
                if not mid or not cpf:
                    continue
                session.add(
                    BancoHorasMovimento(
                        id=mid,
                        cpf=cpf,
                        payload=_payload_sem_keys(m, "id", "cpf"),
                    )
                )
        self.invalidar_cache()

    def _apos(self) -> None:
        self.invalidar_cache()
        try:
            self.backup_service.criar_backup_dados()
        except Exception as exc:
            logger.warning(f"Backup Banco de Horas: {exc}")

    def _next_id(self, prefix: str) -> str:
        data = self._load()
        todos = data["contas"] + data["movimentos"]
        hoje = datetime.now().strftime("%Y%m%d")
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

    def _conta_por_cpf(self, cpf: str) -> dict | None:
        digits = normalizar_cpf_digitos(cpf)
        for c in self._load()["contas"]:
            if normalizar_cpf_digitos(c.get("cpf")) == digits:
                return dict(c)
        return None

    def _movimentos_cpf(self, cpf: str) -> list[dict]:
        digits = normalizar_cpf_digitos(cpf)
        itens = [
            dict(m) for m in self._load()["movimentos"]
            if normalizar_cpf_digitos(m.get("cpf")) == digits
        ]
        itens.sort(key=lambda x: (x.get("data") or "", x.get("criado_em") or ""), reverse=True)
        return itens

    def saldo_minutos(self, cpf: str) -> int:
        conta = self._conta_por_cpf(cpf)
        if not conta:
            return 0
        total = int(conta.get("saldo_inicial_minutos") or 0)
        for m in self._movimentos_cpf(cpf):
            q = int(m.get("minutos") or 0)
            if m.get("tipo") == "Crédito":
                total += q
            elif m.get("tipo") == "Débito":
                total -= q
        return total

    def enriquecer_conta(self, conta: dict) -> dict:
        out = dict(conta)
        cpf = out.get("cpf") or ""
        movs = self._movimentos_cpf(cpf)
        saldo = self.saldo_minutos(cpf)
        out["saldo_atual_minutos"] = saldo
        out["saldo_atual"] = formatar_minutos(saldo)
        out["saldo_inicial"] = formatar_minutos(int(out.get("saldo_inicial_minutos") or 0))
        creditos = [m for m in movs if m.get("tipo") == "Crédito"]
        debitos = [m for m in movs if m.get("tipo") == "Débito"]
        out["ultimo_credito"] = creditos[0] if creditos else None
        out["ultimo_debito"] = debitos[0] if debitos else None
        out["qtd_movimentos"] = len(movs)
        return out

    def listar_contas(self, *, q: str = "") -> list[dict]:
        itens = [self.enriquecer_conta(c) for c in self._load()["contas"]]
        return self._filtrar(itens, q)

    def get_conta(self, id_reg: str) -> dict | None:
        with session_scope() as session:
            row = session.get(BancoHorasConta, id_reg)
            if row is None:
                return None
            return self.enriquecer_conta(row.to_dict())

    def get_conta_por_cpf(self, cpf: str) -> dict | None:
        c = self._conta_por_cpf(cpf)
        return self.enriquecer_conta(c) if c else None

    def create_conta(self, payload: dict, *, usuario: str) -> dict:
        cpf = formatar_cpf(payload.get("cpf")) or ""
        if self._conta_por_cpf(cpf):
            raise ValueError("Já existe conta de banco de horas para este CPF")
        data_ref = date_to_iso(parse_date(payload.get("data_referencia")))
        if not data_ref:
            raise ValueError("Data de referência inválida")
        minutos = parse_horas_para_minutos(payload.get("saldo_inicial"))
        if minutos < 0:
            raise ValueError("Saldo inicial não pode ser negativo")
        now = datetime.now()
        reg = {
            "id": self._next_id("BH-CTA"),
            "nome": str(payload.get("nome") or "").strip().upper(),
            "cpf": cpf,
            "cargo_funcao": str(payload.get("cargo_funcao") or "").strip(),
            "saldo_inicial_minutos": minutos,
            "data_referencia": data_ref,
            "observacoes": str(payload.get("observacoes") or "").strip(),
            "usuario": usuario,
            "criado_em": now.strftime("%d/%m/%Y %H:%M:%S"),
            "atualizado_em": now.strftime("%d/%m/%Y %H:%M:%S"),
        }
        with session_scope() as session:
            session.add(
                BancoHorasConta(
                    id=reg["id"],
                    cpf=cpf,
                    payload=_payload_sem_keys(reg, "id", "cpf"),
                )
            )
        self._apos()
        return self.enriquecer_conta(reg)

    def update_conta(self, id_reg: str, payload: dict, *, usuario: str) -> dict:
        data = self._load()
        idx = next((i for i, x in enumerate(data["contas"]) if x.get("id") == id_reg), None)
        if idx is None:
            raise ValueError("Conta não encontrada")
        ant = data["contas"][idx]
        cpf = formatar_cpf(payload.get("cpf")) or ant.get("cpf")
        outra = self._conta_por_cpf(cpf)
        if outra and outra.get("id") != id_reg:
            raise ValueError("Já existe conta para este CPF")
        tem_mov = any(
            normalizar_cpf_digitos(m.get("cpf")) == normalizar_cpf_digitos(ant.get("cpf"))
            for m in data["movimentos"]
        )
        data_ref = date_to_iso(parse_date(payload.get("data_referencia")))
        if not data_ref:
            raise ValueError("Data de referência inválida")
        if tem_mov:
            minutos = int(ant.get("saldo_inicial_minutos") or 0)
        else:
            minutos = parse_horas_para_minutos(payload.get("saldo_inicial"))
            if minutos < 0:
                raise ValueError("Saldo inicial não pode ser negativo")
        reg = {
            **ant,
            "nome": str(payload.get("nome") or "").strip().upper(),
            "cpf": cpf,
            "cargo_funcao": str(payload.get("cargo_funcao") or "").strip(),
            "saldo_inicial_minutos": minutos,
            "data_referencia": data_ref,
            "observacoes": str(payload.get("observacoes") or "").strip(),
            "atualizado_em": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
            "atualizado_por": usuario,
        }
        with session_scope() as session:
            row = session.get(BancoHorasConta, id_reg)
            if row is None:
                raise ValueError("Conta não encontrada")
            row.cpf = cpf
            row.payload = _payload_sem_keys(reg, "id", "cpf")
        self._apos()
        return self.enriquecer_conta(reg)

    def delete_conta(self, id_reg: str) -> bool:
        with session_scope() as session:
            conta = session.get(BancoHorasConta, id_reg)
            if conta is None or not conta.ativo:
                return False
            digits = normalizar_cpf_digitos(conta.cpf)
            conta.ativo = False
            movs = session.scalars(select(BancoHorasMovimento)).all()
            for m in movs:
                if normalizar_cpf_digitos(m.cpf) == digits:
                    m.ativo = False
        self._apos()
        return True

    def restaurar_conta(self, id_reg: str) -> bool:
        with session_scope() as session:
            conta = session.get(BancoHorasConta, id_reg)
            if conta is None or conta.ativo:
                return False
            conta.ativo = True
        self._apos()
        return True

    def criar_movimento(self, payload: dict, *, usuario: str) -> dict:
        cpf = formatar_cpf(payload.get("cpf")) or ""
        conta = self._conta_por_cpf(cpf)
        if not conta:
            raise ValueError("Cadastre o saldo inicial do servidor antes de movimentar")
        tipo = payload.get("tipo")
        if tipo not in ("Crédito", "Débito"):
            raise ValueError("Tipo inválido")
        data_mov = date_to_iso(parse_date(payload.get("data")))
        if not data_mov:
            raise ValueError("Data inválida")
        minutos = parse_horas_para_minutos(payload.get("quantidade"))
        if minutos <= 0:
            raise ValueError("Quantidade deve ser maior que zero")
        if tipo == "Débito":
            saldo = self.saldo_minutos(cpf)
            if minutos > saldo:
                raise ValueError(
                    f"Débito maior que o saldo atual ({formatar_minutos(saldo)})"
                )
        now = datetime.now()
        reg = {
            "id": self._next_id("BH-MOV"),
            "cpf": cpf,
            "nome": conta.get("nome") or "",
            "tipo": tipo,
            "data": data_mov,
            "minutos": minutos,
            "horas": formatar_minutos(minutos),
            "motivo": str(payload.get("motivo") or "").strip(),
            "observacao": str(payload.get("observacao") or "").strip(),
            "usuario": usuario,
            "criado_em": now.strftime("%d/%m/%Y %H:%M:%S"),
        }
        with session_scope() as session:
            session.add(
                BancoHorasMovimento(
                    id=reg["id"],
                    cpf=cpf,
                    payload=_payload_sem_keys(reg, "id", "cpf"),
                )
            )
        self._apos()
        return reg

    def delete_movimento(self, id_reg: str) -> bool:
        with session_scope() as session:
            row = session.get(BancoHorasMovimento, id_reg)
            if row is None or not row.ativo:
                return False
            row.ativo = False
        self._apos()
        return True

    def restaurar_movimento(self, id_reg: str) -> bool:
        with session_scope() as session:
            row = session.get(BancoHorasMovimento, id_reg)
            if row is None or row.ativo:
                return False
            row.ativo = True
        self._apos()
        return True

    def listar_movimentos(
        self,
        *,
        q: str = "",
        cpf: str = "",
        data_ini: str = "",
        data_fim: str = "",
    ) -> list[dict]:
        itens = [dict(m) for m in self._load()["movimentos"]]
        if cpf:
            digits = normalizar_cpf_digitos(cpf)
            itens = [m for m in itens if normalizar_cpf_digitos(m.get("cpf")) == digits]
        d_ini = parse_date(data_ini)
        d_fim = parse_date(data_fim)
        if d_ini or d_fim:
            filtrados = []
            for m in itens:
                d = parse_date(m.get("data"))
                if not d:
                    continue
                if d_ini and d < d_ini:
                    continue
                if d_fim and d > d_fim:
                    continue
                filtrados.append(m)
            itens = filtrados
        itens.sort(key=lambda x: (x.get("data") or "", x.get("criado_em") or ""), reverse=True)
        return self._filtrar(itens, q)

    def extrato(self, cpf: str, *, data_ini: str = "", data_fim: str = "") -> dict[str, Any]:
        conta = self.get_conta_por_cpf(cpf)
        if not conta:
            raise ValueError("Conta não encontrada")
        movs = self.listar_movimentos(cpf=cpf, data_ini=data_ini, data_fim=data_fim)
        cred = sum(int(m["minutos"]) for m in movs if m.get("tipo") == "Crédito")
        deb = sum(int(m["minutos"]) for m in movs if m.get("tipo") == "Débito")
        return {
            "conta": conta,
            "movimentos": movs,
            "creditos_periodo": formatar_minutos(cred),
            "debitos_periodo": formatar_minutos(deb),
            "creditos_minutos": cred,
            "debitos_minutos": deb,
            "saldo_atual": conta["saldo_atual"],
            "saldo_atual_minutos": conta["saldo_atual_minutos"],
        }

    def contar(self) -> dict[str, int]:
        data = self._load()
        return {"contas": len(data["contas"]), "movimentos": len(data["movimentos"])}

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

    def exportar_excel_saldos(self, destino: Path, *, q: str = "") -> Path:
        itens = self.listar_contas(q=q)
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Saldos"
        headers = ["Nome", "CPF", "Cargo", "Saldo inicial", "Data ref.", "Saldo atual", "Observações"]
        ws.append(headers)
        for cell in ws[1]:
            cell.font = Font(bold=True)
            cell.alignment = Alignment(horizontal="center")
        for x in itens:
            ws.append([
                x.get("nome"), x.get("cpf"), x.get("cargo_funcao"),
                x.get("saldo_inicial"), x.get("data_referencia"),
                x.get("saldo_atual"), x.get("observacoes"),
            ])
        destino.parent.mkdir(parents=True, exist_ok=True)
        wb.save(destino)
        wb.close()
        return destino

    def exportar_excel_extrato(
        self, destino: Path, cpf: str, *, data_ini: str = "", data_fim: str = "",
    ) -> Path:
        ext = self.extrato(cpf, data_ini=data_ini, data_fim=data_fim)
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Extrato"
        conta = ext["conta"]
        ws.append(["Servidor", conta.get("nome")])
        ws.append(["CPF", conta.get("cpf")])
        ws.append(["Saldo atual", conta.get("saldo_atual")])
        ws.append(["Créditos no período", ext["creditos_periodo"]])
        ws.append(["Débitos no período", ext["debitos_periodo"]])
        ws.append([])
        ws.append(["Data", "Tipo", "Horas", "Motivo", "Observação", "Usuário"])
        for cell in ws[7]:
            cell.font = Font(bold=True)
        for m in ext["movimentos"]:
            ws.append([
                m.get("data"), m.get("tipo"), m.get("horas"),
                m.get("motivo"), m.get("observacao"), m.get("usuario"),
            ])
        destino.parent.mkdir(parents=True, exist_ok=True)
        wb.save(destino)
        wb.close()
        return destino


_svc: BancoHorasService | None = None


def get_banco_horas_service() -> BancoHorasService:
    global _svc
    if _svc is None:
        _svc = BancoHorasService()
    return _svc
