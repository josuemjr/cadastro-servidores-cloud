"""Router gerencial."""

from dataclasses import replace

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from app.core.jinja_env import get_templates

from app.core.config import get_settings
from app.core.constants import OperacaoAuditoria
from app.core.dependencies import require_permission
from app.core.templates_helper import build_template_context, render
from app.services.auditoria_service import AuditoriaService
from app.services.servidor_service import get_servidor_service
from app.services.pdf_service import PDFService
from app.services.relatorio_service import RelatorioService

router = APIRouter(prefix="/gerencial", tags=["gerencial"])
settings = get_settings()
templates = get_templates()
relatorio = RelatorioService()
pdf_service = PDFService()
auditoria = AuditoriaService()
servidores = get_servidor_service()

_ABAS = frozenset({"contato", "por_servidor", "por_turma"})
_TITULOS_PDF = {
    "contato": "Contato geral",
    "por_servidor": "Por Servidor (funcionários)",
    "por_turma": "Por Turma e Professor",
}


def _normalizar_aba(aba: str) -> str:
    aliases = {
        "por-turma": "por_turma",
        "turma": "contato",  # aba removida — redireciona para contato geral
        "por-servidor": "por_servidor",
        "servidor": "por_servidor",
        "funcionarios": "por_servidor",
    }
    aba = aliases.get(aba, aba)
    return aba if aba in _ABAS else "contato"


def _config_aba(aba: str):
    if aba == "por_servidor":
        return relatorio.gerencial_por_servidor()
    return relatorio.gerencial()


def _filtrar_por_nome(dados: list[dict], q: str, *, campo: str = "nome") -> list[dict]:
    if not q:
        return dados
    t = q.upper()
    return [d for d in dados if t in (d.get(campo) or "").upper()]


def _filtrar_grupos_turma(grupos: list[dict], q: str) -> list[dict]:
    if not q:
        return grupos
    t = q.upper()
    filtrados = []
    for grupo in grupos:
        if t in (grupo.get("turma") or "").upper():
            filtrados.append(grupo)
            continue
        profs = [
            p for p in grupo.get("professores", [])
            if t in (p.get("nome") or "").upper()
        ]
        if profs:
            filtrados.append({**grupo, "professores": profs})
    return filtrados


@router.get("/", response_class=HTMLResponse)
async def gerencial_page(
    request: Request,
    q: str = "",
    aba: str = "contato",
    user=Depends(require_permission("consultar")),
):
    aba = _normalizar_aba(aba)
    grupos_turma: list[dict] = []

    if aba == "por_turma":
        grupos_turma = _filtrar_grupos_turma(relatorio.gerencial_por_turma_professor(), q)
        dados: list[dict] = []
        colunas: list[tuple[str, str]] = []
        total_geral = len(grupos_turma)
        total = len(grupos_turma)
    else:
        config = _config_aba(aba)
        dados = _filtrar_por_nome(config.dados, q)
        colunas = config.colunas
        total_geral = len(config.dados)
        total = len(dados)

    return render(
        templates, request, "gerencial/index.html",
        build_template_context(
            request, user,
            dados=dados,
            colunas=colunas,
            grupos_turma=grupos_turma,
            q=q,
            aba=aba,
            total=total,
            total_geral=total_geral,
        ),
    )


@router.get("/pdf")
async def gerencial_pdf(
    aba: str = "contato",
    q: str = "",
    user=Depends(require_permission("consultar")),
):
    aba = _normalizar_aba(aba)

    if aba == "por_turma":
        grupos = _filtrar_grupos_turma(relatorio.gerencial_por_turma_professor(), q)
        pdf = pdf_service.gerar_gerencial_por_turma_professor(grupos)
    else:
        config = _config_aba(aba)
        dados = _filtrar_por_nome(config.dados, q)
        config = replace(config, dados=dados)
        pdf = pdf_service.gerar_relatorio(config)

    detalhe = f"PDF Gerencial — {_TITULOS_PDF.get(aba, aba)}"
    auditoria.registrar(user.username, user.ip, OperacaoAuditoria.EXPORTACAO, detalhes=detalhe)
    return StreamingResponse(iter([pdf]), media_type="application/pdf")
