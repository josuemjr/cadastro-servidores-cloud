"""Serviço Contagem de Tempo — fichas persistentes + importação + exportação."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any
from uuid import uuid4

import openpyxl
from loguru import logger
from openpyxl.styles import Alignment, Font, Border, Side
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.core.dates import date_to_iso, parse_date
from app.core.formatters import formatar_cpf, formatar_data, normalizar_cpf_digitos
from app.core.timeutil import stamp_br, today_br
from app.db.models import ContagemHistoricoCalculo, ContagemTempo, ServidorRow
from app.db.session import session_scope
from app.schemas.contagem_tempo import CATALOGOS_PADRAO, FichaContagemForm
from app.services.backup_service import BackupService
from app.services.contagem_tempo_calculo import (
    CODIGOS_DEDUCAO,
    LABELS_DEDUCAO,
    VERSAO_REGRA,
    calcular_contagem,
)
from app.services.contagem_tempo_import import importar_planilha_contagem
from app.services.contagem_regras_service import get_contagem_regras_service
from app.services.pdf_service import PDFService
from app.models.relatorios import RelatorioConfig

_svc: ContagemTempoService | None = None


def _payload_sem_meta(ficha: dict) -> dict:
    data = dict(ficha)
    for k in ("id", "ativo", "cpf"):
        data.pop(k, None)
    return data


class ContagemTempoService:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.backup_service = BackupService(self.settings)
        self._seeded = False

    def ensure_seed(self) -> None:
        if self._seeded:
            return
        get_contagem_regras_service().ensure_seed()
        self._seeded = True

    def catalogos(self) -> dict[str, list[str]]:
        return {k: list(v) for k, v in CATALOGOS_PADRAO.items()}

    def labels_deducao(self) -> dict[str, str]:
        return dict(LABELS_DEDUCAO)

    def _apos_alteracao(self) -> None:
        try:
            self.backup_service.criar_backup_dados()
        except Exception as exc:
            logger.warning(f"Backup Contagem de Tempo: {exc}")

    def listar(self, q: str = "") -> list[dict[str, Any]]:
        self.ensure_seed()
        termo = (q or "").strip().lower()
        dig = normalizar_cpf_digitos(q) if q else ""
        with session_scope() as session:
            rows = session.scalars(
                select(ContagemTempo).where(ContagemTempo.ativo.is_(True)).order_by(ContagemTempo.id)
            ).all()
            itens = [r.to_dict() for r in rows]
        if not termo:
            return itens
        out = []
        for item in itens:
            nome = (item.get("nome") or "").lower()
            cpf = normalizar_cpf_digitos(item.get("cpf") or "") or (item.get("cpf") or "")
            cargo = (item.get("cargo_funcao") or "").lower()
            if termo in nome or termo in cargo or (dig and dig in cpf) or termo in cpf:
                out.append(item)
        return out

    def contar(self) -> dict[str, int]:
        return {"fichas": len(self.listar())}

    def get(self, ficha_id: str) -> dict[str, Any] | None:
        with session_scope() as session:
            row = session.get(ContagemTempo, ficha_id)
            if row is None or not row.ativo:
                return None
            return row.to_dict()

    def get_por_servidor(self, id_servidor: str) -> dict[str, Any] | None:
        with session_scope() as session:
            row = session.scalars(
                select(ContagemTempo).where(
                    ContagemTempo.id_servidor == id_servidor,
                    ContagemTempo.ativo.is_(True),
                )
            ).first()
            return row.to_dict() if row else None

    def get_por_cpf(self, cpf: str) -> dict[str, Any] | None:
        dig = normalizar_cpf_digitos(cpf) or cpf
        with session_scope() as session:
            rows = session.scalars(
                select(ContagemTempo).where(ContagemTempo.ativo.is_(True))
            ).all()
            for r in rows:
                if (normalizar_cpf_digitos(r.cpf) or r.cpf) == dig:
                    return r.to_dict()
        return None

    def snapshot_servidor(self, id_servidor: str) -> dict[str, Any] | None:
        with session_scope() as session:
            srv = session.get(ServidorRow, id_servidor)
            if srv is None:
                return None
            return {
                "id_servidor": srv.id_servidor,
                "nome": srv.nome or "",
                "cpf": normalizar_cpf_digitos(srv.cpf or "") or (srv.cpf or ""),
                "cargo_funcao": srv.cargo_funcao or "",
                "cat": (srv.cat or "").strip().upper(),
                "quadro": (srv.quadro or "").strip().upper(),
                "nascimento": date_to_iso(srv.nascimento) or "",
                "unidade_atual": srv.escola_sede or "",
                "periodos": [],
                "observacoes": "",
            }

    def _validar_e_montar(self, dados: dict[str, Any]) -> dict[str, Any]:
        form = FichaContagemForm.model_validate(
            {
                "id_servidor": dados.get("id_servidor") or "",
                "nome": dados.get("nome") or "",
                "cpf": dados.get("cpf") or "",
                "cargo_funcao": dados.get("cargo_funcao") or "",
                "cat": dados.get("cat") or "",
                "quadro": dados.get("quadro") or "",
                "nascimento": dados.get("nascimento") or "",
                "unidade_atual": dados.get("unidade_atual") or "",
                "observacoes": dados.get("observacoes") or "",
                "periodos": dados.get("periodos") or [],
            }
        )
        if not form.nome.strip():
            raise ValueError("Informe o nome do servidor")
        dig = normalizar_cpf_digitos(form.cpf)
        if not dig or len(dig) != 11:
            raise ValueError("CPF inválido")
        nasc = parse_date(form.nascimento)
        payload = form.as_dict()
        payload["cpf"] = dig
        payload["nascimento"] = date_to_iso(nasc) or ""
        # remove períodos vazios
        periodos_ok = []
        for p in payload["periodos"]:
            if p.get("inicio") or p.get("fim") or p.get("cargo_funcao") or p.get("dias_informados"):
                periodos_ok.append(p)
        payload["periodos"] = periodos_ok
        regra_snap = get_contagem_regras_service().snapshot_ativa_ou_v1()
        resultado = calcular_contagem(payload, regra_snapshot=regra_snap)
        payload["resultado"] = {
            "versao_regra": resultado["versao_regra"],
            "regra_id": resultado.get("regra_id"),
            "motor": resultado.get("motor"),
            "data_referencia": resultado["data_referencia"],
            "totais": resultado["totais"],
            "textos": resultado["textos"],
            "periodo_inicio": resultado["periodo_inicio"],
            "periodo_fim": resultado["periodo_fim"],
            "idade": resultado["idade"],
            "idade_detalhada": resultado["idade_detalhada"],
            "memoria": resultado["memoria"],
        }
        payload["periodos"] = resultado["periodos"]
        payload["versao_regra"] = resultado["versao_regra"]
        payload["regra_id"] = resultado.get("regra_id")
        payload["regra_snapshot"] = resultado.get("regra_snapshot") or regra_snap
        payload["atualizado_em"] = stamp_br()
        return payload

    def _gravar_historico(self, session, ficha_id: str, payload: dict, usuario: str) -> None:
        snap = {
            "calculado_em": stamp_br(),
            "usuario": usuario,
            "versao_regra": payload.get("versao_regra") or VERSAO_REGRA,
            "regra_id": payload.get("regra_id"),
            "regra_snapshot": payload.get("regra_snapshot"),
            "resultado": payload.get("resultado") or {},
            "periodos": payload.get("periodos") or [],
            "nome": payload.get("nome"),
            "cpf": payload.get("cpf"),
        }
        session.add(ContagemHistoricoCalculo(ficha_id=ficha_id, payload=snap))

    def create(self, dados: dict[str, Any], *, usuario: str = "") -> dict[str, Any]:
        payload = self._validar_e_montar(dados)
        dig = payload["cpf"]
        existente = self.get_por_cpf(dig)
        if existente:
            raise ValueError("Já existe ficha de contagem para este CPF")
        ficha_id = f"CT-{uuid4().hex[:10].upper()}"
        id_servidor = (payload.get("id_servidor") or "").strip() or None
        # tenta vincular ao cadastro
        if not id_servidor:
            with session_scope() as session:
                srv = session.scalars(
                    select(ServidorRow).where(ServidorRow.cpf_digitos == dig)
                ).first()
                if srv:
                    id_servidor = srv.id_servidor
                    payload["id_servidor"] = id_servidor
        payload["criado_em"] = stamp_br()
        payload["criado_por"] = usuario
        with session_scope() as session:
            session.add(
                ContagemTempo(
                    id=ficha_id,
                    id_servidor=id_servidor,
                    cpf=dig,
                    payload=_payload_sem_meta({**payload, "id": ficha_id}),
                    ativo=True,
                )
            )
            self._gravar_historico(session, ficha_id, payload, usuario)
        self._apos_alteracao()
        return self.get(ficha_id) or {**payload, "id": ficha_id}

    def update(self, ficha_id: str, dados: dict[str, Any], *, usuario: str = "") -> dict[str, Any]:
        atual = self.get(ficha_id)
        if not atual:
            raise ValueError("Ficha não encontrada")
        merged = {**atual, **dados, "id": ficha_id}
        payload = self._validar_e_montar(merged)
        dig = payload["cpf"]
        # CPF único
        outro = self.get_por_cpf(dig)
        if outro and outro.get("id") != ficha_id:
            raise ValueError("Já existe outra ficha com este CPF")
        id_servidor = (payload.get("id_servidor") or atual.get("id_servidor") or "").strip() or None
        payload["atualizado_por"] = usuario
        with session_scope() as session:
            row = session.get(ContagemTempo, ficha_id)
            if row is None:
                raise ValueError("Ficha não encontrada")
            row.cpf = dig
            row.id_servidor = id_servidor
            row.payload = _payload_sem_meta({**payload, "id": ficha_id})
            self._gravar_historico(session, ficha_id, payload, usuario)
        self._apos_alteracao()
        return self.get(ficha_id) or payload

    def delete(self, ficha_id: str) -> bool:
        with session_scope() as session:
            row = session.get(ContagemTempo, ficha_id)
            if row is None:
                return False
            row.ativo = False
            payload = dict(row.payload or {})
            payload["excluido_em"] = stamp_br()
            row.payload = payload
        self._apos_alteracao()
        return True

    def recalcular(self, ficha_id: str, *, usuario: str = "", hoje: date | None = None) -> dict[str, Any]:
        ficha = self.get(ficha_id)
        if not ficha:
            raise ValueError("Ficha não encontrada")
        regra_snap = get_contagem_regras_service().snapshot_ativa_ou_v1()
        resultado = calcular_contagem(ficha, hoje=hoje or today_br(), regra_snapshot=regra_snap)
        ficha["periodos"] = resultado["periodos"]
        ficha["resultado"] = {
            "versao_regra": resultado["versao_regra"],
            "regra_id": resultado.get("regra_id"),
            "motor": resultado.get("motor"),
            "data_referencia": resultado["data_referencia"],
            "totais": resultado["totais"],
            "textos": resultado["textos"],
            "periodo_inicio": resultado["periodo_inicio"],
            "periodo_fim": resultado["periodo_fim"],
            "idade": resultado["idade"],
            "idade_detalhada": resultado["idade_detalhada"],
            "memoria": resultado["memoria"],
        }
        ficha["versao_regra"] = resultado["versao_regra"]
        ficha["regra_id"] = resultado.get("regra_id")
        ficha["regra_snapshot"] = resultado.get("regra_snapshot") or regra_snap
        ficha["atualizado_em"] = stamp_br()
        with session_scope() as session:
            row = session.get(ContagemTempo, ficha_id)
            if row is None:
                raise ValueError("Ficha não encontrada")
            row.payload = _payload_sem_meta(ficha)
            self._gravar_historico(session, ficha_id, ficha, usuario)
        self._apos_alteracao()
        return self.get(ficha_id) or ficha

    def listar_historico(self, ficha_id: str, *, limite: int = 20) -> list[dict]:
        with session_scope() as session:
            rows = session.scalars(
                select(ContagemHistoricoCalculo)
                .where(ContagemHistoricoCalculo.ficha_id == ficha_id)
                .order_by(ContagemHistoricoCalculo.id.desc())
                .limit(limite)
            ).all()
            return [r.to_dict() for r in rows]

    def importar_excel(self, content: bytes, *, usuario: str = "", id_servidor: str = "") -> dict[str, Any]:
        dados = importar_planilha_contagem(content)
        if id_servidor:
            dados["id_servidor"] = id_servidor
            snap = self.snapshot_servidor(id_servidor)
            if snap:
                # preenche lacunas com cadastro
                for k in ("nome", "cpf", "cargo_funcao", "cat", "quadro", "nascimento", "unidade_atual"):
                    if not dados.get(k) and snap.get(k):
                        dados[k] = snap[k]
        dig = normalizar_cpf_digitos(dados.get("cpf") or "")
        if dig:
            existente = self.get_por_cpf(dig)
            if existente:
                return self.update(existente["id"], {**existente, **dados}, usuario=usuario)
        return self.create(dados, usuario=usuario)

    def exportar_excel(self, path: Path, ficha_id: str) -> None:
        ficha = self.get(ficha_id)
        if not ficha:
            raise ValueError("Ficha não encontrada")
        res = ficha.get("resultado") or {}
        totais = res.get("totais") or {}
        textos = res.get("textos") or {}
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Contagem"
        bold = Font(bold=True)
        ws["A1"] = "Contagem de Tempo"
        ws["A1"].font = Font(bold=True, size=14)
        ws["A3"] = "Nome"
        ws["B3"] = ficha.get("nome")
        ws["A4"] = "CPF"
        ws["B4"] = formatar_cpf(ficha.get("cpf") or "") or ficha.get("cpf")
        ws["A5"] = "Cargo / Função"
        ws["B5"] = ficha.get("cargo_funcao")
        ws["A6"] = "CAT"
        ws["B6"] = ficha.get("cat")
        ws["A7"] = "Quadro"
        ws["B7"] = ficha.get("quadro")
        ws["A8"] = "Nascimento"
        ws["B8"] = formatar_data(ficha.get("nascimento")) or ficha.get("nascimento")
        ws["A9"] = "Unidade atual"
        ws["B9"] = ficha.get("unidade_atual")
        ws["A10"] = "Regra"
        ws["B10"] = res.get("versao_regra") or VERSAO_REGRA

        headers = [
            "Origem", "Cargo/Função", "Unidade", "CAT", "Quadro", "Campo",
            "Início", "Fim", "Dias brutos", "Saldo",
            "Outros 1 (desc)", "Outros 2 (desc)",
        ] + list(CODIGOS_DEDUCAO)
        for col, h in enumerate(headers, 1):
            cell = ws.cell(12, col, h)
            cell.font = bold

        for i, p in enumerate(ficha.get("periodos") or [], start=13):
            ded = p.get("deducoes") or {}
            vals = [
                p.get("origem"),
                p.get("cargo_funcao"),
                p.get("unidade_escolar"),
                p.get("cat"),
                p.get("quadro"),
                p.get("campo"),
                formatar_data(p.get("inicio")) or p.get("inicio"),
                formatar_data(p.get("fim")) or p.get("fim"),
                p.get("dias_brutos"),
                p.get("saldo"),
                p.get("outros_1_desc") or "",
                p.get("outros_2_desc") or "",
            ] + [ded.get(c, 0) for c in CODIGOS_DEDUCAO]
            for col, v in enumerate(vals, 1):
                ws.cell(i, col, v)

        base = 14 + len(ficha.get("periodos") or [])
        ws.cell(base, 1, "Totais").font = bold
        linhas_tot = [
            ("U.A. / U.E.", "ua_ue"),
            ("Cargo", "cargo"),
            ("Função", "funcao"),
            ("Cargo + Função", "cargo_funcao"),
            ("Magistério", "magisterio"),
            ("LC 1093/09", "lc_1093"),
            ("Prof. Eventual", "prof_eventual"),
            ("Adicional por Tempo de Serviço", "adicional_ats"),
            ("Aposentadoria", "aposentadoria"),
            ("Aposentadoria Especial", "aposentadoria_especial"),
        ]
        for j, (label, key) in enumerate(linhas_tot):
            ws.cell(base + 1 + j, 1, label)
            ws.cell(base + 1 + j, 2, totais.get(key, 0))
            ws.cell(base + 1 + j, 3, textos.get(key, ""))

        thin = Border(
            left=Side(style="thin"),
            right=Side(style="thin"),
            top=Side(style="thin"),
            bottom=Side(style="thin"),
        )
        for row in ws.iter_rows(min_row=12, max_row=12, max_col=len(headers)):
            for c in row:
                c.border = thin
                c.alignment = Alignment(wrap_text=True)
        wb.save(path)

    def exportar_pdf_bytes(self, ficha_id: str) -> bytes:
        ficha = self.get(ficha_id)
        if not ficha:
            raise ValueError("Ficha não encontrada")
        res = ficha.get("resultado") or {}
        totais = res.get("totais") or {}
        textos = res.get("textos") or {}
        dados = [
            {
                "rotulo": "Nome",
                "valor": ficha.get("nome") or "",
            },
            {"rotulo": "CPF", "valor": formatar_cpf(ficha.get("cpf") or "") or ficha.get("cpf") or ""},
            {"rotulo": "Cargo / Função", "valor": ficha.get("cargo_funcao") or ""},
            {"rotulo": "CAT / Quadro", "valor": f"{ficha.get('cat') or ''} / {ficha.get('quadro') or ''}"},
            {
                "rotulo": "Período",
                "valor": (
                    f"{formatar_data(res.get('periodo_inicio')) or '—'} a "
                    f"{formatar_data(res.get('periodo_fim')) or '—'}"
                ),
            },
            {"rotulo": "Idade", "valor": res.get("idade_detalhada") or res.get("idade") or ""},
        ]
        for label, key in (
            ("Tempo no cargo", "cargo"),
            ("Tempo na função", "funcao"),
            ("Cargo + Função", "cargo_funcao"),
            ("Magistério", "magisterio"),
            ("LC 1093/09", "lc_1093"),
            ("Prof. Eventual", "prof_eventual"),
            ("Adicional por Tempo de Serviço", "adicional_ats"),
            ("Aposentadoria", "aposentadoria"),
            ("Aposentadoria Especial", "aposentadoria_especial"),
        ):
            dias = totais.get(key, 0)
            txt = textos.get(key) or f"{dias} dia(s)"
            dados.append({"rotulo": label, "valor": f"{dias} dias — {txt}" if dias else "—"})

        cfg = RelatorioConfig(
            titulo="Contagem de Tempo de Serviço",
            subtitulo=f"{ficha.get('nome') or ''} — regra {res.get('versao_regra') or VERSAO_REGRA}",
            orientacao="portrait",
            colunas=[("rotulo", "Item"), ("valor", "Valor")],
            dados=dados,
        )
        return PDFService().gerar_relatorio(cfg)


def get_contagem_tempo_service() -> ContagemTempoService:
    global _svc
    if _svc is None:
        _svc = ContagemTempoService()
    return _svc
