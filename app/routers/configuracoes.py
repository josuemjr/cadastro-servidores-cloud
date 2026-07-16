"""Router configurações e usuários."""

from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from app.core.jinja_env import get_templates
from pydantic import ValidationError

from app.core.config import get_settings
from app.core.constants import (
    LISTAS_GERENCIADAS,
    LISTAS_MODULOS,
    PERFIL_LABELS,
    OperacaoAuditoria,
    PerfilUsuario,
    modulo_da_lista,
)
from app.core.dependencies import require_permission
from app.core.templates_helper import build_template_context, render
from app.schemas.usuario import UsuarioCreate, UsuarioUpdate
from app.services.auditoria_service import AuditoriaService
from app.services.excel_service import get_excel_service
from app.services.lista_service import get_lista_service
from app.services.servidor_service import get_servidor_service
from app.services.usuario_service import UsuarioService

router = APIRouter(prefix="/configuracoes", tags=["configuracoes"])
router_users = APIRouter(prefix="/usuarios", tags=["usuarios"])
settings = get_settings()
templates = get_templates()
usuario_service = UsuarioService()
auditoria = AuditoriaService()
servidores = get_servidor_service()
excel = get_excel_service()
lista_service = get_lista_service()


def _ctx_base(user):
    return build_template_context(
        user=user,
        perfis=list(PerfilUsuario),
        perfil_labels=PERFIL_LABELS,
    )


@router.get("/", response_class=HTMLResponse)
async def configuracoes_page(
    request: Request,
    msg: str = "",
    erro: str = "",
    user=Depends(require_permission("configuracoes")),
):
    preview = None
    try:
        preview = servidores.preview_importacao_excel(excel)
    except Exception:
        preview = None
    return render(
        templates, request, "configuracoes/index.html",
        build_template_context(
            request, user,
            settings=settings,
            msg=msg,
            erro=erro,
            import_preview=preview,
        ),
    )


@router.get("/listas", response_class=HTMLResponse)
async def listas_page(
    request: Request,
    lista: str = "perfil",
    msg: str = "",
    erro: str = "",
    user=Depends(require_permission("configuracoes")),
):
    if lista not in LISTAS_GERENCIADAS:
        lista = "perfil"
    itens = lista_service.get_lista(lista)
    return render(
        templates, request, "configuracoes/listas.html",
        build_template_context(
            request, user,
            listas_gerenciadas=LISTAS_GERENCIADAS,
            listas_modulos=LISTAS_MODULOS,
            modulo_ativo=modulo_da_lista(lista),
            lista_ativa=lista,
            lista_rotulo=LISTAS_GERENCIADAS[lista],
            itens=itens,
            msg=msg,
            erro=erro,
        ),
    )


@router.post("/listas/incluir")
async def listas_incluir(
    lista: str = Form(...),
    valor: str = Form(...),
    user=Depends(require_permission("configuracoes")),
):
    try:
        lista_service.incluir(lista, valor)
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.INCLUSAO,
            detalhes=f"Lista {LISTAS_GERENCIADAS.get(lista, lista)}: {valor.strip()}",
        )
        return RedirectResponse(f"/configuracoes/listas?lista={lista}&msg=Incluído", status_code=303)
    except ValueError as exc:
        return RedirectResponse(
            f"/configuracoes/listas?lista={lista}&erro={quote(str(exc))}", status_code=303,
        )


@router.post("/listas/alterar")
async def listas_alterar(
    lista: str = Form(...),
    valor_antigo: str = Form(...),
    valor_novo: str = Form(...),
    user=Depends(require_permission("configuracoes")),
):
    try:
        lista_service.alterar(lista, valor_antigo, valor_novo)
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.ALTERACAO,
            detalhes=f"Lista {LISTAS_GERENCIADAS.get(lista, lista)}: {valor_antigo} → {valor_novo.strip()}",
        )
        return RedirectResponse(f"/configuracoes/listas?lista={lista}&msg=Alterado", status_code=303)
    except ValueError as exc:
        return RedirectResponse(
            f"/configuracoes/listas?lista={lista}&erro={quote(str(exc))}", status_code=303,
        )


@router.post("/listas/excluir")
async def listas_excluir(
    lista: str = Form(...),
    valor: str = Form(...),
    user=Depends(require_permission("configuracoes")),
):
    try:
        lista_service.excluir(lista, valor)
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.EXCLUSAO,
            detalhes=f"Lista {LISTAS_GERENCIADAS.get(lista, lista)}: {valor}",
        )
        return RedirectResponse(f"/configuracoes/listas?lista={lista}&msg=Excluído", status_code=303)
    except ValueError as exc:
        return RedirectResponse(
            f"/configuracoes/listas?lista={lista}&erro={quote(str(exc))}", status_code=303,
        )


@router.post("/listas/importar-excel")
async def listas_importar_excel(user=Depends(require_permission("configuracoes"))):
    try:
        total = lista_service.importar_do_excel(excel)
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.ALTERACAO,
            detalhes=f"Importação de listas do Excel ({total} itens)",
        )
        return RedirectResponse(
            f"/configuracoes/listas?msg=Importado+({total}+itens)", status_code=303,
        )
    except Exception as exc:
        return RedirectResponse(
            f"/configuracoes/listas?erro={quote(str(exc))}", status_code=303,
        )


@router.post("/servidores/importar-excel")
async def servidores_importar_excel(
    request: Request,
    confirmacao: str = Form(""),
    user=Depends(require_permission("configuracoes")),
):
    if (confirmacao or "").strip().upper() != "RESTAURAR":
        return RedirectResponse(
            "/configuracoes/?erro=" + quote(
                "Confirmação inválida. Digite RESTAURAR para restaurar do Excel."
            ),
            status_code=303,
        )
    try:
        preview = servidores.preview_importacao_excel(excel)
        total = servidores.importar_do_excel(excel, confirmar=True)
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.ALTERACAO,
            detalhes=(
                f"Importação de servidores do Excel ({total} registros; "
                f"antes no banco: {preview.get('db_total', '?')})"
            ),
        )
        return RedirectResponse(
            f"/configuracoes/?msg=" + quote(
                f"Servidores importados ({total}). Anterior no banco: {preview.get('db_total', 0)}."
            ),
            status_code=303,
        )
    except Exception as exc:
        return RedirectResponse(f"/configuracoes/?erro={quote(str(exc))}", status_code=303)


@router_users.get("/", response_class=HTMLResponse)
async def usuarios_page(
    request: Request,
    msg: str = "",
    erro: str = "",
    user=Depends(require_permission("usuarios")),
):
    usuarios = usuario_service.listar()
    ctx = _ctx_base(user)
    ctx.update({"usuarios": usuarios, "msg": msg, "erro": erro})
    return render(templates, request, "usuarios/index.html", ctx)


@router_users.get("/incluir", response_class=HTMLResponse)
async def usuarios_incluir_page(
    request: Request,
    erro: str = "",
    user=Depends(require_permission("usuarios")),
):
    ctx = _ctx_base(user)
    ctx.update({"erro": erro, "modo": "incluir"})
    return render(templates, request, "usuarios/formulario.html", ctx)


@router_users.get("/{username}", response_class=HTMLResponse)
async def usuarios_ver_page(
    username: str,
    request: Request,
    user=Depends(require_permission("usuarios")),
):
    alvo = usuario_service.obter(username)
    if not alvo:
        return RedirectResponse("/usuarios/?erro=usuario_nao_encontrado", status_code=303)
    ctx = _ctx_base(user)
    ctx.update({"alvo": alvo})
    return render(templates, request, "usuarios/ver.html", ctx)


@router_users.get("/{username}/alterar", response_class=HTMLResponse)
async def usuarios_alterar_page(
    username: str,
    request: Request,
    erro: str = "",
    user=Depends(require_permission("usuarios")),
):
    alvo = usuario_service.obter(username)
    if not alvo:
        return RedirectResponse("/usuarios/?erro=usuario_nao_encontrado", status_code=303)
    ctx = _ctx_base(user)
    ctx.update({"alvo": alvo, "erro": erro, "modo": "alterar"})
    return render(templates, request, "usuarios/formulario.html", ctx)


@router_users.post("/criar")
async def criar_usuario(
    username: str = Form(...),
    nome: str = Form(...),
    perfil: str = Form(...),
    password: str = Form(...),
    user=Depends(require_permission("usuarios")),
):
    try:
        usuario_service.criar(UsuarioCreate(
            username=username.strip(),
            nome=nome.strip(),
            perfil=PerfilUsuario(perfil),
            password=password,
        ))
        return RedirectResponse("/usuarios/?msg=criado", status_code=303)
    except ValidationError as exc:
        msgs = "; ".join(
            f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()
        )
        return RedirectResponse(
            f"/usuarios/incluir?erro={quote(msgs)}", status_code=303,
        )
    except ValueError as exc:
        return RedirectResponse(
            f"/usuarios/incluir?erro={quote(str(exc))}", status_code=303,
        )


@router_users.post("/{username}/alterar")
async def alterar_usuario(
    username: str,
    nome: str = Form(...),
    perfil: str = Form(...),
    password: str = Form(""),
    ativo: str = Form("1"),
    user=Depends(require_permission("usuarios")),
):
    try:
        dados = UsuarioUpdate(
            nome=nome.strip(),
            perfil=PerfilUsuario(perfil),
            ativo=ativo == "1",
        )
        if password.strip():
            dados.password = password
        usuario_service.atualizar(username, dados)
        return RedirectResponse(f"/usuarios/?msg=alterado", status_code=303)
    except ValidationError as exc:
        msgs = "; ".join(
            f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()
        )
        return RedirectResponse(
            f"/usuarios/{username}/alterar?erro={quote(msgs)}", status_code=303,
        )
    except ValueError as exc:
        return RedirectResponse(
            f"/usuarios/{username}/alterar?erro={quote(str(exc))}", status_code=303,
        )


@router_users.post("/{username}/excluir")
async def excluir_usuario(username: str, user=Depends(require_permission("usuarios"))):
    try:
        usuario_service.excluir(username)
        return RedirectResponse("/usuarios/?msg=excluido", status_code=303)
    except ValueError as exc:
        return RedirectResponse(
            f"/usuarios/?erro={quote(str(exc))}", status_code=303,
        )
