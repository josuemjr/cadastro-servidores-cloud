"""Router auditoria."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from app.core.jinja_env import get_templates

from app.core.dependencies import require_permission
from app.core.templates_helper import build_template_context, render
from app.services.auditoria_service import AuditoriaService

router = APIRouter(prefix="/auditoria", tags=["auditoria"])
templates = get_templates()
auditoria = AuditoriaService()


@router.get("/", response_class=HTMLResponse)
async def auditoria_page(request: Request, user=Depends(require_permission("auditoria"))):
    registros = auditoria.listar()
    return render(
        templates, request, "auditoria/index.html",
        build_template_context(request, user, registros=registros),
    )
