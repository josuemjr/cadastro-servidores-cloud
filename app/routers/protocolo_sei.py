"""Router Protocolo SEI."""

from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from app.core.jinja_env import get_templates
from pydantic import ValidationError

from app.core.config import get_settings
from app.core.constants import OperacaoAuditoria
from app.core.dependencies import require_permission
from app.core.templates_helper import build_template_context, render
from app.schemas.protocolo_sei import ProtocoloSeiForm
from app.services.auditoria_service import AuditoriaService
from app.services.backup_service import BackupService
from app.services.protocolo_sei_service import (
    ABAS_ATIVAS,
    ABAS_TODAS,
    STATUS_BADGE_CLASS,
    STATUS_OPCOES,
    get_protocolo_sei_service,
)
from app.services.servidor_service import get_servidor_service

router = APIRouter(prefix="/protocolo-sei", tags=["protocolo-sei"])
settings = get_settings()
templates = get_templates()
sei = get_protocolo_sei_service()
servidores = get_servidor_service()
auditoria = AuditoriaService()
backup_service = BackupService()


def _ctx(request, user, **kw):
    return build_template_context(
        request, user,
        status_opcoes=STATUS_OPCOES,
        status_badge_class=STATUS_BADGE_CLASS,
        contagens=sei.contar_abas(),
        **kw,
    )


def _redir(aba: str, msg: str = "", erro: str = "") -> RedirectResponse:
    q = f"aba={aba}"
    if msg:
        q += f"&msg={quote(msg)}"
    if erro:
        q += f"&erro={quote(erro)}"
    return RedirectResponse(f"/protocolo-sei/?{q}", status_code=303)


def _aba_apos_salvar(tipo: str, status: str) -> str:
    if status == "Concluído":
        return "concluidos"
    return tipo


@router.get("/", response_class=HTMLResponse)
async def protocolo_sei_page(
    request: Request,
    aba: str = "enviados",
    q: str = "",
    user=Depends(require_permission("consultar")),
):
    if aba not in ABAS_TODAS:
        aba = "enviados"
    itens = sei.listar(aba, q=q)
    return render(templates, request, "protocolo_sei/index.html", _ctx(
        request, user,
        aba=aba,
        q=q,
        itens=itens,
        editando=None,
        tipo_edicao=None,
        sei_status=backup_service.status_sei(),
        msg=request.query_params.get("msg"),
        erro=request.query_params.get("erro"),
    ))


@router.get("/alterar/{tipo}/{id_protocolo}", response_class=HTMLResponse)
async def alterar_form(
    request: Request,
    tipo: str,
    id_protocolo: str,
    user=Depends(require_permission("alterar")),
):
    if tipo not in ABAS_ATIVAS:
        return _redir("enviados", erro="Tipo inválido")
    item = sei.get_by_id(tipo, id_protocolo)
    if not item:
        return _redir(tipo, erro="Protocolo não encontrado")
    aba_lista = "concluidos" if item.get("status") == "Concluído" else tipo
    itens = sei.listar(aba_lista)
    editando = dict(item)
    editando["tipo"] = tipo
    return render(templates, request, "protocolo_sei/index.html", _ctx(
        request, user,
        aba=aba_lista,
        q="",
        itens=itens,
        editando=editando,
        tipo_edicao=tipo,
        sei_status=backup_service.status_sei(),
        msg=None,
        erro=None,
    ))


@router.post("/incluir/{tipo}")
async def incluir(
    tipo: str,
    n_registro_sei: str = Form(...),
    data: str = Form(...),
    assunto: str = Form(...),
    interessado: str = Form(...),
    destinatario: str = Form(""),
    origem: str = Form(""),
    observacoes: str = Form(""),
    status: str = Form(""),
    conclusao: str = Form(""),
    user=Depends(require_permission("incluir")),
):
    if tipo not in ABAS_ATIVAS:
        return _redir("enviados", erro="Tipo inválido")
    try:
        form = ProtocoloSeiForm(
            n_registro_sei=n_registro_sei,
            data=data,
            assunto=assunto,
            interessado=interessado,
            destinatario=destinatario,
            origem=origem,
            observacoes=observacoes,
            status=status,
            conclusao=conclusao or None,
        )
    except ValidationError as e:
        return _redir(tipo, erro=e.errors()[0].get("msg", "Dados inválidos"))
    payload = form.model_dump()
    try:
        reg = sei.create(tipo, payload)
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.INCLUSAO,
            registro=reg["id"],
            detalhes=f"Protocolo SEI {tipo}: {reg['n_registro_sei']} — {reg['assunto']}",
        )
        return _redir(_aba_apos_salvar(tipo, reg["status"]), msg=f"Protocolo {reg['n_registro_sei']} incluído")
    except ValueError as e:
        return _redir(tipo, erro=str(e))


@router.post("/alterar/{tipo}/{id_protocolo}")
async def alterar(
    tipo: str,
    id_protocolo: str,
    n_registro_sei: str = Form(...),
    data: str = Form(...),
    assunto: str = Form(...),
    interessado: str = Form(...),
    destinatario: str = Form(""),
    origem: str = Form(""),
    observacoes: str = Form(""),
    status: str = Form(""),
    conclusao: str = Form(""),
    user=Depends(require_permission("alterar")),
):
    if tipo not in ABAS_ATIVAS:
        return _redir("enviados", erro="Tipo inválido")
    try:
        form = ProtocoloSeiForm(
            n_registro_sei=n_registro_sei,
            data=data,
            assunto=assunto,
            interessado=interessado,
            destinatario=destinatario,
            origem=origem,
            observacoes=observacoes,
            status=status,
            conclusao=conclusao or None,
        )
    except ValidationError as e:
        return _redir(tipo, erro=e.errors()[0].get("msg", "Dados inválidos"))
    payload = form.model_dump()
    try:
        reg = sei.update(tipo, id_protocolo, payload)
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.ALTERACAO,
            registro=id_protocolo,
            detalhes=f"Protocolo SEI {tipo}: {reg['n_registro_sei']} — {reg['assunto']}",
        )
        return _redir(
            _aba_apos_salvar(tipo, reg["status"]),
            msg=f"Protocolo {reg['n_registro_sei']} alterado",
        )
    except ValueError as e:
        return _redir(tipo, erro=str(e))


@router.post("/excluir/{tipo}")
async def excluir(
    tipo: str,
    id_protocolo: str = Form(...),
    user=Depends(require_permission("excluir")),
):
    if tipo not in ABAS_ATIVAS:
        return _redir("enviados", erro="Tipo inválido")
    item = sei.get_by_id(tipo, id_protocolo)
    ok = sei.delete(tipo, id_protocolo)
    if ok:
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.EXCLUSAO,
            registro=id_protocolo,
            detalhes=f"Protocolo SEI {tipo} excluído (lógico)",
        )
        aba = "concluidos" if item and item.get("status") == "Concluído" else tipo
        return _redir(aba, msg="Protocolo excluído")
    return _redir(tipo, erro="Protocolo não encontrado")


@router.post("/restaurar/{tipo}")
async def restaurar_protocolo(
    tipo: str,
    id_protocolo: str = Form(...),
    user=Depends(require_permission("alterar")),
):
    if tipo not in ABAS_ATIVAS:
        return _redir("enviados", erro="Tipo inválido")
    ok = sei.restaurar(tipo, id_protocolo)
    if ok:
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.ALTERACAO,
            registro=id_protocolo,
            detalhes=f"Protocolo SEI {tipo} restaurado",
        )
        return _redir(tipo, msg="Protocolo restaurado")
    return _redir(tipo, erro="Protocolo não encontrado ou já ativo")


@router.post("/excluir-todos")
async def excluir_todos(user=Depends(require_permission("excluir"))):
    """Apaga todos os protocolos SEI. Somente administrador (permissão excluir)."""
    totais = sei.limpar_tudo()
    auditoria.registrar(
        user.username, user.ip, OperacaoAuditoria.EXCLUSAO,
        detalhes=(
            f"Exclusão total Protocolo SEI "
            f"({totais['enviados']} enviados, {totais['recebidos']} recebidos)"
        ),
    )
    return _redir(
        "enviados",
        msg=(
            f"Todos os protocolos foram excluídos "
            f"({totais['enviados']} enviados, {totais['recebidos']} recebidos)."
        ),
    )


@router.get("/excluir-todos")
async def excluir_todos_get(user=Depends(require_permission("excluir"))):
    """Evita 404 JSON se a URL for aberta por GET (ex.: atualizar após POST)."""
    return _redir("enviados", erro="Use o botão Excluir todos na página do Protocolo SEI.")


@router.post("/backup-excel")
async def backup_excel(user=Depends(require_permission("backup"))):
    try:
        dest = backup_service.criar_backup_excel_protocolo_sei()
        return _redir("enviados", msg=f"Backup Excel gerado: {dest.name}")
    except Exception as e:
        return _redir("enviados", erro=str(e))


@router.post("/restaurar-excel")
async def restaurar_excel(user=Depends(require_permission("backup"))):
    try:
        totais = sei.importar_do_excel()
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.ALTERACAO,
            detalhes=(
                f"Restauração Protocolo SEI do Excel "
                f"({totais['enviados']} enviados, {totais['recebidos']} recebidos)"
            ),
        )
        return _redir(
            "enviados",
            msg=f"Restaurado: {totais['enviados']} enviados, {totais['recebidos']} recebidos",
        )
    except Exception as e:
        return _redir("enviados", erro=str(e))
