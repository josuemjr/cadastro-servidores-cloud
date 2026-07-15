"""Router livro ponto."""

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

router = APIRouter(prefix="/livro-ponto", tags=["livro-ponto"])
settings = get_settings()
templates = get_templates()
relatorio = RelatorioService()
pdf_service = PDFService()
auditoria = AuditoriaService()
servidores = get_servidor_service()


@router.get("/", response_class=HTMLResponse)
async def livro_ponto_page(request: Request, tipo: str = "todos", user=Depends(require_permission("consultar"))):
    config = relatorio.livro_ponto(tipo)
    return render(
        templates, request, "livro_ponto/index.html",
        build_template_context(
            request, user,
            dados=config.dados, tipo=tipo,
            colunas=config.colunas, total=len(config.dados),
        ),
    )


@router.get("/pdf")
async def livro_ponto_pdf(tipo: str = "todos", user=Depends(require_permission("consultar"))):
    config = relatorio.livro_ponto(tipo)
    pdf = pdf_service.gerar_relatorio(config)
    auditoria.registrar(user.username, user.ip, OperacaoAuditoria.EXPORTACAO, detalhes=f"PDF Livro Ponto {tipo}")
    return StreamingResponse(iter([pdf]), media_type="application/pdf")
