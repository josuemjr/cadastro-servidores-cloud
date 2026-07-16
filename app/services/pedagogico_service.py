"""Serviço pedagógico — turmas, disciplinas e atribuições (PostgreSQL)."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import delete, select

from app.core.config import get_settings
from app.core.ttl_cache import TtlCache
from app.db.models import PedagogicoAtribuicao, PedagogicoDisciplina, PedagogicoTurma
from app.db.session import session_scope

_PED_CACHE = TtlCache(300.0)

DISCIPLINAS_PADRAO = [
    "Classe",
    "Educação Física",
    "Arte",
    "Língua Inglesa",
    "Sala de Recurso: DI",
    "Sala de Recurso: TEA",
]

TURNOS_OPCOES = [
    "Manhã",
    "Tarde",
    "Noite",
    "Matutino",
    "Integral",
    "Vespertino",
]

ORDEM_TURNOS = {t: i for i, t in enumerate(TURNOS_OPCOES)}
ORDEM_TIPO_SR = {"DI": 0, "TEA": 1, "": 2}


class PedagogicoService:
    """Gerencia dados pedagógicos no PostgreSQL."""

    def __init__(self, *, seed: bool = False):
        self.settings = get_settings()
        self._seeded = False
        if seed:
            self.ensure_seed()

    def ensure_seed(self) -> None:
        if self._seeded:
            return
        with session_scope() as session:
            count = session.scalar(select(PedagogicoDisciplina.nome).limit(1))
            if count is None:
                for nome in DISCIPLINAS_PADRAO:
                    session.add(PedagogicoDisciplina(nome=nome, ativo=True, padrao=True))
        self._seeded = True

    def invalidar_cache(self) -> None:
        _PED_CACHE.clear()
        try:
            from app.services.lista_service import get_lista_service

            get_lista_service().invalidar_cache_formulario()
        except Exception:
            pass

    def _load_turmas(self) -> list[dict]:
        self.ensure_seed()
        cached = _PED_CACHE.get("turmas")
        if cached is not None:
            return cached
        with session_scope() as session:
            rows = session.scalars(
                select(PedagogicoTurma)
                .where(PedagogicoTurma.ativo.is_(True))
                .order_by(PedagogicoTurma.id)
            ).all()
            return _PED_CACHE.set("turmas", [r.to_dict() for r in rows])

    def _load_disciplinas(self) -> list[dict]:
        """Lista ativa com metadados: [{nome, padrao}, ...]."""
        self.ensure_seed()
        cached = _PED_CACHE.get("disciplinas")
        if cached is not None:
            return cached
        with session_scope() as session:
            rows = session.scalars(
                select(PedagogicoDisciplina).where(PedagogicoDisciplina.ativo.is_(True))
            ).all()
            dados = [
                {"nome": r.nome, "padrao": bool(getattr(r, "padrao", False))}
                for r in rows
            ]
            return _PED_CACHE.set("disciplinas", dados)

    @staticmethod
    def _nomes_disciplinas(regs: list[dict]) -> set[str]:
        return {str(r.get("nome") or "") for r in regs}

    def _load_atribuicoes(self) -> list[dict]:
        self.ensure_seed()
        cached = _PED_CACHE.get("atribuicoes")
        if cached is not None:
            return cached
        with session_scope() as session:
            rows = session.scalars(
                select(PedagogicoAtribuicao)
                .where(PedagogicoAtribuicao.ativo.is_(True))
                .order_by(PedagogicoAtribuicao.id)
            ).all()
            return _PED_CACHE.set("atribuicoes", [r.to_dict() for r in rows])

    def _next_id(self, prefix: str, items: list[dict], pattern: str) -> str:
        max_num = 0
        for item in items:
            m = re.search(pattern, item.get("id", ""))
            if m:
                max_num = max(max_num, int(m.group(1)))
        return f"{prefix}-{max_num + 1:04d}"

    def _find_turma(self, turmas: list[dict], turma_ref: str) -> dict | None:
        for t in turmas:
            if t["id"] == turma_ref:
                return t
        return None

    def _resolver_turma_ref(self, turmas: list[dict], turma_ref: str) -> dict:
        turma_ref = turma_ref.strip()
        by_id = {t["id"]: t for t in turmas}
        if turma_ref in by_id:
            return by_id[turma_ref]
        matches = [t for t in turmas if t["nome"].lower() == turma_ref.lower()]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise ValueError(
                f"Turma '{turma_ref}' existe em mais de um turno. Selecione a turma na lista."
            )
        raise ValueError(f"Turma '{turma_ref}' não cadastrada")

    def _find_turma_by_nome_turno(self, turmas: list[dict], nome: str, turno: str = "") -> dict | None:
        nome = nome.strip()
        turno = turno.strip()
        for t in turmas:
            if t["nome"].lower() != nome.lower():
                continue
            if not turno or t.get("turno", "").lower() == turno.lower():
                return t
        return None

    @staticmethod
    def _turma_par_existe(turmas: list[dict], nome: str, turno: str, excluir_id: str | None = None) -> bool:
        nome_l = nome.lower()
        turno_l = turno.lower()
        for t in turmas:
            if excluir_id and t["id"] == excluir_id:
                continue
            if t["nome"].lower() == nome_l and t.get("turno", "").lower() == turno_l:
                return True
        return False

    @staticmethod
    def _parse_turma_sr(nome: str) -> tuple[str, str] | None:
        m = re.match(
            r"^SR(?:-AEE)?\s*[/\\-]\s*([A-Za-z])\s*[-–]\s*(DI|TEA)\s*$",
            nome.strip(),
            re.IGNORECASE,
        )
        if m:
            return m.group(1).upper(), m.group(2).upper()
        m2 = re.match(
            r"^SR\s*[/\\]\s*([A-Za-z]+)\s*[-–]?\s*(DI|TEA)?\s*$",
            nome.strip(),
            re.IGNORECASE,
        )
        if m2:
            return m2.group(1).upper(), (m2.group(2) or "").upper()
        return None

    @staticmethod
    def _chave_ordenacao_turma(turma: dict) -> tuple:
        nome = (turma.get("nome") or "").strip()
        turno = (turma.get("turno") or "").strip()
        turno_ord = ORDEM_TURNOS.get(turno, 99)

        m = re.match(r"^(\d+)\s*[º°o]?\s*([A-Za-z])?", nome, re.IGNORECASE)
        if m:
            serie = int(m.group(1))
            letra = (m.group(2) or "").upper()
            return (0, serie, letra, turno_ord, nome)

        sr = PedagogicoService._parse_turma_sr(nome)
        if sr:
            letra_sr, tipo_sr = sr
            tipo_ord = ORDEM_TIPO_SR.get(tipo_sr, 9)
            return (1, letra_sr, tipo_ord, turno_ord, nome)

        if nome.upper().startswith("SR"):
            return (1, nome.upper(), 9, turno_ord, nome)

        return (2, nome.upper(), turno_ord, nome)

    def _ordenar_turmas(self, turmas: list[dict]) -> list[dict]:
        return sorted(turmas, key=self._chave_ordenacao_turma)

    @staticmethod
    def _label_turma(turma: dict) -> str:
        nome = turma.get("nome", "")
        turno = turma.get("turno", "")
        return f"{nome} ({turno})" if turno else nome

    def _enriquecer_atribuicao(self, atrib: dict, turmas_by_id: dict[str, dict]) -> dict:
        turma = turmas_by_id.get(atrib.get("turma_id", ""), {})
        if not turma and atrib.get("turma"):
            for t in turmas_by_id.values():
                if t.get("nome") == atrib.get("turma"):
                    turma = t
                    break
        return {
            **atrib,
            "turma_id": turma.get("id", atrib.get("turma_id", "")),
            "turma": turma.get("nome", atrib.get("turma", "")),
            "turno": turma.get("turno", ""),
            "turma_label": self._label_turma(turma) if turma else atrib.get("turma", ""),
        }

    # ── Turmas ───────────────────────────────────────────────────────────

    def get_turmas_registros(self) -> list[dict]:
        return self._ordenar_turmas(self._load_turmas())

    def get_turmas_nomes(self) -> list[str]:
        return [t["nome"] for t in self.get_turmas_registros()]

    def get_turma(self, turma_ref: str) -> dict | None:
        turmas = self._load_turmas()
        if turma_ref.startswith("TUR-"):
            return self._find_turma(turmas, turma_ref)
        try:
            return self._resolver_turma_ref(turmas, turma_ref)
        except ValueError:
            return None

    def get_turnos(self) -> list[str]:
        return list(TURNOS_OPCOES)

    def add_turma(self, nome: str, turno: str = "") -> dict:
        nome = nome.strip()
        turno = turno.strip()
        if not nome:
            raise ValueError("Nome da turma é obrigatório")
        turmas = self._load_turmas()
        if self._turma_par_existe(turmas, nome, turno):
            label = f"{nome} ({turno})" if turno else nome
            raise ValueError(f"Turma '{label}' já cadastrada")
        # Reativa turma soft-deleted com mesmo id? cria nova
        with session_scope() as session:
            inativa = session.scalars(
                select(PedagogicoTurma).where(
                    PedagogicoTurma.nome == nome,
                    PedagogicoTurma.turno == turno,
                    PedagogicoTurma.ativo.is_(False),
                )
            ).first()
            if inativa is not None:
                inativa.ativo = True
                registro = {"id": inativa.id, "nome": inativa.nome, "turno": inativa.turno}
            else:
                registro = {
                    "id": self._next_id("TUR", turmas + self._turmas_inativas(session), r"TUR-(\d+)"),
                    "nome": nome,
                    "turno": turno,
                }
                session.add(PedagogicoTurma(**{**registro, "ativo": True}))
        self.invalidar_cache()
        return registro

    @staticmethod
    def _turmas_inativas(session) -> list[dict]:
        rows = session.scalars(select(PedagogicoTurma).where(PedagogicoTurma.ativo.is_(False))).all()
        return [r.to_dict() for r in rows]

    def atualizar_turma(self, turma_id: str, nome: str | None = None, turno: str | None = None) -> dict:
        turmas = self._load_turmas()
        reg = next((t for t in turmas if t["id"] == turma_id), None)
        if not reg:
            raise ValueError("Turma não encontrada")
        nome_antigo = reg["nome"]
        nome_final = nome.strip() if nome is not None else reg["nome"]
        turno_final = turno.strip() if turno is not None else reg.get("turno", "")
        if not nome_final:
            raise ValueError("Nome da turma é obrigatório")
        if self._turma_par_existe(turmas, nome_final, turno_final, excluir_id=turma_id):
            label = f"{nome_final} ({turno_final})" if turno_final else nome_final
            raise ValueError(f"Turma '{label}' já cadastrada")
        with session_scope() as session:
            row = session.get(PedagogicoTurma, turma_id)
            if row is None or not row.ativo:
                raise ValueError("Turma não encontrada")
            row.nome = nome_final
            row.turno = turno_final
            atribs = session.scalars(
                select(PedagogicoAtribuicao).where(PedagogicoAtribuicao.turma_id == turma_id)
            ).all()
            for a in atribs:
                a.turma = nome_final
            if nome_antigo != nome_final:
                from app.db.models import ServidorRow
                from sqlalchemy import update

                session.execute(
                    update(ServidorRow)
                    .where(ServidorRow.turma == nome_antigo)
                    .values(turma=nome_final)
                )
        self.invalidar_cache()
        try:
            from app.services.servidor_service import get_servidor_service

            get_servidor_service().invalidar_cache()
        except Exception:
            pass
        return {"id": turma_id, "nome": nome_final, "turno": turno_final}

    def remove_turma(self, turma_id: str) -> bool:
        with session_scope() as session:
            row = session.get(PedagogicoTurma, turma_id)
            if row is None or not row.ativo:
                return False
            row.ativo = False
            atribs = session.scalars(
                select(PedagogicoAtribuicao).where(PedagogicoAtribuicao.turma_id == turma_id)
            ).all()
            for a in atribs:
                a.ativo = False
        self.invalidar_cache()
        return True

    def restaurar_turma(self, turma_id: str) -> bool:
        with session_scope() as session:
            row = session.get(PedagogicoTurma, turma_id)
            if row is None or row.ativo:
                return False
            row.ativo = True
        self.invalidar_cache()
        return True

    # ── Disciplinas ────────────────────────────────────────────────────

    def get_disciplinas_registros(self) -> list[dict]:
        """Disciplinas ativas ordenadas: Padrão primeiro, depois alfabética."""
        regs = self._load_disciplinas()
        return sorted(
            regs,
            key=lambda d: (0 if d.get("padrao") else 1, (d.get("nome") or "").casefold()),
        )

    def get_disciplinas(self) -> list[str]:
        return [d["nome"] for d in self.get_disciplinas_registros()]

    def add_disciplina(self, disciplina: str, *, padrao: bool = False) -> list[str]:
        disciplina = disciplina.strip()
        if not disciplina:
            raise ValueError("Nome da disciplina é obrigatório")
        with session_scope() as session:
            row = session.get(PedagogicoDisciplina, disciplina)
            if row is not None and row.ativo:
                raise ValueError(f"Disciplina '{disciplina}' já cadastrada")
            if row is not None:
                row.ativo = True
                row.padrao = bool(padrao)
            else:
                session.add(
                    PedagogicoDisciplina(nome=disciplina, ativo=True, padrao=bool(padrao))
                )
        self.invalidar_cache()
        return self.get_disciplinas()

    def atualizar_disciplina(
        self,
        nome_antigo: str,
        nome_novo: str,
        *,
        padrao: bool | None = None,
    ) -> list[str]:
        nome_antigo = nome_antigo.strip()
        nome_novo = nome_novo.strip()
        if not nome_novo:
            raise ValueError("Nome da disciplina é obrigatório")
        with session_scope() as session:
            row = session.get(PedagogicoDisciplina, nome_antigo)
            if row is None or not row.ativo:
                raise ValueError("Disciplina não encontrada")
            flag = bool(row.padrao) if padrao is None else bool(padrao)
            if nome_antigo != nome_novo:
                existente = session.get(PedagogicoDisciplina, nome_novo)
                if existente is not None and existente.ativo:
                    raise ValueError(f"Disciplina '{nome_novo}' já cadastrada")
                if existente is not None and not existente.ativo:
                    session.delete(existente)
                    session.flush()
                session.delete(row)
                session.flush()
                session.add(
                    PedagogicoDisciplina(nome=nome_novo, ativo=True, padrao=flag)
                )
                atribs = session.scalars(
                    select(PedagogicoAtribuicao).where(PedagogicoAtribuicao.disciplina == nome_antigo)
                ).all()
                for a in atribs:
                    a.disciplina = nome_novo
                from app.db.models import ServidorRow
                from sqlalchemy import update

                session.execute(
                    update(ServidorRow)
                    .where(ServidorRow.disciplina == nome_antigo)
                    .values(disciplina=nome_novo)
                )
            else:
                row.padrao = flag
        self.invalidar_cache()
        try:
            from app.services.servidor_service import get_servidor_service

            get_servidor_service().invalidar_cache()
        except Exception:
            pass
        return self.get_disciplinas()

    def remove_disciplina(self, disciplina: str) -> list[str]:
        disciplina = disciplina.strip()
        with session_scope() as session:
            row = session.get(PedagogicoDisciplina, disciplina)
            if row is None or not row.ativo:
                raise ValueError("Disciplina não encontrada")
            row.ativo = False
            atribs = session.scalars(
                select(PedagogicoAtribuicao).where(PedagogicoAtribuicao.disciplina == disciplina)
            ).all()
            for a in atribs:
                a.ativo = False
        self.invalidar_cache()
        return self.get_disciplinas()

    def restaurar_disciplina(self, disciplina: str) -> list[str]:
        disciplina = disciplina.strip()
        with session_scope() as session:
            row = session.get(PedagogicoDisciplina, disciplina)
            if row is None or row.ativo:
                raise ValueError("Disciplina não encontrada ou já ativa")
            row.ativo = True
        self.invalidar_cache()
        return self.get_disciplinas()

    def is_disciplina_padrao(self, disciplina: str) -> bool:
        for item in self._load_disciplinas():
            if item.get("nome") == disciplina:
                return bool(item.get("padrao"))
        return False

    # ── Atribuições ────────────────────────────────────────────────────

    def get_atribuicoes(self) -> list[dict]:
        turmas = self._load_turmas()
        turmas_by_id = {t["id"]: t for t in turmas}
        atribs = sorted(
            self._load_atribuicoes(),
            key=lambda a: (
                self._chave_ordenacao_turma(
                    turmas_by_id.get(a.get("turma_id", ""), {"nome": a.get("turma", ""), "turno": ""})
                ),
                a.get("disciplina", ""),
                a.get("professor", ""),
            ),
        )
        return [self._enriquecer_atribuicao(a, turmas_by_id) for a in atribs]

    def get_atribuicao(self, atribuicao_id: str) -> dict | None:
        for a in self.get_atribuicoes():
            if a.get("id") == atribuicao_id:
                return a
        return None

    def criar_atribuicao(
        self,
        turma: str,
        disciplina: str,
        id_servidor: str,
        professor: str,
    ) -> dict:
        turmas = self._load_turmas()
        nomes_disc = self._nomes_disciplinas(self._load_disciplinas())
        atribs = self._load_atribuicoes()
        turma, disciplina = turma.strip(), disciplina.strip()
        professor = professor.strip().upper()

        turma_obj = self._resolver_turma_ref(turmas, turma)
        if disciplina not in nomes_disc:
            raise ValueError(f"Disciplina '{disciplina}' não cadastrada")

        for a in atribs:
            if (
                a.get("turma_id") == turma_obj["id"]
                and a.get("disciplina") == disciplina
                and a.get("id_servidor") == id_servidor
            ):
                raise ValueError("Esta atribuição já existe")

        registro = {
            "id": self._next_id("PED", atribs, r"PED-(\d+)"),
            "turma_id": turma_obj["id"],
            "turma": turma_obj["nome"],
            "disciplina": disciplina,
            "id_servidor": id_servidor,
            "professor": professor,
        }
        with session_scope() as session:
            session.add(PedagogicoAtribuicao(**registro))
        self.invalidar_cache()
        turmas_by_id = {t["id"]: t for t in turmas}
        return self._enriquecer_atribuicao(registro, turmas_by_id)

    def atualizar_atribuicao(
        self,
        atribuicao_id: str,
        turma: str | None = None,
        disciplina: str | None = None,
        id_servidor: str | None = None,
        professor: str | None = None,
    ) -> dict:
        turmas = self._load_turmas()
        nomes_disc = self._nomes_disciplinas(self._load_disciplinas())
        with session_scope() as session:
            row = session.get(PedagogicoAtribuicao, atribuicao_id)
            if row is None:
                raise ValueError("Atribuição não encontrada")
            reg = row.to_dict()
            if turma is not None:
                turma_obj = self._resolver_turma_ref(turmas, turma.strip())
                reg["turma_id"] = turma_obj["id"]
                reg["turma"] = turma_obj["nome"]
            if disciplina is not None:
                disciplina = disciplina.strip()
                if disciplina not in nomes_disc:
                    raise ValueError(f"Disciplina '{disciplina}' não cadastrada")
                reg["disciplina"] = disciplina
            if id_servidor is not None:
                reg["id_servidor"] = id_servidor
            if professor is not None:
                reg["professor"] = professor.strip().upper()

            outros = session.scalars(
                select(PedagogicoAtribuicao).where(PedagogicoAtribuicao.id != atribuicao_id)
            ).all()
            for a in outros:
                if (
                    a.turma_id == reg.get("turma_id")
                    and a.disciplina == reg["disciplina"]
                    and a.id_servidor == reg["id_servidor"]
                ):
                    raise ValueError("Já existe outra atribuição igual")

            row.turma_id = reg.get("turma_id")
            row.turma = reg.get("turma")
            row.disciplina = reg.get("disciplina")
            row.id_servidor = reg.get("id_servidor")
            row.professor = reg.get("professor")
        self.invalidar_cache()
        turmas_by_id = {t["id"]: t for t in turmas}
        return self._enriquecer_atribuicao(reg, turmas_by_id)

    def excluir_atribuicao(self, atribuicao_id: str) -> bool:
        with session_scope() as session:
            row = session.get(PedagogicoAtribuicao, atribuicao_id)
            if row is None or not row.ativo:
                return False
            row.ativo = False
        self.invalidar_cache()
        return True

    def restaurar_atribuicao(self, atribuicao_id: str) -> bool:
        with session_scope() as session:
            row = session.get(PedagogicoAtribuicao, atribuicao_id)
            if row is None or row.ativo:
                return False
            row.ativo = True
        self.invalidar_cache()
        return True

    # ── Matriz e consultas ─────────────────────────────────────────────

    def montar_matriz(self) -> dict[str, Any]:
        turmas_reg = self.get_turmas_registros()
        disciplinas = self.get_disciplinas()
        atribuicoes = self.get_atribuicoes()
        matriz: dict[str, dict[str, str]] = {}
        celulas: dict[str, dict[str, list[dict]]] = {}

        for t in turmas_reg:
            tid = t["id"]
            matriz[tid] = {}
            celulas[tid] = {}
            for d in disciplinas:
                profs = [
                    a for a in atribuicoes
                    if a.get("turma_id") == tid and a.get("disciplina") == d
                ]
                celulas[tid][d] = profs
                nomes = [p.get("professor", "") for p in profs if p.get("professor")]
                matriz[tid][d] = nomes

        return {
            "turmas_registros": turmas_reg,
            "turmas": [t["nome"] for t in turmas_reg],
            "disciplinas": disciplinas,
            "atribuicoes": atribuicoes,
            "por_turma": self.professores_por_turma(turmas_reg, atribuicoes),
            "matriz": matriz,
            "celulas": celulas,
        }

    def professores_por_turma(
        self,
        turmas: list[dict] | None = None,
        atribuicoes: list[dict] | None = None,
    ) -> list[dict]:
        turmas = turmas if turmas is not None else self.get_turmas_registros()
        atribuicoes = atribuicoes if atribuicoes is not None else self.get_atribuicoes()
        resultado = []
        for turma in turmas:
            itens = [a for a in atribuicoes if a.get("turma_id") == turma["id"]]
            resultado.append({
                "id": turma["id"],
                "turma": turma["nome"],
                "turno": turma.get("turno", ""),
                "turma_label": self._label_turma(turma),
                "atribuicoes": sorted(itens, key=lambda x: x.get("disciplina", "")),
                "total": len(itens),
            })
        return resultado

    def dados_matriz_pdf(self) -> dict[str, Any]:
        return self.montar_matriz()

    def importar_do_excel(self, excel_service) -> int:
        importados = 0
        for srv in excel_service.get_all(apenas_ativos=True):
            if not srv.is_docente or not srv.turma or not srv.disciplina:
                continue
            turmas = self._load_turmas()
            turma_obj = self._find_turma_by_nome_turno(turmas, srv.turma, srv.turno or "")
            if not turma_obj:
                turma_obj = self.add_turma(srv.turma, turno=srv.turno or "")
            if srv.disciplina not in self.get_disciplinas():
                self.add_disciplina(srv.disciplina)
            try:
                self.criar_atribuicao(
                    turma=turma_obj["id"],
                    disciplina=srv.disciplina,
                    id_servidor=srv.id_servidor or "",
                    professor=srv.nome,
                )
                importados += 1
            except ValueError:
                continue
        return importados
