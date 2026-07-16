"""Importa app/data/*.json e auditoria.ndjson para PostgreSQL (one-shot).

Uso (raiz do projeto):
  python -m scripts.importar_json_para_postgres
  python scripts/importar_json_para_postgres.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Permite `python scripts/importar_json_para_postgres.py` sem -m
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from sqlalchemy import delete

from app.core.config import get_settings
from app.core.constants import LISTAS_GERENCIADAS
from app.core.dates import parse_date
from app.db.models import (
    AuditoriaRow,
    BancoHorasConta,
    BancoHorasMovimento,
    ContagemHistoricoCalculo,
    ContagemRegra,
    ContagemTempo,
    ListaItem,
    PedagogicoAtribuicao,
    PedagogicoDisciplina,
    PedagogicoTurma,
    ProtocoloSeiRow,
    ProntuarioFuncionalRow,
    ServidorMeta,
    ServidorRow,
    UsuarioRow,
    VantagensAts,
    VantagensHistoricoCalculo,
    VantagensIntercorrencia,
    VantagensLp,
    VantagensParametros,
)
from app.db.session import init_db, session_scope
from app.services.pedagogico_service import DISCIPLINAS_PADRAO


def _read_json(path: Path) -> object | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        print(f"  [aviso] falha ao ler {path.name}: {exc}")
        return None


def _servidor_kwargs(raw: dict) -> dict:
    from app.core.formatters import normalizar_cpf_digitos

    cols = {c.name for c in ServidorRow.__table__.columns}
    out: dict = {}
    for col in cols:
        if col not in raw and col not in ("ativo", "cpf_digitos"):
            continue
        val = raw.get(col)
        if col in ("nascimento", "data"):
            out[col] = parse_date(val)
        elif col == "ativo":
            out[col] = bool(raw.get("ativo", True))
        elif col == "nome":
            out[col] = str(val or "").strip()
        elif col == "cpf_digitos":
            continue
        else:
            out[col] = val
    out.setdefault("nome", "")
    out.setdefault("ativo", True)
    digits = normalizar_cpf_digitos(out.get("cpf") or raw.get("cpf"))
    out["cpf_digitos"] = digits if digits and len(digits) == 11 else None
    return out


def importar(data_dir: Path | None = None) -> dict[str, int]:
    settings = get_settings()
    data_dir = data_dir or settings.data_dir
    init_db()
    counts: dict[str, int] = {}

    with session_scope() as session:
        # ── Servidores ──────────────────────────────────────────────────
        session.execute(delete(ServidorRow))
        raw = _read_json(data_dir / "servidores.json") or {}
        if isinstance(raw, dict):
            items = raw.get("servidores") or []
        else:
            items = raw if isinstance(raw, list) else []
        n = 0
        for item in items:
            if not isinstance(item, dict) or not item.get("id_servidor"):
                continue
            session.add(ServidorRow(**_servidor_kwargs(item)))
            n += 1
        counts["servidores"] = n

        # ── Listas ──────────────────────────────────────────────────────
        session.execute(delete(ListaItem))
        raw = _read_json(data_dir / "listas.json") or {}
        n = 0
        if isinstance(raw, dict):
            for chave in LISTAS_GERENCIADAS:
                valores = raw.get(chave) or []
                if not isinstance(valores, list):
                    continue
                for ordem, valor in enumerate(valores):
                    v = str(valor).strip()
                    if not v:
                        continue
                    session.add(ListaItem(chave=chave, valor=v, ordem=ordem))
                    n += 1
        counts["listas"] = n

        # ── Usuários ────────────────────────────────────────────────────
        session.execute(delete(UsuarioRow))
        raw = _read_json(data_dir / "usuarios.json") or {}
        n = 0
        if isinstance(raw, dict):
            for username, u in raw.items():
                if not isinstance(u, dict):
                    continue
                session.add(
                    UsuarioRow(
                        username=str(u.get("username") or username),
                        nome=str(u.get("nome") or username),
                        perfil=str(u.get("perfil") or "consulta"),
                        password_hash=str(u.get("password_hash") or ""),
                        ativo=bool(u.get("ativo", True)),
                    )
                )
                n += 1
        counts["usuarios"] = n

        # ── Pedagógico ──────────────────────────────────────────────────
        session.execute(delete(PedagogicoAtribuicao))
        session.execute(delete(PedagogicoTurma))
        session.execute(delete(PedagogicoDisciplina))
        raw = _read_json(data_dir / "pedagogico.json") or {}
        turmas = (raw.get("turmas") if isinstance(raw, dict) else None) or []
        disciplinas = (raw.get("disciplinas") if isinstance(raw, dict) else None) or []
        atribs = (raw.get("atribuicoes") if isinstance(raw, dict) else None) or []
        if not disciplinas:
            disciplinas = list(DISCIPLINAS_PADRAO)
        for d in disciplinas:
            nome = str(d).strip()
            if nome:
                session.merge(
                    PedagogicoDisciplina(
                        nome=nome,
                        ativo=True,
                        padrao=nome in DISCIPLINAS_PADRAO,
                    )
                )
        n_turmas = 0
        for i, t in enumerate(turmas):
            if isinstance(t, str):
                nome = t.strip()
                if not nome:
                    continue
                session.add(PedagogicoTurma(id=f"TUR-{i + 1:04d}", nome=nome, turno="", ativo=True))
                n_turmas += 1
            elif isinstance(t, dict) and t.get("nome"):
                session.add(
                    PedagogicoTurma(
                        id=str(t.get("id") or f"TUR-{i + 1:04d}"),
                        nome=str(t["nome"]).strip(),
                        turno=str(t.get("turno") or "").strip(),
                        ativo=bool(t.get("ativo", True)),
                    )
                )
                n_turmas += 1
        n_atribs = 0
        for a in atribs:
            if not isinstance(a, dict) or not a.get("id"):
                continue
            session.add(
                PedagogicoAtribuicao(
                    id=str(a["id"]),
                    turma_id=a.get("turma_id"),
                    turma=a.get("turma"),
                    disciplina=a.get("disciplina"),
                    id_servidor=a.get("id_servidor"),
                    professor=a.get("professor"),
                    ativo=bool(a.get("ativo", True)),
                )
            )
            n_atribs += 1
        counts["pedagogico_turmas"] = n_turmas
        counts["pedagogico_disciplinas"] = len(disciplinas)
        counts["pedagogico_atribuicoes"] = n_atribs

        # ── Protocolo SEI ───────────────────────────────────────────────
        session.execute(delete(ProtocoloSeiRow))
        raw = _read_json(data_dir / "protocolo_sei.json") or {}
        n = 0
        if isinstance(raw, dict):
            for tipo in ("enviados", "recebidos"):
                for item in raw.get(tipo) or []:
                    if not isinstance(item, dict) or not item.get("id"):
                        continue
                    session.add(
                        ProtocoloSeiRow(
                            id=str(item["id"]),
                            tipo=tipo,
                            n_registro_sei=str(item.get("n_registro_sei") or ""),
                            data=parse_date(item.get("data")),
                            assunto=item.get("assunto"),
                            interessado=item.get("interessado"),
                            destinatario=item.get("destinatario") if tipo == "enviados" else None,
                            origem=item.get("origem") if tipo == "recebidos" else None,
                            observacoes=item.get("observacoes"),
                            status=str(item.get("status") or "Pendente"),
                            conclusao=parse_date(item.get("conclusao")),
                            ativo=bool(item.get("ativo", True)),
                        )
                    )
                    n += 1
        counts["protocolo_sei"] = n

        # ── Prontuário ──────────────────────────────────────────────────
        session.execute(delete(ProntuarioFuncionalRow))
        raw = _read_json(data_dir / "prontuario_funcional.json") or {}
        n = 0
        if isinstance(raw, dict):
            for tipo in ("recebidos", "enviados"):
                for item in raw.get(tipo) or []:
                    if not isinstance(item, dict) or not item.get("id"):
                        continue
                    session.add(
                        ProntuarioFuncionalRow(
                            id=str(item["id"]),
                            tipo=tipo,
                            nome=str(item.get("nome") or ""),
                            cpf=item.get("cpf"),
                            cargo_funcao=item.get("cargo_funcao"),
                            unidade_escolar=item.get("unidade_escolar"),
                            motivo=item.get("motivo"),
                            a_partir_de=str(item.get("a_partir_de") or ""),
                            observacoes=item.get("observacoes"),
                            usuario=item.get("usuario"),
                            criado_em=item.get("criado_em"),
                            atualizado_em=item.get("atualizado_em"),
                            atualizado_por=item.get("atualizado_por"),
                            status=str(item.get("status") or "registrado"),
                            confirmado_em=item.get("confirmado_em"),
                            confirmado_por=item.get("confirmado_por"),
                        )
                    )
                    n += 1
        counts["prontuario_funcional"] = n

        # ── Vantagens ───────────────────────────────────────────────────
        session.execute(delete(VantagensAts))
        session.execute(delete(VantagensLp))
        session.execute(delete(VantagensIntercorrencia))
        session.execute(delete(VantagensHistoricoCalculo))
        raw = _read_json(data_dir / "vantagens_funcionais.json") or {}
        n_ats = n_lp = 0
        if isinstance(raw, dict):
            for item in raw.get("ats") or []:
                if isinstance(item, dict) and item.get("id"):
                    payload = dict(item)
                    rid = str(payload.pop("id"))
                    session.add(VantagensAts(id=rid, payload=payload))
                    n_ats += 1
            for item in raw.get("lp") or []:
                if isinstance(item, dict) and item.get("id"):
                    payload = dict(item)
                    rid = str(payload.pop("id"))
                    session.add(VantagensLp(id=rid, payload=payload))
                    n_lp += 1
            for item in raw.get("intercorrencias") or []:
                if isinstance(item, dict) and item.get("id"):
                    payload = dict(item)
                    rid = str(payload.pop("id"))
                    session.add(VantagensIntercorrencia(id=rid, payload=payload))
            for item in raw.get("historico_calculo") or []:
                if isinstance(item, dict):
                    session.add(VantagensHistoricoCalculo(payload=dict(item)))
        counts["vantagens_ats"] = n_ats
        counts["vantagens_lp"] = n_lp

        session.execute(delete(VantagensParametros))
        raw = _read_json(data_dir / "vantagens_parametros.json") or {}
        if isinstance(raw, dict):
            session.add(
                VantagensParametros(
                    id=1,
                    ats_anos=int(raw.get("ats_anos", 5)),
                    lp_anos=int(raw.get("lp_anos", 5)),
                    limiar_alerta_dias=int(raw.get("limiar_alerta_dias", 90)),
                )
            )
        counts["vantagens_parametros"] = 1

        # ── Contagem de Tempo ───────────────────────────────────────────
        session.execute(delete(ContagemHistoricoCalculo))
        session.execute(delete(ContagemTempo))
        session.execute(delete(ContagemRegra))
        raw = _read_json(data_dir / "contagem_tempo.json") or {}
        n_f = n_h = n_r = 0
        if isinstance(raw, dict):
            for item in raw.get("fichas") or []:
                if isinstance(item, dict) and item.get("id"):
                    payload = dict(item)
                    rid = str(payload.pop("id"))
                    id_servidor = payload.pop("id_servidor", None)
                    cpf = str(payload.pop("cpf", "") or "")
                    ativo = bool(payload.pop("ativo", True))
                    session.add(
                        ContagemTempo(
                            id=rid,
                            id_servidor=id_servidor,
                            cpf=cpf,
                            payload=payload,
                            ativo=ativo,
                        )
                    )
                    n_f += 1
            for item in raw.get("historico_calculo") or []:
                if isinstance(item, dict) and item.get("ficha_id"):
                    payload = dict(item)
                    payload.pop("id", None)
                    ficha_id = str(payload.pop("ficha_id"))
                    session.add(
                        ContagemHistoricoCalculo(ficha_id=ficha_id, payload=payload)
                    )
                    n_h += 1
            for item in raw.get("regras") or []:
                if isinstance(item, dict) and item.get("id") and item.get("versao"):
                    session.add(
                        ContagemRegra(
                            id=str(item["id"]),
                            versao=str(item["versao"]),
                            status=str(item.get("status") or "rascunho"),
                            configuracao=dict(item.get("configuracao") or {}),
                            criado_por=item.get("criado_por"),
                            atualizado_por=item.get("atualizado_por"),
                            ativado_por=item.get("ativado_por"),
                            criado_em=item.get("criado_em"),
                            atualizado_em=item.get("atualizado_em"),
                            ativado_em=item.get("ativado_em"),
                            observacoes=item.get("observacoes") or "",
                        )
                    )
                    n_r += 1
        counts["contagem_tempo"] = n_f
        counts["contagem_historico"] = n_h
        counts["contagem_regras"] = n_r

        # ── Banco de horas ──────────────────────────────────────────────
        session.execute(delete(BancoHorasMovimento))
        session.execute(delete(BancoHorasConta))
        raw = _read_json(data_dir / "banco_horas.json") or {}
        n_c = n_m = 0
        if isinstance(raw, dict):
            for c in raw.get("contas") or []:
                if isinstance(c, dict) and c.get("id") and c.get("cpf"):
                    payload = dict(c)
                    cid = str(payload.pop("id"))
                    cpf = str(payload.pop("cpf"))
                    session.add(BancoHorasConta(id=cid, cpf=cpf, payload=payload, ativo=True))
                    n_c += 1
            for m in raw.get("movimentos") or []:
                if isinstance(m, dict) and m.get("id") and m.get("cpf"):
                    payload = dict(m)
                    mid = str(payload.pop("id"))
                    cpf = str(payload.pop("cpf"))
                    session.add(BancoHorasMovimento(id=mid, cpf=cpf, payload=payload, ativo=True))
                    n_m += 1
        counts["banco_horas_contas"] = n_c
        counts["banco_horas_movimentos"] = n_m

        # ── Servidores meta ─────────────────────────────────────────────
        session.execute(delete(ServidorMeta))
        raw = _read_json(data_dir / "servidores_meta.json") or {}
        n = 0
        if isinstance(raw, dict):
            for sid, info in raw.items():
                ativo = True
                if isinstance(info, dict):
                    ativo = bool(info.get("ativo", True))
                session.add(ServidorMeta(id_servidor=str(sid), ativo=ativo))
                n += 1
        counts["servidores_meta"] = n

        # ── Auditoria ───────────────────────────────────────────────────
        session.execute(delete(AuditoriaRow))
        n = 0
        ndjson = data_dir / "auditoria.ndjson"
        legacy = data_dir / "auditoria.json"
        records: list[dict] = []
        if ndjson.exists():
            for line in ndjson.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        elif legacy.exists():
            raw = _read_json(legacy)
            if isinstance(raw, list):
                records = [x for x in raw if isinstance(x, dict)]
        for entry in records:
            session.add(
                AuditoriaRow(
                    data=entry.get("data"),
                    hora=entry.get("hora"),
                    usuario=entry.get("usuario"),
                    ip=entry.get("ip"),
                    operacao=entry.get("operacao"),
                    registro=entry.get("registro"),
                    campo_alterado=entry.get("campo_alterado"),
                    valor_anterior=entry.get("valor_anterior"),
                    valor_novo=entry.get("valor_novo"),
                    detalhes=entry.get("detalhes"),
                )
            )
            n += 1
        counts["auditoria"] = n

    return counts


def main() -> None:
    data_dir = get_settings().data_dir
    if len(sys.argv) > 1:
        data_dir = Path(sys.argv[1])
    print("Importando JSON -> PostgreSQL...")
    print(f"Fonte: {data_dir}")
    print(f"DATABASE_URL configurada: {'sim' if get_settings().database_url else 'NAO'}")
    counts = importar(data_dir)
    print("Resumo:")
    for k, v in counts.items():
        print(f"  {k}: {v}")
    print("Concluido.")


if __name__ == "__main__":
    main()
