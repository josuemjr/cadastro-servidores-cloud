"""Serviço de listas de seleção — persistência PostgreSQL."""

from __future__ import annotations

import re
import unicodedata
from typing import TYPE_CHECKING, Any

from sqlalchemy import delete, func, select

from app.core.config import get_settings
from app.core.constants import LISTAS_GERENCIADAS, SHEET_LISTA
from app.core.ttl_cache import TtlCache
from app.db.models import ListaItem
from app.db.session import session_scope

if TYPE_CHECKING:
    from app.services.excel_service import ExcelService
    from app.services.pedagogico_service import PedagogicoService
    from app.services.servidor_service import ServidorService

_LISTA_CACHE = TtlCache(300.0)
# Formulário completo e cargos (módulos PF/VF) — TTL mais curto, invalidados em escrita
_LISTA_FORM_CACHE = TtlCache(120.0)

# Lista gerenciada → colunas em servidores a atualizar no rename (cascade)
CASCADE_LISTA_COLUNAS: dict[str, list[str]] = {
    "perfil": ["perfil"],
    "sexo": ["sexo"],
    "raca_cor": ["raca_cor"],
    "deficiencia_tipo": ["deficiencia_tipo"],
    "escolaridade_grau": ["escolaridade_grau"],
    "escolaridade_situacao": ["escolaridade_situacao"],
    "quadro": ["quadro"],
    "cargo": ["cargo_funcao"],
    "cat": ["cat"],
    "tipo": ["tipo"],
    "jornada": ["jornada"],
    "tipo_atribuicao": ["tipo_atribuicao"],
    "turno": ["turno"],
    "parentesco": ["parentesco", "parentesco2"],
    "sim_nao": ["deficiencia", "deficiencia_multipla", "acumulacao", "afastamento"],
}

CASCADE_DEFICIENCIA_DETALHE = {
    "deficiencia_auditiva": "Auditiva",
    "deficiencia_fisica": "Física",
    "deficiencia_visual": "Visual",
}


def header_para_chave(header: str) -> str | None:
    """Converte cabeçalho da aba Lista do Excel para chave canônica."""
    raw = header.strip().lower().replace(" ", "_").replace("/", "_")
    raw = "".join(
        c for c in unicodedata.normalize("NFD", raw)
        if unicodedata.category(c) != "Mn"
    )
    aliases = {
        "cargo_funcao": "cargo",
        "cat.": "cat",
        "categoria": "cat",
        "tipo_de_atribuicao": "tipo_atribuicao",
        "raca_cor": "raca_cor",
        "raca/cor": "raca_cor",
        "tipo_deficiencia": "deficiencia_tipo",
        "def._auditiva": "deficiencia_auditiva",
        "def._fisica": "deficiencia_fisica",
        "def._visual": "deficiencia_visual",
        "escolaridade_grau": "escolaridade_grau",
        "escolaridade_situacao": "escolaridade_situacao",
        "disciplina": None,
        "turma": None,
    }
    if raw in aliases:
        return aliases[raw]
    if raw in LISTAS_GERENCIADAS:
        return raw
    return None


class ListaService:
    """Gerencia listas suspensas do cadastro no PostgreSQL."""

    def __init__(self):
        self.settings = get_settings()

    def invalidar_cache(self) -> None:
        _LISTA_CACHE.clear()
        _LISTA_FORM_CACHE.clear()

    def invalidar_cache_formulario(self) -> None:
        """Invalida só o cache montado para formulários (cargos/pedagógico)."""
        _LISTA_FORM_CACHE.clear()

    def _load_map(self) -> dict[str, list[str]]:
        cached = _LISTA_CACHE.get("map")
        if cached is not None:
            return cached
        data = {chave: [] for chave in LISTAS_GERENCIADAS}
        with session_scope() as session:
            rows = session.scalars(
                select(ListaItem).order_by(ListaItem.chave, ListaItem.ordem, ListaItem.id)
            ).all()
            for row in rows:
                if row.chave in data:
                    data[row.chave].append(row.valor)
        return _LISTA_CACHE.set("map", data)

    def get_all(self) -> dict[str, list[str]]:
        return self._load_map()

    def get_lista(self, chave: str) -> list[str]:
        if chave not in LISTAS_GERENCIADAS:
            raise ValueError(f"Lista inválida: {chave}")
        return list(self._load_map().get(chave, []))

    def _normalizar_valor(self, valor: str) -> str:
        return re.sub(r"\s+", " ", valor.strip())

    def incluir(self, chave: str, valor: str) -> None:
        if chave not in LISTAS_GERENCIADAS:
            raise ValueError(f"Lista inválida: {chave}")
        valor = self._normalizar_valor(valor)
        if not valor:
            raise ValueError("Valor não pode ser vazio")
        with session_scope() as session:
            existentes = session.scalars(
                select(ListaItem).where(ListaItem.chave == chave)
            ).all()
            if any(v.valor.lower() == valor.lower() for v in existentes):
                raise ValueError("Valor já cadastrado nesta lista")
            max_ordem = session.scalar(
                select(func.coalesce(func.max(ListaItem.ordem), -1)).where(ListaItem.chave == chave)
            )
            session.add(ListaItem(chave=chave, valor=valor, ordem=int(max_ordem) + 1))
        self.invalidar_cache()

    def alterar(self, chave: str, valor_antigo: str, valor_novo: str) -> None:
        if chave not in LISTAS_GERENCIADAS:
            raise ValueError(f"Lista inválida: {chave}")
        valor_antigo = self._normalizar_valor(valor_antigo)
        valor_novo = self._normalizar_valor(valor_novo)
        if not valor_novo:
            raise ValueError("Valor não pode ser vazio")
        with session_scope() as session:
            itens = session.scalars(
                select(ListaItem).where(ListaItem.chave == chave).order_by(ListaItem.ordem, ListaItem.id)
            ).all()
            alvo = next((v for v in itens if v.valor == valor_antigo), None)
            if alvo is None:
                raise ValueError("Valor não encontrado")
            if any(v.valor.lower() == valor_novo.lower() and v.id != alvo.id for v in itens):
                raise ValueError("Valor já cadastrado nesta lista")
            alvo.valor = valor_novo
            self._cascade_rename_servidores(session, chave, valor_antigo, valor_novo)
        self.invalidar_cache()
        try:
            from app.services.servidor_service import get_servidor_service

            get_servidor_service().invalidar_cache()
        except Exception:
            pass

    @staticmethod
    def _cascade_rename_servidores(session, chave: str, antigo: str, novo: str) -> None:
        from sqlalchemy import update

        from app.db.models import ServidorRow

        if chave in CASCADE_DEFICIENCIA_DETALHE:
            tipo = CASCADE_DEFICIENCIA_DETALHE[chave]
            session.execute(
                update(ServidorRow)
                .where(
                    ServidorRow.deficiencia_tipo == tipo,
                    ServidorRow.deficiencia_detalhe == antigo,
                )
                .values(deficiencia_detalhe=novo)
            )
            return
        for col in CASCADE_LISTA_COLUNAS.get(chave, []):
            column = ServidorRow.__table__.c[col]
            session.execute(
                update(ServidorRow).where(column == antigo).values({col: novo})
            )

    def excluir(self, chave: str, valor: str) -> None:
        if chave not in LISTAS_GERENCIADAS:
            raise ValueError(f"Lista inválida: {chave}")
        valor = self._normalizar_valor(valor)
        with session_scope() as session:
            item = session.scalars(
                select(ListaItem).where(ListaItem.chave == chave, ListaItem.valor == valor)
            ).first()
            if item is None:
                raise ValueError("Valor não encontrado")
            session.delete(item)
        self.invalidar_cache()

    def importar_do_excel(self, excel_service: "ExcelService") -> int:
        """Importa listas da aba Lista do Excel para o banco."""
        wb = excel_service._load_workbook(data_only=True)
        ws = wb[SHEET_LISTA]
        importadas: dict[str, list[str]] = {chave: [] for chave in LISTAS_GERENCIADAS}
        headers = {
            ws.cell(1, c).value: c
            for c in range(1, ws.max_column + 1)
            if ws.cell(1, c).value
        }
        for header, col in headers.items():
            chave = header_para_chave(str(header))
            if not chave:
                continue
            valores: list[str] = []
            for row in range(2, ws.max_row + 1):
                v = ws.cell(row, col).value
                if v and str(v).strip():
                    valores.append(self._normalizar_valor(str(v)))
            importadas[chave] = valores
        wb.close()
        with session_scope() as session:
            session.execute(delete(ListaItem))
            for chave, valores in importadas.items():
                for ordem, valor in enumerate(valores):
                    session.add(ListaItem(chave=chave, valor=valor, ordem=ordem))
        self.invalidar_cache()
        return sum(len(v) for v in importadas.values())

    @staticmethod
    def _cargos_distintos_servidores() -> list[str]:
        from sqlalchemy import select

        from app.db.models import ServidorRow
        from app.db.session import session_scope

        with session_scope() as session:
            return list(
                session.scalars(
                    select(ServidorRow.cargo_funcao)
                    .where(
                        ServidorRow.cargo_funcao.is_not(None),
                        ServidorRow.cargo_funcao != "",
                    )
                    .distinct()
                ).all()
            )

    def montar_listas_cargo(self) -> dict[str, list[str]]:
        """
        Lista leve só com cargos — usada por Prontuário/Vantagens.
        Evita carregar Pedagógico (disciplinas/turmas) desnecessariamente.
        """
        cached = _LISTA_FORM_CACHE.get("cargo")
        if cached is not None:
            return {"cargo": list(cached)}

        cargo_lista = list(self.get_all().get("cargo", []))
        for cargo in self._cargos_distintos_servidores():
            if cargo and cargo not in cargo_lista:
                cargo_lista.append(cargo)
        _LISTA_FORM_CACHE.set("cargo", cargo_lista)
        return {"cargo": list(cargo_lista)}

    def montar_listas_formulario(
        self,
        servidor_service: "ServidorService | None" = None,
        pedagogico_service: "PedagogicoService | None" = None,
        excel_service: "ExcelService | None" = None,
    ) -> dict[str, list[str]]:
        """Monta dict de listas para formulários e relatórios (com cache TTL)."""
        cached = _LISTA_FORM_CACHE.get("formulario")
        if cached is not None:
            # cópia rasa para o caller não corromper o cache
            return {
                k: (list(v) if isinstance(v, list) else v)
                for k, v in cached.items()
            }

        from app.services.pedagogico_service import PedagogicoService

        # Cópia do mapa gerenciado — nunca mutar o objeto do _LISTA_CACHE
        listas: dict[str, Any] = {k: list(v) for k, v in self.get_all().items()}
        ped = pedagogico_service or PedagogicoService()
        listas["disciplina"] = list(ped.get_disciplinas())
        turmas_reg = ped.get_turmas_registros()
        listas["turma"] = [t["nome"] for t in turmas_reg]
        listas["turma_opcoes"] = [
            {
                "value": t["nome"],
                "label": f"{t['nome']} ({t['turno']})" if t.get("turno") else t["nome"],
                "turno": t.get("turno") or "",
            }
            for t in turmas_reg
        ]
        turnos_ped = list(ped.get_turnos())
        turnos_lista = list(listas.get("turno") or [])
        for t in turnos_ped:
            if t not in turnos_lista:
                turnos_lista.append(t)
        listas["turno"] = turnos_lista

        cargo_lista = list(listas.get("cargo", []))
        for cargo in self._cargos_distintos_servidores():
            if cargo and cargo not in cargo_lista:
                cargo_lista.append(cargo)
        listas["cargo"] = cargo_lista

        _LISTA_FORM_CACHE.set("formulario", listas)
        return {
            k: (list(v) if isinstance(v, list) else v)
            for k, v in listas.items()
        }


_lista_service: ListaService | None = None


def get_lista_service() -> ListaService:
    global _lista_service
    if _lista_service is None:
        _lista_service = ListaService()
    return _lista_service
