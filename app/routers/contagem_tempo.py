"""Router Contagem de Tempo (módulo isolado) — fichas + regras v2."""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from pydantic import ValidationError

from app.core.constants import OperacaoAuditoria
from app.core.dependencies import require_permission
from app.core.formatters import formatar_cpf
from app.core.jinja_env import get_templates
from app.core.permissions import has_permission
from app.core.templates_helper import build_template_context, render
from app.schemas.contagem_regras import ConfiguracaoRegra, RegraForm
from app.services.auditoria_service import AuditoriaService
from app.services.contagem_regras_service import get_contagem_regras_service
from app.services.contagem_tempo_calculo import (
    CODIGOS_DEDUCAO,
    CODIGOS_DEDUCAO_FIXOS,
    LABELS_DEDUCAO,
)
from app.services.contagem_tempo_service import get_contagem_tempo_service
from app.services.servidor_service import get_servidor_service

router = APIRouter(prefix="/contagem-tempo", tags=["contagem-tempo"])
templates = get_templates()
ct = get_contagem_tempo_service()
regras = get_contagem_regras_service()
servidores = get_servidor_service()
auditoria = AuditoriaService()


def _ctx(request, user, **kw):
    snap = regras.snapshot_ativa_ou_v1()
    return build_template_context(
        request,
        user,
        contagens=ct.contar(),
        catalogos=ct.catalogos(),
        labels_deducao=LABELS_DEDUCAO,
        codigos_deducao=CODIGOS_DEDUCAO,
        codigos_deducao_fixos=CODIGOS_DEDUCAO_FIXOS,
        regra_vigente=snap,
        pode_configurar=has_permission(user, "configuracoes"),
        **kw,
    )


def _redir(
    msg: str = "",
    erro: str = "",
    q: str = "",
    ficha_id: str = "",
    destino: str = "",
) -> RedirectResponse:
    if destino:
        parts = []
        if msg:
            parts.append(f"msg={quote(msg)}")
        if erro:
            parts.append(f"erro={quote(erro)}")
        qs = ("?" + "&".join(parts)) if parts else ""
        return RedirectResponse(f"{destino}{qs}", status_code=303)
    if ficha_id:
        parts = []
        if msg:
            parts.append(f"msg={quote(msg)}")
        if erro:
            parts.append(f"erro={quote(erro)}")
        qs = ("?" + "&".join(parts)) if parts else ""
        return RedirectResponse(f"/contagem-tempo/ficha/{ficha_id}{qs}", status_code=303)
    parts = []
    if q:
        parts.append(f"q={quote(q)}")
    if msg:
        parts.append(f"msg={quote(msg)}")
    if erro:
        parts.append(f"erro={quote(erro)}")
    qs = ("?" + "&".join(parts)) if parts else ""
    return RedirectResponse(f"/contagem-tempo/{qs}", status_code=303)


def _parse_periodos_json(raw: str) -> list[dict]:
    if not (raw or "").strip():
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON de períodos inválido: {exc}") from exc
    if not isinstance(data, list):
        raise ValueError("Períodos devem ser uma lista JSON")
    return data


@router.get("/", response_class=HTMLResponse)
async def pagina(
    request: Request,
    q: str = "",
    user=Depends(require_permission("consultar")),
):
    return render(
        templates,
        request,
        "contagem_tempo/lista.html",
        _ctx(
            request,
            user,
            q=q,
            msg=request.query_params.get("msg"),
            erro=request.query_params.get("erro"),
            fichas=ct.listar(q=q),
            pode_editar=has_permission(user, "alterar") or has_permission(user, "incluir"),
            pode_excluir=has_permission(user, "excluir"),
        ),
    )


@router.get("/nova", response_class=HTMLResponse)
async def nova_ficha(
    request: Request,
    id_servidor: str = "",
    user=Depends(require_permission("incluir")),
):
    ficha = {
        "id_servidor": "",
        "nome": "",
        "cpf": "",
        "cargo_funcao": "",
        "cat": "",
        "quadro": "",
        "nascimento": "",
        "unidade_atual": "",
        "periodos": [],
        "observacoes": "",
        "resultado": None,
    }
    if id_servidor:
        snap = ct.snapshot_servidor(id_servidor)
        if snap:
            ficha.update(snap)
            existente = ct.get_por_servidor(id_servidor)
            if existente:
                return _redir(ficha_id=existente["id"], msg="Ficha já existente para este servidor")
    return render(
        templates,
        request,
        "contagem_tempo/ficha.html",
        _ctx(
            request,
            user,
            q="",
            msg=request.query_params.get("msg"),
            erro=request.query_params.get("erro"),
            ficha=ficha,
            historicos=[],
            modo="nova",
            pode_editar=True,
            pode_excluir=False,
        ),
    )


@router.get("/ficha/{ficha_id}", response_class=HTMLResponse)
async def ver_ficha(
    request: Request,
    ficha_id: str,
    user=Depends(require_permission("consultar")),
):
    ficha = ct.get(ficha_id)
    if not ficha:
        return _redir(erro="Ficha não encontrada")
    return render(
        templates,
        request,
        "contagem_tempo/ficha.html",
        _ctx(
            request,
            user,
            q="",
            msg=request.query_params.get("msg"),
            erro=request.query_params.get("erro"),
            ficha=ficha,
            historicos=ct.listar_historico(ficha_id),
            modo="editar",
            pode_editar=has_permission(user, "alterar"),
            pode_excluir=has_permission(user, "excluir"),
        ),
    )


@router.post("/incluir")
async def incluir(
    nome: str = Form(...),
    cpf: str = Form(...),
    cargo_funcao: str = Form(""),
    cat: str = Form(""),
    quadro: str = Form(""),
    nascimento: str = Form(""),
    unidade_atual: str = Form(""),
    id_servidor: str = Form(""),
    observacoes: str = Form(""),
    periodos_json: str = Form("[]"),
    user=Depends(require_permission("incluir")),
):
    try:
        dados = {
            "nome": nome,
            "cpf": cpf,
            "cargo_funcao": cargo_funcao,
            "cat": cat,
            "quadro": quadro,
            "nascimento": nascimento,
            "unidade_atual": unidade_atual,
            "id_servidor": id_servidor,
            "observacoes": observacoes,
            "periodos": _parse_periodos_json(periodos_json),
        }
        reg = ct.create(dados, usuario=user.username)
        auditoria.registrar(
            user.username,
            user.ip,
            OperacaoAuditoria.INCLUSAO,
            registro=reg["id"],
            detalhes=f"Contagem de Tempo: {reg.get('nome')}",
        )
        return _redir(ficha_id=reg["id"], msg="Ficha de contagem salva")
    except (ValidationError, ValueError) as e:
        msg = e.errors()[0].get("msg", str(e)) if isinstance(e, ValidationError) else str(e)
        return _redir(erro=msg)


@router.post("/alterar/{ficha_id}")
async def alterar(
    ficha_id: str,
    nome: str = Form(...),
    cpf: str = Form(...),
    cargo_funcao: str = Form(""),
    cat: str = Form(""),
    quadro: str = Form(""),
    nascimento: str = Form(""),
    unidade_atual: str = Form(""),
    id_servidor: str = Form(""),
    observacoes: str = Form(""),
    periodos_json: str = Form("[]"),
    user=Depends(require_permission("alterar")),
):
    try:
        dados = {
            "nome": nome,
            "cpf": cpf,
            "cargo_funcao": cargo_funcao,
            "cat": cat,
            "quadro": quadro,
            "nascimento": nascimento,
            "unidade_atual": unidade_atual,
            "id_servidor": id_servidor,
            "observacoes": observacoes,
            "periodos": _parse_periodos_json(periodos_json),
        }
        reg = ct.update(ficha_id, dados, usuario=user.username)
        auditoria.registrar(
            user.username,
            user.ip,
            OperacaoAuditoria.ALTERACAO,
            registro=ficha_id,
            detalhes=f"Contagem de Tempo: {reg.get('nome')}",
        )
        return _redir(ficha_id=ficha_id, msg="Ficha atualizada e recalculada")
    except (ValidationError, ValueError) as e:
        msg = e.errors()[0].get("msg", str(e)) if isinstance(e, ValidationError) else str(e)
        return _redir(ficha_id=ficha_id, erro=msg)


@router.post("/excluir")
async def excluir(id_reg: str = Form(...), user=Depends(require_permission("excluir"))):
    if ct.delete(id_reg):
        auditoria.registrar(
            user.username,
            user.ip,
            OperacaoAuditoria.EXCLUSAO,
            registro=id_reg,
            detalhes="Contagem de Tempo excluída",
        )
        return _redir(msg="Ficha excluída")
    return _redir(erro="Ficha não encontrada")


@router.post("/recalcular/{ficha_id}")
async def recalcular(ficha_id: str, user=Depends(require_permission("alterar"))):
    try:
        ct.recalcular(ficha_id, usuario=user.username)
        auditoria.registrar(
            user.username,
            user.ip,
            OperacaoAuditoria.ALTERACAO,
            registro=ficha_id,
            detalhes="Recálculo Contagem de Tempo",
        )
        return _redir(ficha_id=ficha_id, msg="Cálculo atualizado")
    except ValueError as e:
        return _redir(ficha_id=ficha_id, erro=str(e))


@router.post("/importar")
async def importar(
    arquivo: UploadFile = File(...),
    id_servidor: str = Form(""),
    user=Depends(require_permission("incluir")),
):
    try:
        nome = (arquivo.filename or "").lower()
        if not nome.endswith((".xlsx", ".xlsm")):
            return _redir(erro="Envie um arquivo .xlsx da Contagem de Tempo")
        content = await arquivo.read()
        if len(content) > 8 * 1024 * 1024:
            return _redir(erro="Arquivo maior que 8 MB")
        reg = ct.importar_excel(content, usuario=user.username, id_servidor=id_servidor)
        auditoria.registrar(
            user.username,
            user.ip,
            OperacaoAuditoria.INCLUSAO,
            registro=reg["id"],
            detalhes=f"Importação Contagem de Tempo: {reg.get('nome')}",
        )
        return _redir(ficha_id=reg["id"], msg="Planilha importada com sucesso")
    except Exception as e:
        return _redir(erro=str(e))


@router.get("/pdf/{ficha_id}")
async def export_pdf(ficha_id: str, user=Depends(require_permission("consultar"))):
    try:
        pdf = ct.exportar_pdf_bytes(ficha_id)
    except ValueError as e:
        return _redir(erro=str(e))
    auditoria.registrar(
        user.username, user.ip, OperacaoAuditoria.EXPORTACAO, detalhes=f"PDF Contagem {ficha_id}"
    )
    return StreamingResponse(
        iter([pdf]),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="contagem_tempo_{ficha_id}.pdf"'},
    )


@router.get("/excel/{ficha_id}")
async def export_excel(ficha_id: str, user=Depends(require_permission("consultar"))):
    with NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
        path = Path(tmp.name)
    try:
        ct.exportar_excel(path, ficha_id)
        data = path.read_bytes()
    except ValueError as e:
        path.unlink(missing_ok=True)
        return _redir(erro=str(e))
    finally:
        path.unlink(missing_ok=True)
    auditoria.registrar(
        user.username, user.ip, OperacaoAuditoria.EXPORTACAO, detalhes=f"Excel Contagem {ficha_id}"
    )
    return StreamingResponse(
        BytesIO(data),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="contagem_tempo_{ficha_id}.xlsx"'},
    )


@router.get("/api/busca-servidor")
async def busca_servidor(q: str = "", user=Depends(require_permission("consultar"))):
    return [
        {
            "id_servidor": s.id_servidor,
            "nome": s.nome,
            "cpf": formatar_cpf(s.cpf or "") or (s.cpf or ""),
            "cargo_funcao": s.cargo_funcao,
            "cat": s.cat,
            "quadro": s.quadro,
            "nascimento": s.nascimento.isoformat() if getattr(s, "nascimento", None) else "",
            "unidade_atual": getattr(s, "escola_sede", None) or "",
        }
        for s in servidores.busca_rapida(q)
    ]


# ── Regras administrativas ──────────────────────────────────────────


@router.get("/regras", response_class=HTMLResponse)
async def pagina_regras(
    request: Request,
    regra_id: str = "",
    user=Depends(require_permission("configuracoes")),
):
    lista = regras.listar()
    ativa = regras.get_ativa()
    editando = regras.get(regra_id) if regra_id else None
    if editando is None:
        editando = next((r for r in lista if r["status"] == "rascunho"), None)
    if editando is None and lista:
        editando = lista[0]
    return render(
        templates,
        request,
        "contagem_tempo/regras.html",
        _ctx(
            request,
            user,
            msg=request.query_params.get("msg"),
            erro=request.query_params.get("erro"),
            regras_lista=lista,
            regra_ativa=ativa,
            regra=editando,
        ),
    )


@router.post("/regras/criar")
async def criar_regra(
    versao: str = Form(...),
    base_id: str = Form(""),
    observacoes: str = Form(""),
    user=Depends(require_permission("configuracoes")),
):
    try:
        reg = regras.criar_rascunho(
            versao=versao,
            base_id=base_id or None,
            usuario=user.username,
            observacoes=observacoes,
        )
        auditoria.registrar(
            user.username,
            user.ip,
            OperacaoAuditoria.INCLUSAO,
            registro=reg["id"],
            detalhes=f"Regra Contagem criada: {reg['versao']}",
        )
        return _redir(
            msg=f"Rascunho {reg['versao']} criado",
            destino=f"/contagem-tempo/regras?regra_id={reg['id']}",
        )
    except (ValidationError, ValueError) as e:
        msg = e.errors()[0].get("msg", str(e)) if isinstance(e, ValidationError) else str(e)
        return _redir(erro=msg, destino="/contagem-tempo/regras")


@router.post("/regras/salvar/{regra_id}")
async def salvar_regra(
    request: Request,
    regra_id: str,
    user=Depends(require_permission("configuracoes")),
):
    try:
        form = await request.form()
        versao = str(form.get("versao") or "")
        observacoes = str(form.get("observacoes") or "")
        fundamentacao = str(form.get("fundamentacao") or "")
        vigencia_inicio = str(form.get("vigencia_inicio") or "")
        vigencia_fim = str(form.get("vigencia_fim") or "")
        cats = [c.strip().upper() for c in str(form.get("cats_elegiveis") or "A,F,P").split(",") if c.strip()]
        atual = regras.get(regra_id)
        if not atual:
            raise ValueError("Regra não encontrada")
        cfg = dict(atual.get("configuracao") or {})
        situacoes = []
        for s in cfg.get("situacoes") or []:
            cod = s.get("codigo")
            if not cod:
                continue
            situacoes.append({
                "codigo": cod,
                "nome": str(form.get(f"nome_{cod}") or s.get("nome") or cod),
                "ativo": True,
                "permite_descricao": bool(s.get("permite_descricao")),
                "efeitos": {
                    "desconta_liquido": form.get(f"liq_{cod}") == "on",
                    "conta_ats": form.get(f"ats_{cod}") == "on",
                    "conta_aposentadoria": form.get(f"apos_{cod}") == "on",
                    "conta_aposentadoria_especial": form.get(f"esp_{cod}") == "on",
                    "fundamento": str(form.get(f"fund_{cod}") or ""),
                },
            })
        cfg.update({
            "fundamentacao": fundamentacao,
            "vigencia_inicio": vigencia_inicio,
            "vigencia_fim": vigencia_fim,
            "cats_elegiveis_ats_apos": cats,
            "situacoes": situacoes,
            "observacoes_homologacao": observacoes,
        })
        ConfiguracaoRegra.model_validate(cfg)
        reg = regras.salvar_rascunho(
            regra_id,
            RegraForm(versao=versao, observacoes=observacoes, configuracao=cfg),
            usuario=user.username,
        )
        auditoria.registrar(
            user.username,
            user.ip,
            OperacaoAuditoria.ALTERACAO,
            registro=regra_id,
            detalhes=f"Regra Contagem salva: {reg['versao']}",
        )
        return _redir(
            msg="Rascunho salvo",
            destino=f"/contagem-tempo/regras?regra_id={regra_id}",
        )
    except (ValidationError, ValueError) as e:
        msg = e.errors()[0].get("msg", str(e)) if isinstance(e, ValidationError) else str(e)
        return _redir(erro=msg, destino=f"/contagem-tempo/regras?regra_id={regra_id}")


@router.post("/regras/ativar/{regra_id}")
async def ativar_regra(regra_id: str, user=Depends(require_permission("configuracoes"))):
    try:
        reg = regras.ativar(regra_id, usuario=user.username)
        auditoria.registrar(
            user.username,
            user.ip,
            OperacaoAuditoria.ALTERACAO,
            registro=regra_id,
            detalhes=f"Regra Contagem ATIVADA: {reg['versao']}",
        )
        return _redir(
            msg=f"Regra {reg['versao']} ativada. Novos cálculos usarão esta versão.",
            destino=f"/contagem-tempo/regras?regra_id={regra_id}",
        )
    except (ValidationError, ValueError) as e:
        msg = e.errors()[0].get("msg", str(e)) if isinstance(e, ValidationError) else str(e)
        return _redir(erro=msg, destino=f"/contagem-tempo/regras?regra_id={regra_id}")


@router.post("/regras/arquivar/{regra_id}")
async def arquivar_regra(regra_id: str, user=Depends(require_permission("configuracoes"))):
    try:
        reg = regras.arquivar(regra_id, usuario=user.username)
        auditoria.registrar(
            user.username,
            user.ip,
            OperacaoAuditoria.ALTERACAO,
            registro=regra_id,
            detalhes=f"Regra Contagem arquivada: {reg['versao']}",
        )
        return _redir(msg="Regra arquivada", destino="/contagem-tempo/regras")
    except ValueError as e:
        return _redir(erro=str(e), destino=f"/contagem-tempo/regras?regra_id={regra_id}")
