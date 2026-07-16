"""Router Banco de Horas — módulo isolado."""

from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from pydantic import ValidationError

from app.core.config import get_settings
from app.core.constants import OperacaoAuditoria
from app.core.dependencies import require_permission
from app.core.formatters import formatar_data
from app.core.jinja_env import get_templates
from app.core.templates_helper import build_template_context, render
from app.models.relatorios import RelatorioConfig
from app.schemas.banco_horas import ContaBancoHorasForm, MovimentoBancoHorasForm
from app.services.auditoria_service import AuditoriaService
from app.services.banco_horas_service import ABAS, get_banco_horas_service
from app.services.pdf_service import PDFService
from app.services.servidor_service import get_servidor_service

router = APIRouter(prefix="/banco-de-horas", tags=["banco-de-horas"])
settings = get_settings()
templates = get_templates()
bh = get_banco_horas_service()
servidores = get_servidor_service()
auditoria = AuditoriaService()
pdf_service = PDFService()


def _listas() -> dict:
    try:
        return servidores.get_listas()
    except Exception:
        return {"cargo": []}


def _ctx(request, user, **kw):
    return build_template_context(
        request, user,
        contagens=bh.contar(),
        listas=_listas(),
        **kw,
    )


def _redir(aba: str = "saldos", msg: str = "", erro: str = "", **extra) -> RedirectResponse:
    parts = [f"aba={quote(aba)}"]
    if msg:
        parts.append(f"msg={quote(msg)}")
    if erro:
        parts.append(f"erro={quote(erro)}")
    for k, v in extra.items():
        if v is not None and str(v) != "":
            parts.append(f"{k}={quote(str(v))}")
    return RedirectResponse(f"/banco-de-horas/?{'&'.join(parts)}", status_code=303)


def _err(e: Exception) -> str:
    if isinstance(e, ValidationError):
        return e.errors()[0].get("msg", str(e))
    return str(e)


@router.get("/", response_class=HTMLResponse)
async def pagina(
    request: Request,
    aba: str = "saldos",
    q: str = "",
    cpf: str = "",
    data_ini: str = "",
    data_fim: str = "",
    user=Depends(require_permission("consultar")),
):
    if aba not in ABAS:
        aba = "saldos"
    consulta = bh.get_conta_por_cpf(cpf) if cpf and aba == "consulta" else None
    return render(templates, request, "banco_horas/index.html", _ctx(
        request, user,
        aba=aba,
        q=q,
        cpf=cpf,
        data_ini=data_ini,
        data_fim=data_fim,
        msg=request.query_params.get("msg"),
        erro=request.query_params.get("erro"),
        editando=None,
        contas=bh.listar_contas(q=q) if aba in ("saldos", "movimentar") else [],
        movimentos=bh.listar_movimentos(q=q, cpf=cpf, data_ini=data_ini, data_fim=data_fim)
        if aba == "historico" else [],
        consulta=consulta,
        extrato=None,
    ))


@router.get("/alterar/{id_reg}", response_class=HTMLResponse)
async def alterar_form(request: Request, id_reg: str, user=Depends(require_permission("alterar"))):
    item = bh.get_conta(id_reg)
    if not item:
        return _redir("saldos", erro="Conta não encontrada")
    return render(templates, request, "banco_horas/index.html", _ctx(
        request, user,
        aba="saldos", q="", cpf="", data_ini="", data_fim="",
        msg=None, erro=None, editando=item,
        contas=bh.listar_contas(), movimentos=[], consulta=None, extrato=None,
    ))


@router.post("/incluir-conta")
async def incluir_conta(
    nome: str = Form(...),
    cpf: str = Form(...),
    cargo_funcao: str = Form(""),
    saldo_inicial: str = Form(...),
    data_referencia: str = Form(...),
    observacoes: str = Form(""),
    user=Depends(require_permission("incluir")),
):
    try:
        form = ContaBancoHorasForm(
            nome=nome, cpf=cpf, cargo_funcao=cargo_funcao,
            saldo_inicial=saldo_inicial, data_referencia=data_referencia,
            observacoes=observacoes,
        )
        reg = bh.create_conta(form.model_dump(), usuario=user.username)
        auditoria.registrar(user.username, user.ip, OperacaoAuditoria.INCLUSAO,
                            registro=reg["id"], detalhes=f"Banco horas: {reg['nome']}")
        return _redir("saldos", msg=f"Conta criada — saldo {reg['saldo_atual']}")
    except (ValidationError, ValueError) as e:
        return _redir("saldos", erro=_err(e))


@router.post("/alterar-conta/{id_reg}")
async def alterar_conta(
    id_reg: str,
    nome: str = Form(...),
    cpf: str = Form(...),
    cargo_funcao: str = Form(""),
    saldo_inicial: str = Form(...),
    data_referencia: str = Form(...),
    observacoes: str = Form(""),
    user=Depends(require_permission("alterar")),
):
    try:
        form = ContaBancoHorasForm(
            nome=nome, cpf=cpf, cargo_funcao=cargo_funcao,
            saldo_inicial=saldo_inicial, data_referencia=data_referencia,
            observacoes=observacoes,
        )
        reg = bh.update_conta(id_reg, form.model_dump(), usuario=user.username)
        auditoria.registrar(user.username, user.ip, OperacaoAuditoria.ALTERACAO,
                            registro=id_reg, detalhes=f"Banco horas: {reg['nome']}")
        return _redir("saldos", msg="Conta atualizada")
    except (ValidationError, ValueError) as e:
        return _redir("saldos", erro=_err(e))


@router.post("/excluir-conta")
async def excluir_conta(id_reg: str = Form(...), user=Depends(require_permission("excluir"))):
    if bh.delete_conta(id_reg):
        auditoria.registrar(user.username, user.ip, OperacaoAuditoria.EXCLUSAO,
                            registro=id_reg, detalhes="Conta banco de horas excluída (lógico)")
        return _redir("saldos", msg="Conta e movimentos excluídos")
    return _redir("saldos", erro="Conta não encontrada")


@router.post("/restaurar-conta")
async def restaurar_conta(id_reg: str = Form(...), user=Depends(require_permission("alterar"))):
    if bh.restaurar_conta(id_reg):
        auditoria.registrar(user.username, user.ip, OperacaoAuditoria.ALTERACAO,
                            registro=id_reg, detalhes="Conta banco de horas restaurada")
        return _redir("saldos", msg="Conta restaurada")
    return _redir("saldos", erro="Conta não encontrada ou já ativa")


@router.post("/movimentar")
async def movimentar(
    cpf: str = Form(...),
    tipo: str = Form(...),
    data: str = Form(...),
    quantidade: str = Form(...),
    motivo: str = Form(...),
    observacao: str = Form(""),
    user=Depends(require_permission("incluir")),
):
    try:
        form = MovimentoBancoHorasForm(
            cpf=cpf, tipo=tipo, data=data,
            quantidade=quantidade, motivo=motivo, observacao=observacao,
        )
        reg = bh.criar_movimento(form.model_dump(), usuario=user.username)
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.INCLUSAO,
            registro=reg["id"],
            detalhes=f"Banco horas {reg['tipo']} {reg['horas']} — {reg['nome']}",
        )
        return _redir("movimentar", msg=f"{reg['tipo']} de {reg['horas']} registrado")
    except (ValidationError, ValueError) as e:
        return _redir("movimentar", erro=_err(e))


@router.post("/excluir-movimento")
async def excluir_movimento(id_reg: str = Form(...), user=Depends(require_permission("excluir"))):
    if bh.delete_movimento(id_reg):
        auditoria.registrar(user.username, user.ip, OperacaoAuditoria.EXCLUSAO,
                            registro=id_reg, detalhes="Movimento banco de horas excluído")
        return _redir("historico", msg="Movimento excluído")
    return _redir("historico", erro="Movimento não encontrado")


@router.get("/pdf-saldos")
async def pdf_saldos(q: str = "", user=Depends(require_permission("consultar"))):
    itens = bh.listar_contas(q=q)
    dados = []
    for x in itens:
        dados.append({
            "nome": x.get("nome"),
            "cpf": x.get("cpf"),
            "saldo_atual": x.get("saldo_atual"),
            "data_referencia": formatar_data(x.get("data_referencia")) or x.get("data_referencia"),
        })
    config = RelatorioConfig(
        titulo="Saldo de Banco de Horas",
        orientacao="portrait",
        colunas=[
            ("nome", "Nome"), ("cpf", "CPF"),
            ("saldo_atual", "Saldo atual"), ("data_referencia", "Data ref."),
        ],
        dados=dados,
    )
    pdf = pdf_service.gerar_relatorio(config)
    auditoria.registrar(user.username, user.ip, OperacaoAuditoria.EXPORTACAO, detalhes="PDF saldos BH")
    return StreamingResponse(
        iter([pdf]), media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="banco_horas_saldos.pdf"'},
    )


@router.get("/excel-saldos")
async def excel_saldos(q: str = "", user=Depends(require_permission("consultar"))):
    with NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
        path = Path(tmp.name)
    try:
        bh.exportar_excel_saldos(path, q=q)
        data = path.read_bytes()
    finally:
        path.unlink(missing_ok=True)
    auditoria.registrar(user.username, user.ip, OperacaoAuditoria.EXPORTACAO, detalhes="Excel saldos BH")
    return StreamingResponse(
        BytesIO(data),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="banco_horas_saldos.xlsx"'},
    )


@router.get("/pdf-extrato")
async def pdf_extrato(
    cpf: str,
    data_ini: str = "",
    data_fim: str = "",
    user=Depends(require_permission("consultar")),
):
    try:
        ext = bh.extrato(cpf, data_ini=data_ini, data_fim=data_fim)
    except ValueError as e:
        return _redir("consulta", erro=str(e), cpf=cpf)
    conta = ext["conta"]
    dados = []
    for m in ext["movimentos"]:
        dados.append({
            "data": formatar_data(m.get("data")) or m.get("data"),
            "tipo": m.get("tipo"),
            "horas": m.get("horas"),
            "motivo": m.get("motivo"),
            "observacao": m.get("observacao") or "—",
        })
    sub = (
        f"{conta.get('nome')} — CPF {conta.get('cpf')} | "
        f"Créditos: {ext['creditos_periodo']} | Débitos: {ext['debitos_periodo']} | "
        f"Saldo: {ext['saldo_atual']}"
    )
    config = RelatorioConfig(
        titulo="Extrato de Movimentações — Banco de Horas",
        subtitulo=sub,
        orientacao="landscape",
        colunas=[
            ("data", "Data"), ("tipo", "Tipo"), ("horas", "Horas"),
            ("motivo", "Motivo"), ("observacao", "Observação"),
        ],
        dados=dados,
    )
    pdf = pdf_service.gerar_relatorio(config)
    auditoria.registrar(user.username, user.ip, OperacaoAuditoria.EXPORTACAO, detalhes="PDF extrato BH")
    return StreamingResponse(
        iter([pdf]), media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="banco_horas_extrato.pdf"'},
    )


@router.get("/excel-extrato")
async def excel_extrato(
    cpf: str,
    data_ini: str = "",
    data_fim: str = "",
    user=Depends(require_permission("consultar")),
):
    with NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
        path = Path(tmp.name)
    try:
        bh.exportar_excel_extrato(path, cpf, data_ini=data_ini, data_fim=data_fim)
        data = path.read_bytes()
    except ValueError as e:
        path.unlink(missing_ok=True)
        return _redir("consulta", erro=str(e), cpf=cpf)
    path.unlink(missing_ok=True)
    auditoria.registrar(user.username, user.ip, OperacaoAuditoria.EXPORTACAO, detalhes="Excel extrato BH")
    return StreamingResponse(
        BytesIO(data),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="banco_horas_extrato.xlsx"'},
    )
