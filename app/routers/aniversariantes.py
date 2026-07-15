"""Router aniversariantes."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from app.core.jinja_env import get_templates

from app.core.config import get_settings
from app.core.constants import MESES, OperacaoAuditoria
from app.core.dependencies import require_permission
from app.core.templates_helper import build_template_context, render
from app.services.aniversariante_service import AniversarianteService, MES_ATUAL, MES_TODOS
from app.services.auditoria_service import AuditoriaService
from app.services.servidor_service import get_servidor_service
from app.services.pdf_service import PDFService
from app.services.relatorio_service import RelatorioService

router = APIRouter(prefix="/aniversariantes", tags=["aniversariantes"])
settings = get_settings()
templates = get_templates()
aniversariante_service = AniversarianteService()
relatorio = RelatorioService()
pdf_service = PDFService()
auditoria = AuditoriaService()
servidores = get_servidor_service()


def _ctx(request, user, **kw):
    return build_template_context(request, user, **kw)


@router.get("/", response_class=HTMLResponse)
async def aniversariantes_page(
    request: Request,
    mes: int = 0,
    user=Depends(require_permission("consultar")),
):
    mes_param = MES_TODOS if mes == MES_TODOS else mes
    dados = aniversariante_service.listar(mes_param)
    return render(templates, request, "aniversariantes/index.html",
                  _ctx(request, user, dados=dados, mes_selecionado=mes, meses=MESES))


@router.get("/pdf")
async def aniversariantes_pdf(
    request: Request,
    mes: int = 0,
    user=Depends(require_permission("consultar")),
):
    mes_param = MES_TODOS if mes == MES_TODOS else mes
    config = relatorio.aniversariantes(mes_param)
    pdf = pdf_service.gerar_relatorio(config)
    auditoria.registrar(user.username, user.ip, OperacaoAuditoria.EXPORTACAO, detalhes="PDF Aniversariantes")
    return StreamingResponse(iter([pdf]), media_type="application/pdf")
