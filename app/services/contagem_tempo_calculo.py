"""Motor de contagem de tempo — regra v1_excel_2024 (fiel à planilha ContagemTempo2024)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from app.core.timeutil import today_br

VERSAO_REGRA = "v1_excel_2024"

# Ordem das colunas J:S da planilha
CODIGOS_DEDUCAO: tuple[str, ...] = (
    "FM",
    "J",
    "LF",
    "LS",
    "I",
    "LSV",
    "IE",
    "OUTROS_1",
    "OUTROS_2",
    "CONC",
)

# Códigos com rótulo fixo (sem descrição livre)
CODIGOS_DEDUCAO_FIXOS: tuple[str, ...] = (
    "FM",
    "J",
    "LF",
    "LS",
    "I",
    "LSV",
    "IE",
    "CONC",
)

LABELS_DEDUCAO: dict[str, str] = {
    "FM": "Falta Médica",
    "J": "Justificada",
    "LF": "Licença Família",
    "LS": "Licença Saúde",
    "I": "Injustificada",
    "LSV": "Licença sem Vencimentos",
    "IE": "Interrupção do exercício",
    "OUTROS_1": "Outros (1)",
    "OUTROS_2": "Outros (2)",
    "CONC": "Concomitante",
}

# Comprimentos de mês de ano não bissexto (tabela TEMPO da planilha)
_MONTH_LENS = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)

CAT_ATS_APOS = frozenset({"A", "F", "P"})


def dias_inclusivos(inicio: date | None, fim: date | None) -> int | None:
    """Dias inclusivos (fim − início + 1). None se datas incompletas ou intervalo inválido."""
    if inicio is None or fim is None:
        return None
    total = (fim - inicio).days + 1
    if total < 1:
        return None
    return total


def soma_deducoes(deducoes: dict[str, Any] | None) -> int:
    total = 0
    for codigo in CODIGOS_DEDUCAO:
        try:
            total += max(0, int((deducoes or {}).get(codigo) or 0))
        except (TypeError, ValueError):
            continue
    return total


def saldo_periodo(dias_brutos: int | None, deducoes: dict[str, Any] | None) -> int | None:
    """Saldo líquido. None se não houver bruto; 0 fica None apenas na UI da planilha — aqui retorna 0."""
    if dias_brutos is None:
        return None
    return int(dias_brutos) - soma_deducoes(deducoes)


def dias_para_anos_meses_dias(total_dias: int) -> tuple[int, int, int]:
    """Conversão equivalente à tabela TEMPO (ano=365; meses por calendário não bissexto)."""
    total = max(0, int(total_dias))
    anos = total // 365
    resto = total % 365
    meses = 0
    for ml in _MONTH_LENS:
        if resto >= ml:
            resto -= ml
            meses += 1
        else:
            break
    return anos, meses, resto


def formatar_anos_meses_dias(total_dias: int | None, *, estilo: str = "longo") -> str:
    if total_dias is None or total_dias == "" or int(total_dias or 0) == 0:
        return ""
    a, m, d = dias_para_anos_meses_dias(int(total_dias))
    if estilo == "curto":
        return f"{a} ano(s),   {m} mês(es)   e   {d} dia(s)"
    return f"{a} ANO(S),   {m} MÊS(ES)   E   {d} DIA(S)"


def idade_aproximada_anos(nascimento: date | None, *, hoje: date | None = None) -> str:
    if not nascimento:
        return ""
    ref = hoje or today_br()
    anos = int((ref - nascimento).days / 365.25)
    return f"{anos} anos"


def idade_detalhada(nascimento: date | None, *, hoje: date | None = None) -> str:
    """Equivalente a DATEDIF Y / YM / MD do Excel."""
    if not nascimento:
        return ""
    ref = hoje or today_br()
    if ref < nascimento:
        return ""
    y = ref.year - nascimento.year
    m = ref.month - nascimento.month
    d = ref.day - nascimento.day
    if d < 0:
        m -= 1
        # dias do mês anterior à data de referência
        mes_ant = ref.month - 1 or 12
        ano_ant = ref.year if ref.month > 1 else ref.year - 1
        if mes_ant == 2:
            bissexto = ano_ant % 4 == 0 and (ano_ant % 100 != 0 or ano_ant % 400 == 0)
            dias_mes_ant = 29 if bissexto else 28
        else:
            dias_mes_ant = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[mes_ant - 1]
        d += dias_mes_ant
    if m < 0:
        y -= 1
        m += 12
    return f"{y} Ano(s) {m} Mês(es) e {d} Dia(s)"


def _norm(s: Any) -> str:
    return str(s or "").strip()


def _norm_cat(s: Any) -> str:
    return _norm(s).upper()


def _parse_iso(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    s = str(value).strip()[:10]
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def _enriquecer_periodo(p: dict[str, Any]) -> dict[str, Any]:
    out = dict(p)
    origem = _norm(out.get("origem") or "comum").lower()
    out["origem"] = "eventual" if origem == "eventual" else "comum"
    inicio = _parse_iso(out.get("inicio"))
    fim = _parse_iso(out.get("fim"))
    out["inicio"] = inicio.isoformat() if inicio else ""
    out["fim"] = fim.isoformat() if fim else ""
    ded = {c: max(0, int(out.get("deducoes", {}).get(c) or 0)) for c in CODIGOS_DEDUCAO}
    # aceita também campos flat
    for c in CODIGOS_DEDUCAO:
        if c in out and out.get("deducoes") is None:
            try:
                ded[c] = max(0, int(out.get(c) or 0))
            except (TypeError, ValueError):
                pass
    out["deducoes"] = ded
    out["outros_1_desc"] = _norm(out.get("outros_1_desc"))
    out["outros_2_desc"] = _norm(out.get("outros_2_desc"))
    out["cat"] = _norm_cat(out.get("cat"))
    out["quadro"] = _norm(out.get("quadro")).upper()
    out["campo"] = _norm(out.get("campo")).upper()
    out["cargo_funcao"] = _norm(out.get("cargo_funcao"))
    out["unidade_escolar"] = _norm(out.get("unidade_escolar"))

    if out["origem"] == "eventual":
        informado = out.get("dias_informados")
        try:
            bruto = int(informado) if informado not in (None, "") else None
        except (TypeError, ValueError):
            bruto = None
        if bruto is None:
            bruto = dias_inclusivos(inicio, fim)
        out["dias_brutos"] = bruto
        out["saldo"] = bruto  # eventual não aplica J:S na planilha
    else:
        bruto = dias_inclusivos(inicio, fim)
        out["dias_brutos"] = bruto
        out["dias_informados"] = None
        sal = saldo_periodo(bruto, ded)
        out["saldo"] = sal
    return out


def _consolidados_comuns(
    *,
    comuns: list[dict],
    eventuais: list[dict],
    cargo_atual: str,
    unidade_atual: str,
    cats_eventual: frozenset[str] | set[str],
) -> dict[str, int]:
    def _saldo(p: dict) -> int:
        return int(p.get("saldo") or 0)

    def _dias_ev(p: dict) -> int:
        return int(p.get("dias_brutos") or 0)

    total_bruto_comum = sum(int(p["dias_brutos"] or 0) for p in comuns if p.get("dias_brutos") is not None)
    total_saldo_comum = sum(_saldo(p) for p in comuns)
    total_eventual = sum(_dias_ev(p) for p in eventuais)

    ua_ue = 0
    if unidade_atual:
        ua_ue = sum(_saldo(p) for p in comuns if p["unidade_escolar"] == unidade_atual)
        ua_ue += sum(_dias_ev(p) for p in eventuais if p["unidade_escolar"] == unidade_atual)

    tempo_cargo = sum(
        _saldo(p) for p in comuns if p["cargo_funcao"] == cargo_atual and p["cat"] == "A"
    )
    tempo_funcao = sum(
        _saldo(p) for p in comuns if p["cat"] != "A" and p["cargo_funcao"] == cargo_atual
    )
    tempo_funcao += sum(_saldo(p) for p in comuns if p["cargo_funcao"].upper() == "ESTAGIÁRIO")
    if cargo_atual == "PEB-I / PROF I":
        tempo_funcao += sum(_dias_ev(p) for p in eventuais if p["campo"] == "CLASSE")
    elif cargo_atual == "PEB-II / PROF II":
        tempo_funcao += sum(_dias_ev(p) for p in eventuais if p["campo"] == "AULA")

    tempo_eventual = sum(
        _dias_ev(p)
        for p in eventuais
        if p["cargo_funcao"] == cargo_atual and p["cat"] in cats_eventual
    )
    tempo_cargo_funcao = tempo_cargo + tempo_funcao + tempo_eventual
    tempo_magisterio = sum(_saldo(p) for p in comuns if p["quadro"] == "QM")
    tempo_magisterio += sum(_dias_ev(p) for p in eventuais if p["quadro"] == "QM")
    tempo_lc1093 = sum(
        _saldo(p) for p in comuns if p["cargo_funcao"] == cargo_atual and p["cat"] == "O"
    )
    tempo_lc1093 += sum(
        _dias_ev(p) for p in eventuais if p["cargo_funcao"] == cargo_atual and p["cat"] == "V"
    )

    return {
        "ua_ue": ua_ue,
        "cargo": tempo_cargo,
        "funcao": tempo_funcao,
        "cargo_funcao": tempo_cargo_funcao,
        "magisterio": tempo_magisterio,
        "lc_1093": tempo_lc1093,
        "prof_eventual": tempo_eventual,
        "total_bruto_comum": total_bruto_comum,
        "total_saldo_comum": total_saldo_comum,
        "total_eventual": total_eventual,
    }


def _amplitude(periodos: list[dict]) -> tuple[str, str]:
    datas_ini = [_parse_iso(p["inicio"]) for p in periodos if p.get("inicio")]
    datas_fim = [_parse_iso(p["fim"]) for p in periodos if p.get("fim")]
    datas_ini = [d for d in datas_ini if d]
    datas_fim = [d for d in datas_fim if d]
    return (
        min(datas_ini).isoformat() if datas_ini else "",
        max(datas_fim).isoformat() if datas_fim else "",
    )


def calcular_contagem_v1(
    ficha: dict[str, Any],
    *,
    hoje: date | None = None,
) -> dict[str, Any]:
    """Consolidações fiéis à planilha ContagemTempo2024."""
    ref = hoje or today_br()
    cargo_atual = _norm(ficha.get("cargo_funcao"))
    cat_atual = _norm_cat(ficha.get("cat"))
    unidade_atual = _norm(ficha.get("unidade_atual") or ficha.get("unidade_escolar_atual"))
    nascimento = _parse_iso(ficha.get("nascimento"))

    periodos = [_enriquecer_periodo(p) for p in (ficha.get("periodos") or [])]
    comuns = [p for p in periodos if p["origem"] == "comum" and p.get("saldo") is not None]
    eventuais = [p for p in periodos if p["origem"] == "eventual" and p.get("dias_brutos") is not None]

    base = _consolidados_comuns(
        comuns=comuns,
        eventuais=eventuais,
        cargo_atual=cargo_atual,
        unidade_atual=unidade_atual,
        cats_eventual=frozenset({"V", "S"}),
    )
    soma_fm = sum(int(p["deducoes"].get("FM") or 0) for p in comuns)
    soma_ls = sum(int(p["deducoes"].get("LS") or 0) for p in comuns)
    soma_ded = sum(soma_deducoes(p["deducoes"]) for p in comuns)

    if cat_atual in CAT_ATS_APOS:
        adicional_ats = base["total_saldo_comum"] + base["total_eventual"]
        aposentadoria = adicional_ats + soma_fm + soma_ls
        aposentadoria_especial = aposentadoria
    else:
        adicional_ats = 0
        aposentadoria = 0
        aposentadoria_especial = 0

    periodo_inicio, periodo_fim = _amplitude(periodos)
    totais = {
        **base,
        "soma_deducoes": soma_ded,
        "soma_fm": soma_fm,
        "soma_ls": soma_ls,
        "adicional_ats": adicional_ats,
        "aposentadoria": aposentadoria,
        "aposentadoria_especial": aposentadoria_especial,
    }
    textos = {k: formatar_anos_meses_dias(v, estilo="curto") for k, v in totais.items()}
    situacoes_mem = []
    for codigo in CODIGOS_DEDUCAO:
        dias = sum(int(p["deducoes"].get(codigo) or 0) for p in comuns)
        if dias:
            situacoes_mem.append({
                "codigo": codigo,
                "nome": LABELS_DEDUCAO.get(codigo, codigo),
                "dias": dias,
                "desconta_liquido": True,
                "conta_ats": False,
                "conta_aposentadoria": codigo in ("FM", "LS"),
                "conta_aposentadoria_especial": codigo in ("FM", "LS"),
                "fundamento": "Regra fixa v1_excel_2024 (planilha).",
            })

    memoria = {
        "versao_regra": VERSAO_REGRA,
        "motor": "v1",
        "observacoes_regra": [
            "Dias inclusivos (fim − início + 1).",
            "Saldo comum = bruto − soma FM/J/LF/LS/I/LSV/IE/OUTROS_1/OUTROS_2/CONC.",
            "Professor Eventual: dias informados manualmente (fiel à planilha).",
            "Aposentadoria reinclui FM e LS; Aposentadoria Especial idêntica à comum (v1).",
        ],
        "situacoes": situacoes_mem,
        "cat_atual": cat_atual,
        "cargo_atual": cargo_atual,
        "unidade_atual": unidade_atual,
        "data_referencia": ref.isoformat(),
    }
    return {
        "versao_regra": VERSAO_REGRA,
        "regra_id": None,
        "motor": "v1",
        "data_referencia": ref.isoformat(),
        "periodos": periodos,
        "totais": totais,
        "textos": textos,
        "periodo_inicio": periodo_inicio,
        "periodo_fim": periodo_fim,
        "idade": idade_aproximada_anos(nascimento, hoje=ref),
        "idade_detalhada": idade_detalhada(nascimento, hoje=ref),
        "memoria": memoria,
        "labels_deducao": dict(LABELS_DEDUCAO),
    }


def _enriquecer_periodo_v2(p: dict[str, Any], efeitos: dict[str, Any]) -> dict[str, Any]:
    """Saldo líquido considera apenas códigos com desconta_liquido=True."""
    out = _enriquecer_periodo(p)
    if out["origem"] != "comum" or out.get("dias_brutos") is None:
        return out
    ded = out.get("deducoes") or {}
    desconto = 0
    for codigo, dias in ded.items():
        ef = efeitos.get(codigo) or {}
        if ef.get("desconta_liquido", True):
            try:
                desconto += max(0, int(dias or 0))
            except (TypeError, ValueError):
                pass
    out["saldo"] = int(out["dias_brutos"]) - desconto
    out["desconto_liquido"] = desconto
    return out


def calcular_contagem_v2(
    ficha: dict[str, Any],
    configuracao: dict[str, Any],
    *,
    hoje: date | None = None,
    regra_id: str | None = None,
    versao_regra: str | None = None,
) -> dict[str, Any]:
    """Motor configurável — efeitos lidos do snapshot da regra."""
    from app.schemas.contagem_regras import ConfiguracaoRegra

    cfg = ConfiguracaoRegra.model_validate(configuracao or {})
    ref = hoje or today_br()
    cargo_atual = _norm(ficha.get("cargo_funcao"))
    cat_atual = _norm_cat(ficha.get("cat"))
    unidade_atual = _norm(ficha.get("unidade_atual") or ficha.get("unidade_escolar_atual"))
    nascimento = _parse_iso(ficha.get("nascimento"))

    efeitos = {s.codigo: s.efeitos.as_dict() for s in cfg.situacoes}
    labels = {s.codigo: s.nome for s in cfg.situacoes}
    for c, n in LABELS_DEDUCAO.items():
        labels.setdefault(c, n)

    periodos = [_enriquecer_periodo_v2(p, efeitos) for p in (ficha.get("periodos") or [])]
    comuns = [p for p in periodos if p["origem"] == "comum" and p.get("saldo") is not None]
    eventuais = [p for p in periodos if p["origem"] == "eventual" and p.get("dias_brutos") is not None]

    cats_ev = frozenset(x.upper() for x in (cfg.eventual.cats_incluidas or ["V", "S"]))
    base = _consolidados_comuns(
        comuns=comuns,
        eventuais=eventuais,
        cargo_atual=cargo_atual,
        unidade_atual=unidade_atual,
        cats_eventual=cats_ev,
    )

    soma_por_codigo: dict[str, int] = {c: 0 for c in CODIGOS_DEDUCAO}
    for p in comuns:
        for c in CODIGOS_DEDUCAO:
            soma_por_codigo[c] += int((p.get("deducoes") or {}).get(c) or 0)

    soma_ded = sum(
        dias for cod, dias in soma_por_codigo.items()
        if (efeitos.get(cod) or {}).get("desconta_liquido", True)
    )

    cats_eleg = frozenset(x.upper() for x in cfg.cats_elegiveis_ats_apos)
    if cat_atual in cats_eleg:
        liquido = base["total_saldo_comum"] + base["total_eventual"]
        reinclui_ats = sum(
            dias for cod, dias in soma_por_codigo.items()
            if (efeitos.get(cod) or {}).get("conta_ats")
        )
        reinclui_apos = sum(
            dias for cod, dias in soma_por_codigo.items()
            if (efeitos.get(cod) or {}).get("conta_aposentadoria")
        )
        reinclui_esp = sum(
            dias for cod, dias in soma_por_codigo.items()
            if (efeitos.get(cod) or {}).get("conta_aposentadoria_especial")
        )
        adicional_ats = liquido + reinclui_ats
        aposentadoria = liquido + reinclui_apos
        aposentadoria_especial = liquido + reinclui_esp
    else:
        adicional_ats = 0
        aposentadoria = 0
        aposentadoria_especial = 0

    periodo_inicio, periodo_fim = _amplitude(periodos)
    totais = {
        **base,
        "soma_deducoes": soma_ded,
        "soma_fm": soma_por_codigo.get("FM", 0),
        "soma_ls": soma_por_codigo.get("LS", 0),
        "adicional_ats": adicional_ats,
        "aposentadoria": aposentadoria,
        "aposentadoria_especial": aposentadoria_especial,
    }
    textos = {k: formatar_anos_meses_dias(v, estilo="curto") for k, v in totais.items()}

    situacoes_mem = []
    for s in cfg.situacoes:
        dias = soma_por_codigo.get(s.codigo, 0)
        if not dias and not s.permite_descricao:
            continue
        if not dias:
            continue
        situacoes_mem.append({
            "codigo": s.codigo,
            "nome": s.nome,
            "dias": dias,
            "desconta_liquido": s.efeitos.desconta_liquido,
            "conta_ats": s.efeitos.conta_ats,
            "conta_aposentadoria": s.efeitos.conta_aposentadoria,
            "conta_aposentadoria_especial": s.efeitos.conta_aposentadoria_especial,
            "fundamento": s.efeitos.fundamento or cfg.fundamentacao,
        })

    versao = versao_regra or "v2"
    memoria = {
        "versao_regra": versao,
        "regra_id": regra_id,
        "motor": "v2",
        "fundamentacao": cfg.fundamentacao,
        "observacoes_regra": [
            cfg.fundamentacao or "Regra configurável v2.",
            "Saldo líquido desconta apenas situações com desconta_liquido=Sim.",
            "ATS/Aposentadoria: líquido + reinclusões marcadas na matriz.",
        ],
        "situacoes": situacoes_mem,
        "cats_elegiveis": list(cfg.cats_elegiveis_ats_apos),
        "cat_atual": cat_atual,
        "cargo_atual": cargo_atual,
        "unidade_atual": unidade_atual,
        "data_referencia": ref.isoformat(),
    }
    return {
        "versao_regra": versao,
        "regra_id": regra_id,
        "motor": "v2",
        "data_referencia": ref.isoformat(),
        "periodos": periodos,
        "totais": totais,
        "textos": textos,
        "periodo_inicio": periodo_inicio,
        "periodo_fim": periodo_fim,
        "idade": idade_aproximada_anos(nascimento, hoje=ref),
        "idade_detalhada": idade_detalhada(nascimento, hoje=ref),
        "memoria": memoria,
        "labels_deducao": labels,
        "regra_snapshot": {
            "regra_id": regra_id,
            "versao_regra": versao,
            "motor": "v2",
            "configuracao": cfg.as_dict(),
        },
    }


def calcular_contagem(
    ficha: dict[str, Any],
    *,
    hoje: date | None = None,
    regra_snapshot: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Dispatcher de versão.
    - Sem snapshot / motor v1 → calcular_contagem_v1
    - Snapshot motor v2 → calcular_contagem_v2
    """
    snap = regra_snapshot or ficha.get("regra_snapshot") or {}
    motor = (snap.get("motor") or "").lower()
    if motor == "v2" and snap.get("configuracao"):
        return calcular_contagem_v2(
            ficha,
            snap["configuracao"],
            hoje=hoje,
            regra_id=snap.get("regra_id"),
            versao_regra=snap.get("versao_regra"),
        )
    return calcular_contagem_v1(ficha, hoje=hoje)
