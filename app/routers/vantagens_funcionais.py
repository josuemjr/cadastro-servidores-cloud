"""Router Vantagens Funcionais (módulo isolado)."""

from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from pydantic import ValidationError

from app.core.constants import OperacaoAuditoria
from app.core.dependencies import require_permission
from app.core.formatters import formatar_data
from app.core.jinja_env import get_templates
from app.core.permissions import has_permission
from app.core.templates_helper import build_template_context, render
from app.models.relatorios import RelatorioConfig
from app.schemas.vantagens_funcionais import ParametrosForm, VantagemAtsForm, VantagemLpForm
from app.services.auditoria_service import AuditoriaService
from app.services.pdf_service import PDFService
from app.services.servidor_service import get_servidor_service
from app.services.vantagens_funcionais_service import ABAS, get_vantagens_funcionais_service

router = APIRouter(prefix="/vantagens-funcionais", tags=["vantagens-funcionais"])
templates = get_templates()
vf = get_vantagens_funcionais_service()
servidores = get_servidor_service()
auditoria = AuditoriaService()
pdf_service = PDFService()


def _listas_cargo_se_formulario(*, precisa_formulario: bool) -> dict:
    if not precisa_formulario:
        return {"cargo": []}
    try:
        return servidores.get_listas_cargo()
    except Exception:
        return {"cargo": []}


def _ctx(request, user, *, precisa_formulario: bool = False, **kw):
    return build_template_context(
        request, user,
        contagens=vf.contar(),
        parametros=vf.get_parametros(),
        opcoes_numero_ats=vf.opcoes_numero_ats(),
        listas=_listas_cargo_se_formulario(precisa_formulario=precisa_formulario),
        **kw,
    )


def _redir(aba: str = "painel", msg: str = "", erro: str = "", q: str = "") -> RedirectResponse:
    parts = [f"aba={quote(aba)}"]
    if msg:
        parts.append(f"msg={quote(msg)}")
    if erro:
        parts.append(f"erro={quote(erro)}")
    if q:
        parts.append(f"q={quote(q)}")
    return RedirectResponse(f"/vantagens-funcionais/?{'&'.join(parts)}", status_code=303)


@router.get("/", response_class=HTMLResponse)
async def pagina(
    request: Request,
    aba: str = "painel",
    q: str = "",
    user=Depends(require_permission("consultar")),
):
    if aba not in ABAS:
        aba = "painel"
    if aba == "parametros" and not has_permission(user, "configuracoes"):
        return _redir("painel", erro="Somente administrador altera parâmetros.")

    pode_editar = has_permission(user, "alterar") or has_permission(user, "incluir")
    precisa_form = pode_editar and aba in ("ats", "lp")
    ctx_extra: dict = {
        "aba": aba,
        "q": q,
        "msg": request.query_params.get("msg"),
        "erro": request.query_params.get("erro"),
        "editando": None,
        "painel": vf.painel() if aba == "painel" else None,
        "itens_ats": vf.listar_ats(q=q) if aba == "ats" else [],
        "itens_lp": vf.listar_lp(q=q) if aba == "lp" else [],
        "historicos": vf.listar_historico(q=q, limite=50) if aba == "painel" else [],
    }
    return render(
        templates,
        request,
        "vantagens_funcionais/index.html",
        _ctx(request, user, precisa_formulario=precisa_form, **ctx_extra),
    )


@router.get("/alterar/ats/{id_reg}", response_class=HTMLResponse)
async def alterar_ats_form(request: Request, id_reg: str, user=Depends(require_permission("alterar"))):
    item = vf.get_ats(id_reg)
    if not item:
        return _redir("ats", erro="Registro ATS não encontrado")
    return render(templates, request, "vantagens_funcionais/index.html", _ctx(
        request, user,
        precisa_formulario=True,
        aba="ats", q="", msg=None, erro=None,
        editando=item, edit_tipo="ats",
        painel=None,
        itens_ats=vf.listar_ats(),
        itens_lp=[], historicos=[],
    ))


@router.get("/alterar/lp/{id_reg}", response_class=HTMLResponse)
async def alterar_lp_form(request: Request, id_reg: str, user=Depends(require_permission("alterar"))):
    item = vf.get_lp(id_reg)
    if not item:
        return _redir("lp", erro="Registro LP não encontrado")
    return render(templates, request, "vantagens_funcionais/index.html", _ctx(
        request, user,
        precisa_formulario=True,
        aba="lp", q="", msg=None, erro=None,
        editando=item, edit_tipo="lp",
        painel=None,
        itens_ats=[], itens_lp=vf.listar_lp(),
        historicos=[],
    ))


@router.post("/incluir/ats")
async def incluir_ats(
    nome: str = Form(...),
    cpf: str = Form(...),
    cargo_funcao: str = Form(...),
    data_ultimo_ats: str = Form(...),
    numero_ats: str = Form(...),
    observacoes: str = Form(""),
    user=Depends(require_permission("incluir")),
):
    try:
        form = VantagemAtsForm(
            nome=nome, cpf=cpf, cargo_funcao=cargo_funcao,
            data_ultimo_ats=data_ultimo_ats, numero_ats=numero_ats, observacoes=observacoes,
        )
        reg = vf.create_ats(form.model_dump(), usuario=user.username)
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.INCLUSAO, registro=reg["id"],
            detalhes=f"ATS: {reg['nome']}",
        )
        return _redir("ats", msg=f"ATS {reg['id']} cadastrado")
    except (ValidationError, ValueError) as e:
        msg = e.errors()[0].get("msg", str(e)) if isinstance(e, ValidationError) else str(e)
        return _redir("ats", erro=msg)


@router.post("/alterar/ats/{id_reg}")
async def alterar_ats(
    id_reg: str,
    nome: str = Form(...),
    cpf: str = Form(...),
    cargo_funcao: str = Form(...),
    data_ultimo_ats: str = Form(...),
    numero_ats: str = Form(...),
    observacoes: str = Form(""),
    user=Depends(require_permission("alterar")),
):
    try:
        form = VantagemAtsForm(
            nome=nome, cpf=cpf, cargo_funcao=cargo_funcao,
            data_ultimo_ats=data_ultimo_ats, numero_ats=numero_ats, observacoes=observacoes,
        )
        reg = vf.update_ats(id_reg, form.model_dump(), usuario=user.username)
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.ALTERACAO, registro=id_reg,
            detalhes=f"ATS: {reg['nome']}",
        )
        return _redir("ats", msg="ATS atualizado")
    except (ValidationError, ValueError) as e:
        msg = e.errors()[0].get("msg", str(e)) if isinstance(e, ValidationError) else str(e)
        return _redir("ats", erro=msg)


@router.post("/excluir/ats")
async def excluir_ats(id_reg: str = Form(...), user=Depends(require_permission("excluir"))):
    if vf.delete_ats(id_reg):
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.EXCLUSAO, registro=id_reg, detalhes="ATS excluído",
        )
        return _redir("ats", msg="ATS excluído")
    return _redir("ats", erro="Registro não encontrado")


@router.post("/incluir/lp")
async def incluir_lp(
    nome: str = Form(...),
    cpf: str = Form(...),
    cargo_funcao: str = Form(...),
    data_ultima_lp_inicio: str = Form(...),
    data_ultima_lp_fim: str = Form(...),
    numero_lp: str = Form(...),
    observacoes: str = Form(""),
    user=Depends(require_permission("incluir")),
):
    try:
        form = VantagemLpForm(
            nome=nome, cpf=cpf, cargo_funcao=cargo_funcao,
            data_ultima_lp_inicio=data_ultima_lp_inicio,
            data_ultima_lp_fim=data_ultima_lp_fim,
            numero_lp=numero_lp, observacoes=observacoes,
        )
        reg = vf.create_lp(form.model_dump(), usuario=user.username)
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.INCLUSAO, registro=reg["id"],
            detalhes=f"LP: {reg['nome']}",
        )
        return _redir("lp", msg=f"LP {reg['id']} cadastrada")
    except (ValidationError, ValueError) as e:
        msg = e.errors()[0].get("msg", str(e)) if isinstance(e, ValidationError) else str(e)
        return _redir("lp", erro=msg)


@router.post("/alterar/lp/{id_reg}")
async def alterar_lp(
    id_reg: str,
    nome: str = Form(...),
    cpf: str = Form(...),
    cargo_funcao: str = Form(...),
    data_ultima_lp_inicio: str = Form(...),
    data_ultima_lp_fim: str = Form(...),
    numero_lp: str = Form(...),
    observacoes: str = Form(""),
    user=Depends(require_permission("alterar")),
):
    try:
        form = VantagemLpForm(
            nome=nome, cpf=cpf, cargo_funcao=cargo_funcao,
            data_ultima_lp_inicio=data_ultima_lp_inicio,
            data_ultima_lp_fim=data_ultima_lp_fim,
            numero_lp=numero_lp, observacoes=observacoes,
        )
        reg = vf.update_lp(id_reg, form.model_dump(), usuario=user.username)
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.ALTERACAO, registro=id_reg,
            detalhes=f"LP: {reg['nome']}",
        )
        return _redir("lp", msg="LP atualizada")
    except (ValidationError, ValueError) as e:
        msg = e.errors()[0].get("msg", str(e)) if isinstance(e, ValidationError) else str(e)
        return _redir("lp", erro=msg)


@router.post("/excluir/lp")
async def excluir_lp(id_reg: str = Form(...), user=Depends(require_permission("excluir"))):
    if vf.delete_lp(id_reg):
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.EXCLUSAO, registro=id_reg, detalhes="LP excluída",
        )
        return _redir("lp", msg="LP excluída")
    return _redir("lp", erro="Registro não encontrado")


@router.post("/parametros")
async def salvar_parametros(
    ats_anos: int = Form(...),
    lp_anos: int = Form(...),
    limiar_alerta_dias: int = Form(90),
    user=Depends(require_permission("configuracoes")),
):
    try:
        form = ParametrosForm(ats_anos=ats_anos, lp_anos=lp_anos, limiar_alerta_dias=limiar_alerta_dias)
        vf.salvar_parametros(form.ats_anos, form.lp_anos, form.limiar_alerta_dias)
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.ALTERACAO,
            detalhes=f"Parâmetros VF: ATS={form.ats_anos}a LP={form.lp_anos}a alerta={form.limiar_alerta_dias}d",
        )
        return _redir("parametros", msg="Parâmetros salvos; previsões recalculadas")
    except (ValidationError, ValueError) as e:
        msg = e.errors()[0].get("msg", str(e)) if isinstance(e, ValidationError) else str(e)
        return _redir("parametros", erro=msg)


def _relatorio(aba: str, q: str = "") -> RelatorioConfig:
    if aba == "lp":
        itens = vf.listar_lp(q=q)
        colunas = [
            ("nome", "Nome"), ("cpf", "CPF"), ("cargo_funcao", "Cargo"),
            ("periodo_lp", "Última LP (período)"), ("proxima_prevista", "Próxima"),
            ("dias_restantes", "Dias"), ("situacao", "Situação"),
        ]
        dados = []
        for x in itens:
            r = dict(x)
            r["proxima_prevista"] = formatar_data(r.get("proxima_prevista")) or r.get("proxima_prevista")
            dados.append(r)
        return RelatorioConfig(
            titulo="Licença-Prêmio — Previsões", orientacao="landscape",
            colunas=colunas, dados=dados,
        )
    itens = vf.listar_ats(q=q)
    colunas = [
        ("nome", "Nome"), ("cpf", "CPF"), ("cargo_funcao", "Cargo"), ("numero_ats", "Nº ATS"),
        ("data_ultimo_ats", "Último ATS"), ("proxima_prevista", "Próximo"),
        ("dias_restantes", "Dias"), ("situacao", "Situação"),
    ]
    dados = []
    for x in itens:
        r = dict(x)
        r["data_ultimo_ats"] = formatar_data(r.get("data_ultimo_ats")) or r.get("data_ultimo_ats")
        r["proxima_prevista"] = formatar_data(r.get("proxima_prevista")) or r.get("proxima_prevista")
        dados.append(r)
    return RelatorioConfig(titulo="ATS — Previsões", orientacao="landscape", colunas=colunas, dados=dados)


@router.get("/pdf")
async def export_pdf(aba: str = "ats", q: str = "", user=Depends(require_permission("consultar"))):
    if aba not in ("ats", "lp"):
        aba = "ats"
    pdf = pdf_service.gerar_relatorio(_relatorio(aba, q))
    auditoria.registrar(user.username, user.ip, OperacaoAuditoria.EXPORTACAO, detalhes=f"PDF Vantagens ({aba})")
    return StreamingResponse(
        iter([pdf]), media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="vantagens_{aba}.pdf"'},
    )


@router.get("/excel")
async def export_excel(aba: str = "ats", q: str = "", user=Depends(require_permission("consultar"))):
    if aba not in ("ats", "lp"):
        aba = "ats"
    with NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
        path = Path(tmp.name)
    try:
        vf.exportar_excel(path, aba, q=q)
        data = path.read_bytes()
    finally:
        path.unlink(missing_ok=True)
    auditoria.registrar(user.username, user.ip, OperacaoAuditoria.EXPORTACAO, detalhes=f"Excel Vantagens ({aba})")
    return StreamingResponse(
        BytesIO(data),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="vantagens_{aba}.xlsx"'},
    )
