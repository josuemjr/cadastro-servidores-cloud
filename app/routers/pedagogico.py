"""Router pedagógico."""

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from app.core.jinja_env import get_templates

from app.core.config import get_settings
from app.core.constants import OperacaoAuditoria
from app.core.dependencies import require_permission
from app.core.templates_helper import build_template_context, render
from app.services.auditoria_service import AuditoriaService
from app.services.servidor_service import get_servidor_service
from app.services.pdf_service import PDFService
from app.services.pedagogico_service import PedagogicoService

router = APIRouter(prefix="/pedagogico", tags=["pedagogico"])
settings = get_settings()
templates = get_templates()
pedagogico = PedagogicoService()
servidores = get_servidor_service()
auditoria = AuditoriaService()
pdf_service = PDFService()


def _ctx(request, user, **kw):
    return build_template_context(request, user, **kw)


def _form_bool(valor: str | None) -> bool:
    return (valor or "").strip().lower() in {"on", "true", "1", "yes", "sim"}


@router.get("/", response_class=HTMLResponse)
async def pedagogico_page(
    request: Request,
    aba: str = "matriz",
    user=Depends(require_permission("consultar")),
):
    # Um único carregamento (matriz já inclui turmas/disciplinas/atribuições)
    matriz_data = pedagogico.montar_matriz()
    docentes = servidores.list_docentes()
    return render(templates, request, "pedagogico/index.html", _ctx(
        request, user,
        aba=aba,
        matriz=matriz_data,
        turmas=matriz_data["turmas_registros"],
        turnos=pedagogico.get_turnos(),
        disciplinas=matriz_data["disciplinas"],
        disciplinas_registros=pedagogico.get_disciplinas_registros(),
        atribuicoes=matriz_data["atribuicoes"],
        por_turma=matriz_data["por_turma"],
        docentes=docentes,
        msg=request.query_params.get("msg"),
        erro=request.query_params.get("erro"),
    ))


# ── PDF ────────────────────────────────────────────────────────────────

@router.get("/pdf/matriz")
async def pdf_matriz(user=Depends(require_permission("consultar"))):
    data = pedagogico.dados_matriz_pdf()
    pdf = pdf_service.gerar_matriz_pedagogica(data)
    auditoria.registrar(user.username, user.ip, OperacaoAuditoria.EXPORTACAO, detalhes="PDF Matriz Pedagógica")
    return StreamingResponse(iter([pdf]), media_type="application/pdf")


@router.get("/pdf/por-turma")
async def pdf_por_turma(user=Depends(require_permission("consultar"))):
    grupos = pedagogico.professores_por_turma()
    pdf = pdf_service.gerar_professores_por_turma(grupos)
    auditoria.registrar(user.username, user.ip, OperacaoAuditoria.EXPORTACAO, detalhes="PDF Professores por Turma")
    return StreamingResponse(iter([pdf]), media_type="application/pdf")


# ── Turmas ─────────────────────────────────────────────────────────────

@router.post("/turma/incluir")
async def incluir_turma(
    turma: str = Form(...),
    turno: str = Form(""),
    user=Depends(require_permission("incluir")),
):
    try:
        pedagogico.add_turma(turma, turno)
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.INCLUSAO,
            detalhes=f"Turma: {turma} ({turno})" if turno else f"Turma: {turma}",
        )
        return RedirectResponse("/pedagogico/?aba=turmas&msg=Turma+incluída", status_code=303)
    except ValueError as e:
        return RedirectResponse(f"/pedagogico/?aba=turmas&erro={e}", status_code=303)


@router.post("/turma/alterar/{turma_id}")
async def alterar_turma(
    turma_id: str,
    turma: str = Form(...),
    turno: str = Form(""),
    user=Depends(require_permission("alterar")),
):
    try:
        pedagogico.atualizar_turma(turma_id, nome=turma, turno=turno)
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.ALTERACAO,
            registro=turma_id, detalhes=f"Turma: {turma} ({turno})" if turno else f"Turma: {turma}",
        )
        return RedirectResponse("/pedagogico/?aba=turmas&msg=Turma+alterada", status_code=303)
    except ValueError as e:
        return RedirectResponse(f"/pedagogico/?aba=turmas&erro={e}", status_code=303)


@router.post("/turma/excluir")
async def excluir_turma(
    turma_id: str = Form(...),
    user=Depends(require_permission("excluir")),
):
    reg = pedagogico.get_turma(turma_id)
    pedagogico.remove_turma(turma_id)
    detalhes = reg["nome"] if reg else turma_id
    auditoria.registrar(user.username, user.ip, OperacaoAuditoria.EXCLUSAO, detalhes=f"Turma: {detalhes}")
    return RedirectResponse("/pedagogico/?aba=turmas&msg=Turma+excluída", status_code=303)


# ── Disciplinas ────────────────────────────────────────────────────────

@router.post("/disciplina/incluir")
async def incluir_disciplina(
    disciplina: str = Form(...),
    padrao: str = Form(""),
    user=Depends(require_permission("incluir")),
):
    try:
        pedagogico.add_disciplina(disciplina, padrao=_form_bool(padrao))
        auditoria.registrar(user.username, user.ip, OperacaoAuditoria.INCLUSAO, detalhes=f"Disciplina: {disciplina}")
        return RedirectResponse("/pedagogico/?aba=disciplinas&msg=Disciplina+incluída", status_code=303)
    except ValueError as e:
        return RedirectResponse(f"/pedagogico/?aba=disciplinas&erro={e}", status_code=303)


@router.post("/disciplina/alterar")
async def alterar_disciplina(
    disciplina_antiga: str = Form(...),
    disciplina: str = Form(...),
    padrao: str = Form(""),
    user=Depends(require_permission("alterar")),
):
    try:
        pedagogico.atualizar_disciplina(
            disciplina_antiga,
            disciplina,
            padrao=_form_bool(padrao),
        )
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.ALTERACAO,
            detalhes=f"Disciplina: {disciplina_antiga} → {disciplina}",
        )
        return RedirectResponse("/pedagogico/?aba=disciplinas&msg=Disciplina+alterada", status_code=303)
    except ValueError as e:
        return RedirectResponse(f"/pedagogico/?aba=disciplinas&erro={e}", status_code=303)


@router.post("/disciplina/excluir")
async def excluir_disciplina(
    disciplina: str = Form(...),
    user=Depends(require_permission("excluir")),
):
    try:
        pedagogico.remove_disciplina(disciplina)
        auditoria.registrar(user.username, user.ip, OperacaoAuditoria.EXCLUSAO, detalhes=f"Disciplina: {disciplina}")
        return RedirectResponse("/pedagogico/?aba=disciplinas&msg=Disciplina+excluída", status_code=303)
    except ValueError as e:
        return RedirectResponse(f"/pedagogico/?aba=disciplinas&erro={e}", status_code=303)


# ── Atribuições (turma × disciplina × professor) ───────────────────────

@router.post("/atribuicao/incluir")
async def incluir_atribuicao(
    turma: str = Form(...),
    disciplina: str = Form(...),
    id_servidor: str = Form(...),
    user=Depends(require_permission("incluir")),
):
    srv = servidores.get_by_id(id_servidor)
    if not srv:
        return RedirectResponse("/pedagogico/?aba=atribuicoes&erro=Professor+não+encontrado", status_code=303)
    try:
        pedagogico.criar_atribuicao(turma, disciplina, id_servidor, srv.nome)
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.INCLUSAO,
            registro=id_servidor, detalhes=f"{turma} / {disciplina}",
        )
        return RedirectResponse("/pedagogico/?aba=atribuicoes&msg=Atribuição+incluída", status_code=303)
    except ValueError as e:
        return RedirectResponse(f"/pedagogico/?aba=atribuicoes&erro={e}", status_code=303)


@router.post("/atribuicao/alterar/{atribuicao_id}")
async def alterar_atribuicao(
    atribuicao_id: str,
    turma: str = Form(...),
    disciplina: str = Form(...),
    id_servidor: str = Form(...),
    user=Depends(require_permission("alterar")),
):
    srv = servidores.get_by_id(id_servidor)
    if not srv:
        return RedirectResponse("/pedagogico/?aba=atribuicoes&erro=Professor+não+encontrado", status_code=303)
    try:
        pedagogico.atualizar_atribuicao(
            atribuicao_id, turma=turma, disciplina=disciplina,
            id_servidor=id_servidor, professor=srv.nome,
        )
        auditoria.registrar(
            user.username, user.ip, OperacaoAuditoria.ALTERACAO,
            registro=atribuicao_id, detalhes=f"{turma} / {disciplina}",
        )
        return RedirectResponse("/pedagogico/?aba=atribuicoes&msg=Atribuição+alterada", status_code=303)
    except ValueError as e:
        return RedirectResponse(f"/pedagogico/?aba=atribuicoes&erro={e}", status_code=303)


@router.post("/atribuicao/excluir/{atribuicao_id}")
async def excluir_atribuicao(
    atribuicao_id: str,
    user=Depends(require_permission("excluir")),
):
    pedagogico.excluir_atribuicao(atribuicao_id)
    auditoria.registrar(user.username, user.ip, OperacaoAuditoria.EXCLUSAO, registro=atribuicao_id)
    return RedirectResponse("/pedagogico/?aba=atribuicoes&msg=Atribuição+excluída", status_code=303)


@router.post("/importar-excel")
async def importar_excel(user=Depends(require_permission("incluir"))):
    n = pedagogico.importar_do_excel(servidores)
    auditoria.registrar(user.username, user.ip, OperacaoAuditoria.INCLUSAO, detalhes=f"Importação Excel: {n} atribuições")
    return RedirectResponse(f"/pedagogico/?aba=atribuicoes&msg=Importados+{n}+registros+do+cadastro", status_code=303)
