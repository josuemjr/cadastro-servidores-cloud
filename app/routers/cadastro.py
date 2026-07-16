"""Router CRUD de cadastro de servidores."""

from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from app.core.jinja_env import get_templates

from app.core.config import get_settings
from app.core.constants import EDITABLE_FIELDS, FIELD_LABELS, OperacaoAuditoria
from app.core.dates import parse_date
from app.core.dependencies import require_permission
from app.core.permissions import has_permission
from app.core.templates_helper import build_template_context, render
from app.core.formatters import formatar_celular, formatar_cpf, formatar_rs_pv, parse_rg_completo
from app.services.auditoria_service import AuditoriaService
from app.services.pdf_service import PDFService
from app.services.servidor_service import get_servidor_service
from app.services.validacao_service import ValidacaoService

router = APIRouter(prefix="/cadastro", tags=["cadastro"])
settings = get_settings()
templates = get_templates()
servidores = get_servidor_service()
auditoria = AuditoriaService()
validacao = ValidacaoService(servidores)
pdf_service = PDFService()


def _ctx(request, user, **kw):
    return build_template_context(
        request, user,
        field_labels=FIELD_LABELS,
        **kw,
    )


def _ctx_form(request, user, **kw):
    """Contexto de formulário — carrega listas (mais pesado)."""
    return _ctx(request, user, listas=servidores.get_listas(), **kw)


def _form_to_dict(form) -> dict:
    from app.core.strings import normalizar_texto
    from app.core.constants import CAMPOS_EMERGENCIA, CAMPOS_PESSOAIS_EXTRA

    data = {}
    date_fields = {"nascimento", "data"}
    skip_fields = {"id_servidor", "dig", "rg"}
    campos = list(dict.fromkeys([*EDITABLE_FIELDS, *CAMPOS_EMERGENCIA, *CAMPOS_PESSOAIS_EXTRA]))
    for field in campos:
        if field in skip_fields:
            continue
        if field not in form:
            continue
        val = form.get(field)
        texto = normalizar_texto(val if val is not None else "")
        if texto is None:
            data[field] = None
            continue
        if field in date_fields:
            parsed = parse_date(texto)
            data[field] = parsed if parsed else texto
        elif field == "rs_pv":
            fmt = formatar_rs_pv(texto)
            data[field] = fmt if fmt else texto
        elif field in {"celular", "telefone", "telefone2"}:
            fmt = formatar_celular(texto)
            data[field] = fmt if fmt else texto
        elif field == "cpf":
            fmt = formatar_cpf(texto)
            data[field] = fmt if fmt else texto
        else:
            data[field] = texto
    rg_val = form.get("rg")
    if rg_val is not None:
        if str(rg_val).strip() and normalizar_texto(rg_val) is not None:
            body, dig = parse_rg_completo(rg_val)
            data["rg"] = body
            data["dig"] = dig
        else:
            data["rg"] = None
            data["dig"] = None
    # Situação Ativo/Inativo (não faz parte do mapa Excel EDITABLE_FIELDS)
    if "ativo" in form:
        raw_ativo = str(form.get("ativo") or "").strip().lower()
        data["ativo"] = raw_ativo in {"1", "true", "sim", "ativo", "on", "yes"}
    return data


@router.get("/", response_class=HTMLResponse)
async def consulta(request: Request, user=Depends(require_permission("consultar"))):
    msg_code = request.query_params.get("msg", "")
    nome = (request.query_params.get("nome") or "").strip()
    visao = (request.query_params.get("visao") or "ativos").strip().lower()
    if visao not in ("ativos", "todos", "inativos"):
        visao = "ativos"

    if visao == "todos":
        lista = servidores.list_for_consulta("todos")
    elif visao == "inativos":
        lista = servidores.list_for_consulta("inativos")
    else:
        lista = servidores.list_for_consulta("ativos")

    msg = ""
    if msg_code == "excluido":
        msg = "Servidor excluído logicamente com sucesso."
    elif msg_code == "erro_exclusao":
        msg = "Não foi possível excluir: servidor não encontrado."
    elif msg_code == "incluido":
        msg = f"Servidor {nome} incluído com sucesso." if nome else "Servidor incluído com sucesso."
    elif msg_code == "alterado":
        msg = f"Servidor {nome} alterado com sucesso." if nome else "Cadastro alterado com sucesso."
    elif msg_code:
        msg = msg_code

    return render(
        templates, request, "cadastro/consulta.html",
        _ctx(
            request, user,
            servidores=lista,
            msg=msg or None,
            visao=visao,
            q_rapido=request.query_params.get("q", ""),
        ),
    )


@router.get("/api/busca")
async def busca_api(q: str = "", user=Depends(require_permission("consultar"))):
    return [
        {"id_servidor": s.id_servidor, "nome": s.nome, "cargo_funcao": s.cargo_funcao,
         "perfil": s.perfil, "cat": s.cat}
        for s in servidores.busca_rapida(q)
    ]


def _sem_permissao(request, user, acao: str, titulo: str):
    from app.core.constants import PERFIL_LABELS
    return render(templates, request, "cadastro/sem_permissao.html", _ctx(
        request, user,
        acao=acao,
        titulo=titulo,
        perfil_label=PERFIL_LABELS.get(user.perfil, user.perfil.value.title()),
    ))


@router.get("/incluir", response_class=HTMLResponse)
async def incluir_form(request: Request, user=Depends(require_permission("consultar"))):
    if not has_permission(user, "incluir"):
        return _sem_permissao(request, user, "inclusão de servidores", "Inclusão")
    return render(templates, request, "cadastro/formulario.html",
                  _ctx_form(request, user, modo="incluir", servidor=None, next_id=servidores.get_next_id()))


@router.post("/incluir")
async def incluir_post(request: Request, user=Depends(require_permission("incluir"))):
    form = await request.form()
    data = _form_to_dict(form)
    erros = validacao.validar_servidor(data, modo="incluir")
    if erros:
        return render(templates, request, "cadastro/formulario.html",
                      _ctx_form(request, user, modo="incluir", servidor=data, erros=erros,
                            next_id=servidores.get_next_id()),
                      status_code=400)
    srv = servidores.create(data)
    auditoria.registrar(user.username, user.ip, OperacaoAuditoria.INCLUSAO, srv.id_servidor or srv.nome)
    nome_q = quote(srv.nome or "")
    return RedirectResponse(
        f"/cadastro/?msg=incluido&nome={nome_q}",
        status_code=303,
    )


@router.get("/alterar", response_class=HTMLResponse)
async def alterar_busca(request: Request, user=Depends(require_permission("consultar"))):
    if not has_permission(user, "alterar"):
        return _sem_permissao(request, user, "alteração de servidores", "Alteração")
    return render(templates, request, "cadastro/alterar_busca.html", _ctx(request, user))


@router.post("/alterar/buscar")
async def alterar_buscar(
    request: Request,
    termo: str = Form(""),
    tipo: str = Form("nome"),
    user=Depends(require_permission("alterar")),
):
    # Inclui inativos para poder reativar pela Situação no formulário
    if tipo == "id":
        results = servidores.search(id_servidor=termo, apenas_ativos=False)
    elif tipo == "cpf":
        results = servidores.search(cpf=termo, apenas_ativos=False)
    elif tipo == "rg":
        results = servidores.search(rg=termo, apenas_ativos=False)
    else:
        results = servidores.search(termo=termo, apenas_ativos=False)
    return render(templates, request, "cadastro/alterar_busca.html",
                  _ctx(request, user, results=results, termo=termo, tipo=tipo))


@router.get("/alterar/{id_servidor}", response_class=HTMLResponse)
async def alterar_form(id_servidor: str, request: Request, user=Depends(require_permission("alterar"))):
    srv = servidores.get_by_id(id_servidor)
    if not srv:
        return RedirectResponse("/cadastro/alterar", status_code=303)
    return render(templates, request, "cadastro/formulario.html",
                  _ctx_form(request, user, modo="alterar", servidor=srv.to_dict()))


@router.post("/alterar/{id_servidor}")
async def alterar_post(id_servidor: str, request: Request, user=Depends(require_permission("alterar"))):
    srv = servidores.get_by_id(id_servidor)
    if not srv:
        return RedirectResponse("/cadastro/alterar", status_code=303)
    form = await request.form()
    data = _form_to_dict(form)
    erros = validacao.validar_servidor(data, modo="alterar", id_servidor=id_servidor)
    if erros:
        merged = {**srv.to_dict(), **data}
        return render(
            templates, request, "cadastro/formulario.html",
            _ctx_form(request, user, modo="alterar", servidor=merged, erros=erros),
            status_code=400,
        )
    anterior = srv.to_dict()
    updated = servidores.update(id_servidor, data)
    auditoria.registrar_alteracoes(user.username, user.ip, id_servidor, anterior, updated.to_dict())
    nome_q = quote(updated.nome or "")
    visao = "ativos" if updated.ativo else "inativos"
    return RedirectResponse(
        f"/cadastro/?visao={visao}&msg=alterado&nome={nome_q}",
        status_code=303,
    )


@router.get("/excluir", response_class=HTMLResponse)
async def excluir_busca(request: Request, user=Depends(require_permission("consultar"))):
    if not has_permission(user, "excluir"):
        return _sem_permissao(request, user, "exclusão de servidores", "Exclusão")
    return render(templates, request, "cadastro/excluir.html", _ctx(request, user))


@router.post("/excluir/{id_servidor}")
async def excluir_post(id_servidor: str, request: Request, user=Depends(require_permission("excluir"))):
    ok = servidores.delete_logical(id_servidor)
    if not ok:
        return RedirectResponse("/cadastro/?msg=erro_exclusao", status_code=303)
    auditoria.registrar(user.username, user.ip, OperacaoAuditoria.EXCLUSAO, id_servidor)
    return RedirectResponse("/cadastro/?msg=excluido", status_code=303)


@router.get("/ficha/{id_servidor}", response_class=HTMLResponse)
async def ficha(id_servidor: str, request: Request, user=Depends(require_permission("consultar"))):
    srv = servidores.get_by_id(id_servidor)
    if not srv:
        return RedirectResponse("/cadastro/", status_code=303)
    return render(templates, request, "cadastro/ficha.html", _ctx(request, user, servidor=srv.to_dict()))


@router.get("/ficha/{id_servidor}/pdf")
async def ficha_pdf(id_servidor: str, user=Depends(require_permission("consultar"))):
    srv = servidores.get_by_id(id_servidor)
    if not srv:
        return RedirectResponse("/cadastro/", status_code=303)
    pdf = pdf_service.gerar_ficha(srv.to_dict())
    auditoria.registrar(user.username, user.ip, OperacaoAuditoria.EXPORTACAO, id_servidor, detalhes="PDF Ficha")
    return StreamingResponse(iter([pdf]), media_type="application/pdf",
                             headers={"Content-Disposition": f"inline; filename=ficha_{id_servidor}.pdf"})
