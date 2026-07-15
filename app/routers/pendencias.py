"""Router pendências."""

from datetime import datetime

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse

from app.core.config import get_settings
from app.core.constants import OperacaoAuditoria
from app.core.dependencies import require_permission
from app.core.jinja_env import get_templates
from app.core.templates_helper import build_template_context, render
from app.services.auditoria_service import AuditoriaService
from app.services.pdf_service import PDFService
from app.services.relatorio_service import RelatorioService
from app.services.servidor_service import get_servidor_service
from app.services.validacao_service import ValidacaoService

router = APIRouter(prefix="/pendencias", tags=["pendencias"])
settings = get_settings()
templates = get_templates()
relatorio = RelatorioService()
pdf_service = PDFService()
auditoria = AuditoriaService()
servidores = get_servidor_service()


def _no_cache_headers(response):
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


def _carregar_pendencias() -> list[dict]:
    """Usa cache curto do ValidacaoService (invalidado no CRUD de servidores)."""
    return ValidacaoService(servidores).verificar_pendencias()


@router.get("/", response_class=HTMLResponse)
async def pendencias_page(request: Request, user=Depends(require_permission("consultar"))):
    dados = _carregar_pendencias()
    atualizado = request.query_params.get("atualizado")
    response = render(
        templates,
        request,
        "pendencias/index.html",
        build_template_context(
            request,
            user,
            dados=dados,
            atualizado_agora=bool(atualizado),
            gerado_em=datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
        ),
    )
    return _no_cache_headers(response)


@router.get("/api/dados")
async def pendencias_api(user=Depends(require_permission("consultar"))):
    """JSON com pendências recalculadas — para atualização manual/automática."""
    dados = _carregar_pendencias()
    return JSONResponse(
        content={
            "total_servidores": len(dados),
            "total_pendencias": sum(int(d.get("total") or 0) for d in dados),
            "dados": dados,
            "gerado_em": datetime.now().isoformat(timespec="seconds"),
        },
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
        },
    )


@router.get("/pdf")
async def pendencias_pdf(user=Depends(require_permission("consultar"))):
    config = relatorio.pendencias()
    pdf = pdf_service.gerar_relatorio(config)
    auditoria.registrar(user.username, user.ip, OperacaoAuditoria.EXPORTACAO, detalhes="PDF Pendências")
    return StreamingResponse(iter([pdf]), media_type="application/pdf")
