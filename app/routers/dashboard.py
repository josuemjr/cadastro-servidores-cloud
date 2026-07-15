"""Router do dashboard."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse
from app.core.jinja_env import get_templates

from app.core.config import get_settings
from app.core.dependencies import CurrentUser, require_permission
from app.core.templates_helper import build_template_context, render
from app.services.dashboard_service import DashboardService
from app.services.servidor_service import get_servidor_service
from app.services.validacao_service import ValidacaoService

router = APIRouter(prefix="/dashboard", tags=["dashboard"])
settings = get_settings()
templates = get_templates()
dashboard_service = DashboardService()
servidores = get_servidor_service()


def _ctx(request: Request, user, **extra):
    return build_template_context(request, user, **extra)


@router.get("/", response_class=HTMLResponse)
async def dashboard_page(request: Request, user: CurrentUser):
    # Uma única leitura do banco para KPIs + pendências
    lista = servidores.get_all()
    data = dashboard_service.build_dashboard(lista)
    try:
        pendencias_total = ValidacaoService(servidores).contar_pendencias(lista)
    except Exception:
        pendencias_total = 0
    return render(
        templates,
        request,
        "dashboard/index.html",
        _ctx(request, user, dashboard=data, pendencias_total=pendencias_total),
    )


@router.get("/api/data")
async def dashboard_api(user: CurrentUser):
    return dashboard_service.get_dashboard()
