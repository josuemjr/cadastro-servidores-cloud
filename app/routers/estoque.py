"""Router Controle de Estoque escolar."""

from __future__ import annotations

from datetime import datetime
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse
from pydantic import ValidationError

from app.core.config import get_settings
from app.core.constants import OperacaoAuditoria
from app.core.dependencies import require_permission
from app.core.formatters import formatar_data
from app.core.jinja_env import get_templates
from app.core.templates_helper import build_template_context, render
from app.models.relatorios import RelatorioConfig
from app.schemas.estoque import (
    ORIGENS_RECURSO,
    TIPOS_ITEM,
    UNIDADES_MEDIDA,
    FornecedorEstoqueForm,
    MovimentoEstoqueForm,
    ProdutoEstoqueForm,
)
from app.services.auditoria_service import AuditoriaService
from app.services.estoque_service import PAGE_SIZE_DEFAULT, TIPOS_LABEL, get_estoque_service
from app.services.pdf_service import PDFService

router = APIRouter(prefix="/estoque", tags=["estoque"])
settings = get_settings()
templates = get_templates()
estoque = get_estoque_service()
auditoria = AuditoriaService()
pdf_service = PDFService()


def _status_item(item: dict) -> str:
    if item.get("alerta_estoque"):
        return "Baixo"
    if item.get("alerta_maximo"):
        return "Acima máx."
    return "OK"


def _subtitulo_filtros(*, q: str, so_alerta: bool, tipo_item: str, categoria_id: str, total: int) -> str:
    partes = [f"Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')}", f"{total} item(ns)"]
    if q:
        partes.append(f"Busca: {q}")
    if tipo_item:
        partes.append(f"Tipo: {TIPOS_LABEL.get(tipo_item, tipo_item)}")
    if categoria_id:
        cat = next((c["nome"] for c in estoque.listar_categorias() if c["id"] == categoria_id), categoria_id)
        partes.append(f"Categoria: {cat}")
    if so_alerta:
        partes.append("Somente alertas")
    return " | ".join(partes)


def _ctx(request: Request, user, **kw):
    return build_template_context(
        request,
        user,
        categorias=estoque.listar_categorias(),
        fornecedores=estoque.listar_fornecedores(),
        tipos_item=TIPOS_ITEM,
        tipos_label=TIPOS_LABEL,
        unidades=UNIDADES_MEDIDA,
        origens=ORIGENS_RECURSO,
        **kw,
    )


def _redir(
    *,
    msg: str = "",
    erro: str = "",
    q: str = "",
    page: int | str = 1,
    so_alerta: str = "",
    tipo_item: str = "",
    categoria_id: str = "",
    aba: str = "",
) -> RedirectResponse:
    parts = [f"page={quote(str(page))}"]
    if aba:
        parts.append(f"aba={quote(aba)}")
    if q:
        parts.append(f"q={quote(q)}")
    if so_alerta:
        parts.append(f"so_alerta={quote(str(so_alerta))}")
    if tipo_item:
        parts.append(f"tipo_item={quote(tipo_item)}")
    if categoria_id:
        parts.append(f"categoria_id={quote(categoria_id)}")
    if msg:
        parts.append(f"msg={quote(msg)}")
    if erro:
        parts.append(f"erro={quote(erro)}")
    return RedirectResponse(f"/estoque/?{'&'.join(parts)}", status_code=303)


def _err(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return exc.errors()[0].get("msg", str(exc))
    return str(exc)


@router.get("/", response_class=HTMLResponse)
async def pagina(
    request: Request,
    q: str = "",
    page: int = Query(1, ge=1),
    so_alerta: int = Query(0, ge=0, le=1),
    tipo_item: str = "",
    categoria_id: str = "",
    aba: str = "itens",
    user=Depends(require_permission("consultar")),
):
    if aba not in ("itens", "movimentos", "fornecedores"):
        aba = "itens"
    resultado = estoque.listar(
        q=q,
        page=page,
        per_page=PAGE_SIZE_DEFAULT,
        so_alerta=bool(so_alerta),
        tipo_item=tipo_item,
        categoria_id=categoria_id,
    )
    contagens = estoque.contar(q=q, tipo_item=tipo_item, categoria_id=categoria_id)
    return render(
        templates,
        request,
        "estoque/index.html",
        _ctx(
            request,
            user,
            aba=aba,
            q=q,
            page=resultado["page"],
            pages=resultado["pages"],
            per_page=resultado["per_page"],
            total=resultado["total"],
            produtos=resultado["items"],
            alertas=resultado["alertas"],
            alertas_maximo=resultado.get("alertas_maximo", 0),
            so_alerta=bool(so_alerta),
            tipo_item=tipo_item,
            categoria_id=categoria_id,
            contagens=contagens,
            movimentos=estoque.listar_movimentos(limite=100) if aba == "movimentos" else [],
            msg=request.query_params.get("msg"),
            erro=request.query_params.get("erro"),
            editando=None,
        ),
    )


@router.get("/alterar/{produto_id}", response_class=HTMLResponse)
async def alterar_form(
    request: Request,
    produto_id: str,
    user=Depends(require_permission("alterar")),
):
    item = estoque.get(produto_id)
    if not item or not item.get("ativo"):
        return _redir(erro="Item não encontrado")
    resultado = estoque.listar(page=1, per_page=PAGE_SIZE_DEFAULT)
    return render(
        templates,
        request,
        "estoque/index.html",
        _ctx(
            request,
            user,
            aba="itens",
            q="",
            page=1,
            pages=resultado["pages"],
            per_page=resultado["per_page"],
            total=resultado["total"],
            produtos=resultado["items"],
            alertas=resultado["alertas"],
            alertas_maximo=resultado.get("alertas_maximo", 0),
            so_alerta=False,
            tipo_item="",
            categoria_id="",
            contagens=estoque.contar(),
            movimentos=[],
            msg=None,
            erro=None,
            editando=item,
        ),
    )


@router.get("/api/produtos")
async def api_listar(
    q: str = "",
    page: int = Query(1, ge=1),
    per_page: int = Query(PAGE_SIZE_DEFAULT, ge=1, le=100),
    so_alerta: int = Query(0, ge=0, le=1),
    tipo_item: str = "",
    categoria_id: str = "",
    user=Depends(require_permission("consultar")),
):
    resultado = estoque.listar(
        q=q,
        page=page,
        per_page=per_page,
        so_alerta=bool(so_alerta),
        tipo_item=tipo_item,
        categoria_id=categoria_id,
    )
    return JSONResponse(resultado)


@router.get("/pdf-itens")
async def pdf_itens(
    q: str = "",
    so_alerta: int = Query(0, ge=0, le=1),
    tipo_item: str = "",
    categoria_id: str = "",
    user=Depends(require_permission("consultar")),
):
    """Inventário do cadastro de estoque (paisagem) — respeita filtros da tela."""
    resultado = estoque.listar(
        q=q,
        page=1,
        per_page=10_000,
        so_alerta=bool(so_alerta),
        tipo_item=tipo_item,
        categoria_id=categoria_id,
    )
    dados = []
    for item in resultado["items"]:
        dados.append(
            {
                "sku": item.get("sku") or "",
                "nome": item.get("nome") or "",
                "tipo": item.get("tipo_item_label") or item.get("tipo_item") or "",
                "categoria": item.get("categoria_nome") or "—",
                "unidade": item.get("unidade_medida") or "—",
                "atual": item.get("quantidade_atual", 0),
                "minimo": item.get("quantidade_minima", 0),
                "maximo": item.get("estoque_maximo") or "—",
                "local": item.get("localizacao_fisica") or "—",
                "validade": formatar_data(item.get("data_validade")) or item.get("data_validade") or "—",
                "origem": item.get("origem_recurso") or "—",
                "status": _status_item(item),
            }
        )
    config = RelatorioConfig(
        titulo="Inventário de Estoque Escolar",
        subtitulo=_subtitulo_filtros(
            q=q,
            so_alerta=bool(so_alerta),
            tipo_item=tipo_item,
            categoria_id=categoria_id,
            total=resultado["total"],
        ),
        orientacao="landscape",
        colunas=[
            ("sku", "Código"),
            ("nome", "Nome"),
            ("tipo", "Tipo"),
            ("categoria", "Categoria"),
            ("unidade", "Unid."),
            ("atual", "Atual"),
            ("minimo", "Mín"),
            ("maximo", "Máx"),
            ("local", "Localização"),
            ("validade", "Validade"),
            ("origem", "Origem"),
            ("status", "Status"),
        ],
        larguras_peso=[1.1, 2.2, 1.0, 1.2, 0.8, 0.7, 0.6, 0.6, 1.4, 0.9, 1.0, 0.8],
        dados=dados,
    )
    pdf = pdf_service.gerar_relatorio(config)
    auditoria.registrar(
        user.username,
        user.ip,
        OperacaoAuditoria.EXPORTACAO,
        detalhes=f"PDF inventário estoque ({resultado['total']} itens)",
    )
    return StreamingResponse(
        iter([pdf]),
        media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="estoque_inventario.pdf"'},
    )


@router.post("/incluir")
async def incluir(
    nome: str = Form(...),
    sku: str = Form(...),
    codigo_barras: str = Form(""),
    descricao: str = Form(""),
    categoria_id: str = Form(""),
    tipo_item: str = Form("consumo"),
    unidade_medida: str = Form("Unidade"),
    quantidade_atual: str = Form("0"),
    quantidade_minima: str = Form("0"),
    estoque_maximo: str = Form("0"),
    localizacao_fisica: str = Form(""),
    lote: str = Form(""),
    data_validade: str = Form(""),
    data_fabricacao: str = Form(""),
    fornecedor_id: str = Form(""),
    preco_custo: str = Form("0"),
    preco_venda: str = Form("0"),
    origem_recurso: str = Form(""),
    user=Depends(require_permission("incluir")),
):
    try:
        form = ProdutoEstoqueForm(
            nome=nome,
            sku=sku,
            codigo_barras=codigo_barras,
            descricao=descricao,
            categoria_id=categoria_id,
            tipo_item=tipo_item,
            unidade_medida=unidade_medida,
            quantidade_atual=quantidade_atual,
            quantidade_minima=quantidade_minima,
            estoque_maximo=estoque_maximo,
            localizacao_fisica=localizacao_fisica,
            lote=lote,
            data_validade=data_validade or None,
            data_fabricacao=data_fabricacao or None,
            fornecedor_id=fornecedor_id,
            preco_custo=preco_custo,
            preco_venda=preco_venda,
            origem_recurso=origem_recurso,
        )
        reg = estoque.create(form.model_dump(), usuario=user.username)
        auditoria.registrar(
            user.username,
            user.ip,
            OperacaoAuditoria.INCLUSAO,
            registro=reg["id"],
            detalhes=f"Estoque: {reg['nome']} ({reg['sku']})",
        )
        msg = f"Item cadastrado: {reg['nome']}"
        if reg.get("alerta_estoque"):
            msg += " — atenção: estoque no limite mínimo"
        return _redir(msg=msg)
    except (ValidationError, ValueError) as exc:
        return _redir(erro=_err(exc))


@router.post("/alterar/{produto_id}")
async def alterar(
    produto_id: str,
    nome: str = Form(...),
    sku: str = Form(...),
    codigo_barras: str = Form(""),
    descricao: str = Form(""),
    categoria_id: str = Form(""),
    tipo_item: str = Form("consumo"),
    unidade_medida: str = Form("Unidade"),
    quantidade_minima: str = Form("0"),
    estoque_maximo: str = Form("0"),
    localizacao_fisica: str = Form(""),
    lote: str = Form(""),
    data_validade: str = Form(""),
    data_fabricacao: str = Form(""),
    fornecedor_id: str = Form(""),
    preco_custo: str = Form("0"),
    preco_venda: str = Form("0"),
    origem_recurso: str = Form(""),
    user=Depends(require_permission("alterar")),
):
    try:
        form = ProdutoEstoqueForm(
            nome=nome,
            sku=sku,
            codigo_barras=codigo_barras,
            descricao=descricao,
            categoria_id=categoria_id,
            tipo_item=tipo_item,
            unidade_medida=unidade_medida,
            quantidade_atual=0,
            quantidade_minima=quantidade_minima,
            estoque_maximo=estoque_maximo,
            localizacao_fisica=localizacao_fisica,
            lote=lote,
            data_validade=data_validade or None,
            data_fabricacao=data_fabricacao or None,
            fornecedor_id=fornecedor_id,
            preco_custo=preco_custo,
            preco_venda=preco_venda,
            origem_recurso=origem_recurso,
        )
        data = form.model_dump()
        data.pop("quantidade_atual", None)
        reg = estoque.update(produto_id, data, usuario=user.username)
        auditoria.registrar(
            user.username,
            user.ip,
            OperacaoAuditoria.ALTERACAO,
            registro=produto_id,
            detalhes=f"Estoque: {reg['nome']}",
        )
        return _redir(msg="Item atualizado")
    except (ValidationError, ValueError) as exc:
        return _redir(erro=_err(exc))


@router.post("/movimentar/{produto_id}")
async def movimentar(
    produto_id: str,
    tipo: str = Form(...),
    quantidade: str = Form(...),
    numero_nota_fiscal: str = Form(""),
    motivo: str = Form(""),
    observacao: str = Form(""),
    q: str = Form(""),
    page: str = Form("1"),
    so_alerta: str = Form(""),
    tipo_item: str = Form(""),
    categoria_id: str = Form(""),
    user=Depends(require_permission("incluir")),
):
    try:
        form = MovimentoEstoqueForm(
            tipo=tipo,
            quantidade=quantidade,
            numero_nota_fiscal=numero_nota_fiscal,
            motivo=motivo,
            observacao=observacao,
        )
        resultado = estoque.movimentar(
            produto_id,
            tipo=form.tipo,
            quantidade=form.quantidade,
            usuario=user.username,
            observacao=form.observacao,
            numero_nota_fiscal=form.numero_nota_fiscal,
            motivo=form.motivo,
        )
        produto = resultado["produto"]
        rotulo = "Entrada" if form.tipo == "entrada" else "Saída"
        auditoria.registrar(
            user.username,
            user.ip,
            OperacaoAuditoria.ALTERACAO,
            registro=produto_id,
            campo="quantidade_atual",
            valor_anterior=str(resultado["movimento"]["quantidade_anterior"]),
            valor_novo=str(resultado["movimento"]["quantidade_nova"]),
            detalhes=f"Estoque {rotulo}: {produto['nome']} ({form.quantidade})",
        )
        msg = f"{rotulo} registrada — saldo: {produto['quantidade_atual']}"
        if produto.get("alerta_estoque"):
            msg += " — alerta: estoque baixo"
        return _redir(
            msg=msg,
            q=q,
            page=page,
            so_alerta=so_alerta,
            tipo_item=tipo_item,
            categoria_id=categoria_id,
        )
    except (ValidationError, ValueError) as exc:
        return _redir(
            erro=_err(exc),
            q=q,
            page=page,
            so_alerta=so_alerta,
            tipo_item=tipo_item,
            categoria_id=categoria_id,
        )


@router.post("/fornecedor")
async def incluir_fornecedor(
    nome: str = Form(...),
    user=Depends(require_permission("incluir")),
):
    try:
        form = FornecedorEstoqueForm(nome=nome)
        reg = estoque.criar_fornecedor(form.nome)
        auditoria.registrar(
            user.username,
            user.ip,
            OperacaoAuditoria.INCLUSAO,
            registro=reg["id"],
            detalhes=f"Fornecedor estoque: {reg['nome']}",
        )
        return _redir(aba="fornecedores", msg=f"Fornecedor cadastrado: {reg['nome']}")
    except (ValidationError, ValueError) as exc:
        return _redir(aba="fornecedores", erro=_err(exc))


@router.post("/desativar")
async def desativar(
    produto_id: str = Form(...),
    q: str = Form(""),
    page: str = Form("1"),
    user=Depends(require_permission("excluir")),
):
    if estoque.desativar(produto_id, usuario=user.username):
        auditoria.registrar(
            user.username,
            user.ip,
            OperacaoAuditoria.EXCLUSAO,
            registro=produto_id,
            detalhes="Item de estoque desativado",
        )
        return _redir(msg="Item desativado", q=q, page=page)
    return _redir(erro="Item não encontrado", q=q, page=page)
