"""Router Prontuário Funcional."""

from io import BytesIO
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from pydantic import ValidationError

from app.core.jinja_env import get_templates
from app.core.config import get_settings
from app.core.constants import OperacaoAuditoria
from app.core.dependencies import require_permission
from app.core.formatters import formatar_data
from app.core.permissions import has_permission
from app.core.templates_helper import build_template_context, render
from app.models.relatorios import RelatorioConfig
from app.schemas.prontuario_funcional import MOTIVOS, ProntuarioFuncionalForm
from app.services.auditoria_service import AuditoriaService
from app.services.pdf_service import PDFService
from app.services.prontuario_funcional_service import (
    ABAS,
    get_prontuario_funcional_service,
)
from app.services.servidor_service import get_servidor_service

router = APIRouter(prefix="/prontuario-funcional", tags=["prontuario-funcional"])
settings = get_settings()
templates = get_templates()
pf = get_prontuario_funcional_service()
servidores = get_servidor_service()
auditoria = AuditoriaService()
pdf_service = PDFService()


def _listas_cargo_se_formulario(*, precisa_formulario: bool) -> dict:
    """Só carrega cargos quando o formulário de inclusão/edição está na tela."""
    if not precisa_formulario:
        return {"cargo": []}
    try:
        return servidores.get_listas_cargo()
    except Exception:
        return {"cargo": []}


def _ctx(request, user, *, precisa_formulario: bool = False, **kw):
    return build_template_context(
        request, user,
        motivos=MOTIVOS,
        contagens=pf.contar(),
        listas=_listas_cargo_se_formulario(precisa_formulario=precisa_formulario),
        **kw,
    )


def _redir(aba: str = "recebidos", msg: str = "", erro: str = "", **extra) -> RedirectResponse:
    parts = [f"aba={quote(aba)}"]
    if msg:
        parts.append(f"msg={quote(msg)}")
    if erro:
        parts.append(f"erro={quote(erro)}")
    for k, v in extra.items():
        if v is not None and str(v) != "":
            parts.append(f"{k}={quote(str(v))}")
    return RedirectResponse(f"/prontuario-funcional/?{'&'.join(parts)}", status_code=303)


def _form_payload(
    nome: str,
    cpf: str,
    cargo_funcao: str,
    unidade_escolar: str,
    motivo: str,
    a_partir_de: str,
    observacoes: str,
) -> ProntuarioFuncionalForm:
    return ProntuarioFuncionalForm(
        nome=nome,
        cpf=cpf,
        cargo_funcao=cargo_funcao,
        unidade_escolar=unidade_escolar,
        motivo=motivo,
        a_partir_de=a_partir_de,
        observacoes=observacoes,
    )


def _filtros_request(request: Request) -> dict:
    return {
        "q": request.query_params.get("q", ""),
        "motivo": request.query_params.get("motivo", ""),
        "unidade": request.query_params.get("unidade", ""),
        "data_ini": request.query_params.get("data_ini", ""),
        "data_fim": request.query_params.get("data_fim", ""),
        "status": request.query_params.get("status", ""),
    }


def _montar_relatorio(tipo: str, filtros: dict) -> RelatorioConfig:
    itens = pf.listar(tipo, **filtros)
    titulo = {
        "recebidos": "Prontuários Funcionais Recebidos",
        "enviados": "Prontuários Funcionais Enviados",
        "historico": "Histórico — Prontuário Funcional",
    }.get(tipo, "Prontuário Funcional")
    sub = []
    if filtros.get("data_ini") or filtros.get("data_fim"):
        sub.append(
            f"Período: {formatar_data(filtros.get('data_ini')) or '…'} "
            f"a {formatar_data(filtros.get('data_fim')) or '…'}"
        )
    if filtros.get("motivo"):
        sub.append(f"Motivo: {filtros['motivo']}")
    if filtros.get("unidade"):
        sub.append(f"Unidade: {filtros['unidade']}")
    if filtros.get("q"):
        sub.append(f"Busca: {filtros['q']}")
    if filtros.get("status") == "registrado":
        sub.append("Status: Pendentes (registrado)")
    elif filtros.get("status") == "confirmado":
        sub.append("Status: Confirmados")

    unidade_label = "Origem" if tipo == "recebidos" else (
        "Destino" if tipo == "enviados" else "Unidade"
    )
    colunas = [
        ("tipo_label", "Tipo"),
        ("nome", "Nome"),
        ("cpf", "CPF"),
        ("cargo_funcao", "Cargo/Função"),
        ("unidade_escolar", unidade_label),
        ("motivo", "Motivo"),
        ("a_partir_de", "Data entrada/saída"),
        ("status_label", "Status"),
    ]
    dados = []
    for item in itens:
        row = dict(item)
        row["a_partir_de"] = formatar_data(row.get("a_partir_de")) or row.get("a_partir_de") or "—"
        dados.append(row)
    return RelatorioConfig(
        titulo=titulo,
        subtitulo=" | ".join(sub),
        orientacao="landscape",
        colunas=colunas if tipo == "historico" else [c for c in colunas if c[0] != "tipo_label"],
        dados=dados,
        larguras_peso=[1.2, 2.8, 1.4, 1.8, 2.2, 1.6, 1.2, 1.2] if tipo == "historico"
        else [2.8, 1.4, 1.8, 2.2, 1.6, 1.2, 1.2],
    )


@router.get("/", response_class=HTMLResponse)
async def prontuario_page(
    request: Request,
    aba: str = "recebidos",
    user=Depends(require_permission("consultar")),
):
    if aba not in ABAS:
        aba = "recebidos"
    filtros = _filtros_request(request)
    itens = pf.listar(aba, **filtros)
    pode_editar = has_permission(user, "alterar") or has_permission(user, "incluir")
    precisa_form = pode_editar and aba in ("recebidos", "enviados")
    return render(templates, request, "prontuario_funcional/index.html", _ctx(
        request, user,
        precisa_formulario=precisa_form,
        aba=aba,
        itens=itens,
        editando=None,
        tipo_edicao=None,
        msg=request.query_params.get("msg"),
        erro=request.query_params.get("erro"),
        **filtros,
    ))


@router.get("/alterar/{tipo}/{id_reg}", response_class=HTMLResponse)
async def alterar_form(
    request: Request,
    tipo: str,
    id_reg: str,
    user=Depends(require_permission("alterar")),
):
    if tipo not in ("recebidos", "enviados"):
        return _redir(erro="Tipo inválido")
    item = pf.get_by_id(tipo, id_reg)
    if not item:
        return _redir(tipo, erro="Registro não encontrado")
    filtros = _filtros_request(request)
    itens = pf.listar(tipo, **filtros)
    return render(templates, request, "prontuario_funcional/index.html", _ctx(
        request, user,
        precisa_formulario=True,
        aba=tipo,
        itens=itens,
        editando=item,
        tipo_edicao=tipo,
        msg=None,
        erro=None,
        **filtros,
    ))


@router.get("/historico/{cpf}", response_class=HTMLResponse)
async def historico_servidor(
    request: Request,
    cpf: str,
    user=Depends(require_permission("consultar")),
):
    itens = pf.historico_por_cpf(cpf)
    nome = itens[0]["nome"] if itens else ""
    return render(templates, request, "prontuario_funcional/index.html", _ctx(
        request, user,
        precisa_formulario=False,
        aba="historico",
        itens=itens,
        editando=None,
        tipo_edicao=None,
        q=cpf,
        motivo="",
        unidade="",
        data_ini="",
        data_fim="",
        status="",
        msg=None,
        erro=None,
        historico_titulo=f"Movimentações de {nome}" if nome else "Histórico do servidor",
    ))


@router.post("/incluir/{tipo}")
async def incluir(
    tipo: str,
    nome: str = Form(...),
    cpf: str = Form(""),
    cargo_funcao: str = Form(""),
    unidade_escolar: str = Form(""),
    motivo: str = Form(""),
    a_partir_de: str = Form(""),
    observacoes: str = Form(""),
    user=Depends(require_permission("incluir")),
):
    if tipo not in ("recebidos", "enviados"):
        return _redir(erro="Tipo inválido")
    try:
        form = _form_payload(
            nome, cpf, cargo_funcao, unidade_escolar, motivo, a_partir_de, observacoes,
        )
    except ValidationError as e:
        return _redir(tipo, erro=e.errors()[0].get("msg", "Dados inválidos"))
    try:
        reg = pf.create(tipo, form.model_dump(), usuario=user.username)
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.INCLUSAO,
            registro=reg["id"],
            detalhes=f"Prontuário {tipo}: {reg['nome']} — {reg.get('motivo') or 'sem motivo'}",
        )
        return _redir(tipo, msg=f"Registro {reg['id']} incluído")
    except ValueError as e:
        return _redir(tipo, erro=str(e))


@router.post("/alterar/{tipo}/{id_reg}")
async def alterar(
    tipo: str,
    id_reg: str,
    nome: str = Form(...),
    cpf: str = Form(""),
    cargo_funcao: str = Form(""),
    unidade_escolar: str = Form(""),
    motivo: str = Form(""),
    a_partir_de: str = Form(""),
    observacoes: str = Form(""),
    user=Depends(require_permission("alterar")),
):
    if tipo not in ("recebidos", "enviados"):
        return _redir(erro="Tipo inválido")
    try:
        form = _form_payload(
            nome, cpf, cargo_funcao, unidade_escolar, motivo, a_partir_de, observacoes,
        )
    except ValidationError as e:
        return _redir(tipo, erro=e.errors()[0].get("msg", "Dados inválidos"))
    try:
        reg = pf.update(tipo, id_reg, form.model_dump(), usuario=user.username)
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.ALTERACAO,
            registro=id_reg,
            detalhes=f"Prontuário {tipo}: {reg['nome']}",
        )
        return _redir(tipo, msg=f"Registro {reg['id']} alterado")
    except ValueError as e:
        return _redir(tipo, erro=str(e))


@router.post("/confirmar/{tipo}")
async def confirmar(
    tipo: str,
    id_reg: str = Form(...),
    user=Depends(require_permission("alterar")),
):
    if tipo not in ("recebidos", "enviados"):
        return _redir(erro="Tipo inválido")
    try:
        reg = pf.confirmar(tipo, id_reg, usuario=user.username)
        acao = "recebimento" if tipo == "recebidos" else "envio"
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.ALTERACAO,
            registro=id_reg,
            detalhes=f"Prontuário {tipo}: confirmou {acao} físico de {reg['nome']}",
        )
        return _redir(tipo, msg=f"Prontuário confirmado ({reg['id']})")
    except ValueError as e:
        return _redir(tipo, erro=str(e))


@router.post("/excluir/{tipo}")
async def excluir(
    tipo: str,
    id_reg: str = Form(...),
    user=Depends(require_permission("excluir")),
):
    if tipo not in ("recebidos", "enviados"):
        return _redir(erro="Tipo inválido")
    ok = pf.delete(tipo, id_reg)
    if ok:
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.EXCLUSAO,
            registro=id_reg,
            detalhes=f"Prontuário {tipo} excluído",
        )
        return _redir(tipo, msg="Registro excluído")
    return _redir(tipo, erro="Registro não encontrado")


@router.get("/pdf")
async def exportar_pdf(
    request: Request,
    aba: str = "recebidos",
    user=Depends(require_permission("consultar")),
):
    if aba not in ABAS:
        aba = "recebidos"
    filtros = _filtros_request(request)
    config = _montar_relatorio(aba, filtros)
    pdf = pdf_service.gerar_relatorio(config)
    auditoria.registrar(
        user.username, user.ip, OperacaoAuditoria.EXPORTACAO,
        detalhes=f"PDF Prontuário Funcional ({aba})",
    )
    return StreamingResponse(
        iter([pdf]),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="prontuario_funcional_{aba}.pdf"'},
    )


@router.get("/excel")
async def exportar_excel(
    request: Request,
    aba: str = "recebidos",
    user=Depends(require_permission("consultar")),
):
    if aba not in ABAS:
        aba = "recebidos"
    filtros = _filtros_request(request)
    from pathlib import Path
    from tempfile import NamedTemporaryFile

    with NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        pf.exportar_excel(tmp_path, aba, **filtros)
        data = tmp_path.read_bytes()
    finally:
        tmp_path.unlink(missing_ok=True)
    auditoria.registrar(
        user.username, user.ip, OperacaoAuditoria.EXPORTACAO,
        detalhes=f"Excel Prontuário Funcional ({aba})",
    )
    return StreamingResponse(
        BytesIO(data),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="prontuario_funcional_{aba}.xlsx"'},
    )
