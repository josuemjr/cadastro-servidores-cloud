"""Router backup."""

import io
import zipfile
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, StreamingResponse
from app.core.jinja_env import get_templates

from app.core.config import get_settings
from app.core.dependencies import require_permission
from app.core.templates_helper import build_template_context, render
from app.services.backup_service import BackupService
from app.services.servidor_service import get_servidor_service

router = APIRouter(prefix="/backup", tags=["backup"])
settings = get_settings()
templates = get_templates()
backup_service = BackupService()
servidores = get_servidor_service()


@router.get("/", response_class=HTMLResponse)
async def backup_page(request: Request, user=Depends(require_permission("backup"))):
    backups = backup_service.listar_backups()
    return render(
        templates, request, "backup/index.html",
        build_template_context(
            request, user,
            backups=backups,
            excel_status=backup_service.status_excel(),
        ),
    )


@router.post("/criar")
async def criar_backup_manual(user=Depends(require_permission("backup"))):
    backup_service.criar_backup_dados()
    return RedirectResponse("/backup/?ok=dados", status_code=303)


@router.post("/criar-excel")
async def criar_backup_excel(user=Depends(require_permission("backup"))):
    try:
        dest = backup_service.criar_backup_excel_cadastro()
        return RedirectResponse(f"/backup/?ok=excel&arquivo={quote(dest.name)}", status_code=303)
    except Exception as exc:
        return RedirectResponse(f"/backup/?erro={quote(str(exc))}", status_code=303)


@router.get("/download/{nome}")
async def download_backup(nome: str, user=Depends(require_permission("backup"))):
    try:
        alvo = backup_service.resolver_caminho_backup(nome)
    except ValueError as exc:
        return RedirectResponse(f"/backup/?erro={quote(str(exc))}", status_code=303)

    if alvo.is_file():
        return FileResponse(
            path=alvo,
            filename=alvo.name,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            if alvo.suffix.lower() == ".xlsx"
            else "application/octet-stream",
        )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(alvo.rglob("*")):
            if f.is_file():
                zf.write(f, arcname=f.relative_to(alvo).as_posix())
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{alvo.name}.zip"'},
    )


@router.post("/excluir")
async def excluir_backup(
    nome: str = Form(...),
    user=Depends(require_permission("backup")),
):
    try:
        backup_service.excluir_backup(nome)
        return RedirectResponse("/backup/?ok=excluido", status_code=303)
    except ValueError as exc:
        return RedirectResponse(f"/backup/?erro={quote(str(exc))}", status_code=303)
