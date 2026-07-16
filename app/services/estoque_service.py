"""Serviço de Controle de Estoque escolar — PostgreSQL."""

from __future__ import annotations

import re
from datetime import datetime

from app.core.timeutil import now_utc
from typing import Any

from sqlalchemy import func, or_, select

from app.core.config import Settings, get_settings
from app.core.dates import parse_date
from app.db.models import (
    EstoqueCategoria,
    EstoqueFornecedor,
    EstoqueMovimento,
    ProdutoEstoque,
)
from app.db.session import session_scope
from app.schemas.estoque import CATEGORIAS_PADRAO, _parse_money

PAGE_SIZE_DEFAULT = 20
TIPOS_LABEL = {
    "consumo": "Consumo",
    "merenda": "Merenda",
    "permanente": "Permanente",
}


class EstoqueService:
    """CRUD de itens, categorias, fornecedores e movimentos."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self._seeded = False

    @staticmethod
    def _now() -> datetime:
        return now_utc()

    def _next_id(self, prefix: str, pattern: str, ids: list[str]) -> str:
        max_num = 0
        for item_id in ids:
            m = re.search(pattern, item_id or "")
            if m:
                max_num = max(max_num, int(m.group(1)))
        return f"{prefix}-{max_num + 1:04d}"

    def ensure_seed(self) -> None:
        if self._seeded:
            return
        with session_scope() as session:
            existentes = {
                (r.nome or "").strip().lower()
                for r in session.scalars(select(EstoqueCategoria)).all()
            }
            ids = list(session.scalars(select(EstoqueCategoria.id)).all())
            for nome in CATEGORIAS_PADRAO:
                if nome.lower() in existentes:
                    continue
                novo_id = self._next_id("CAT", r"CAT-(\d+)$", ids)
                ids.append(novo_id)
                session.add(EstoqueCategoria(id=novo_id, nome=nome, ativo=True))
                existentes.add(nome.lower())
        self._seeded = True

    # ── Categorias / fornecedores ─────────────────────────────────

    def listar_categorias(self, *, apenas_ativos: bool = True) -> list[dict[str, Any]]:
        self.ensure_seed()
        with session_scope() as session:
            stmt = select(EstoqueCategoria).order_by(EstoqueCategoria.nome)
            if apenas_ativos:
                stmt = stmt.where(EstoqueCategoria.ativo.is_(True))
            return [r.to_dict() for r in session.scalars(stmt).all()]

    def listar_fornecedores(self, *, apenas_ativos: bool = True) -> list[dict[str, Any]]:
        with session_scope() as session:
            stmt = select(EstoqueFornecedor).order_by(EstoqueFornecedor.nome)
            if apenas_ativos:
                stmt = stmt.where(EstoqueFornecedor.ativo.is_(True))
            return [r.to_dict() for r in session.scalars(stmt).all()]

    def criar_fornecedor(self, nome: str) -> dict[str, Any]:
        nome = (nome or "").strip()
        if not nome:
            raise ValueError("Nome do fornecedor é obrigatório")
        with session_scope() as session:
            existe = session.scalar(
                select(EstoqueFornecedor).where(
                    func.lower(EstoqueFornecedor.nome) == nome.lower()
                )
            )
            if existe is not None:
                raise ValueError("Fornecedor já cadastrado")
            ids = list(session.scalars(select(EstoqueFornecedor.id)).all())
            novo_id = self._next_id("FOR", r"FOR-(\d+)$", ids)
            row = EstoqueFornecedor(id=novo_id, nome=nome, ativo=True)
            session.add(row)
            session.flush()
            return row.to_dict()

    def _mapas_auxiliares(self, session) -> tuple[dict[str, str], dict[str, str]]:
        cats = {
            c.id: c.nome
            for c in session.scalars(select(EstoqueCategoria)).all()
        }
        fors = {
            f.id: f.nome
            for f in session.scalars(select(EstoqueFornecedor)).all()
        }
        return cats, fors

    def _enriquecer(self, data: dict[str, Any], cats: dict[str, str], fors: dict[str, str]) -> dict[str, Any]:
        out = dict(data)
        out["categoria_nome"] = cats.get(out.get("categoria_id") or "", "")
        out["fornecedor_nome"] = fors.get(out.get("fornecedor_id") or "", "")
        out["tipo_item_label"] = TIPOS_LABEL.get(out.get("tipo_item") or "", out.get("tipo_item") or "")
        return out

    # ── Produtos ──────────────────────────────────────────────────

    def _filtros_produto(
        self,
        stmt,
        *,
        apenas_ativos: bool,
        q: str,
        tipo_item: str,
        categoria_id: str,
        so_alerta: bool = False,
    ):
        if apenas_ativos:
            stmt = stmt.where(ProdutoEstoque.ativo.is_(True))
        if tipo_item.strip():
            stmt = stmt.where(ProdutoEstoque.tipo_item == tipo_item.strip().lower())
        if categoria_id.strip():
            stmt = stmt.where(ProdutoEstoque.categoria_id == categoria_id.strip())
        if q.strip():
            termo = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    ProdutoEstoque.nome.ilike(termo),
                    ProdutoEstoque.sku.ilike(termo),
                    ProdutoEstoque.codigo_barras.ilike(termo),
                    ProdutoEstoque.localizacao_fisica.ilike(termo),
                )
            )
        if so_alerta:
            alerta_min = ProdutoEstoque.quantidade_atual <= ProdutoEstoque.quantidade_minima
            alerta_max = (ProdutoEstoque.estoque_maximo > 0) & (
                ProdutoEstoque.quantidade_atual > ProdutoEstoque.estoque_maximo
            )
            stmt = stmt.where(or_(alerta_min, alerta_max))
        return stmt

    def contar(
        self,
        *,
        apenas_ativos: bool = True,
        q: str = "",
        so_alerta: bool = False,
        tipo_item: str = "",
        categoria_id: str = "",
    ) -> dict[str, int]:
        self.ensure_seed()
        with session_scope() as session:
            base = select(ProdutoEstoque)
            base = self._filtros_produto(
                base,
                apenas_ativos=apenas_ativos,
                q=q,
                tipo_item=tipo_item,
                categoria_id=categoria_id,
                so_alerta=so_alerta,
            )
            total = int(session.scalar(select(func.count()).select_from(base.subquery())) or 0)

            alerta_min = ProdutoEstoque.quantidade_atual <= ProdutoEstoque.quantidade_minima
            alerta_max = (ProdutoEstoque.estoque_maximo > 0) & (
                ProdutoEstoque.quantidade_atual > ProdutoEstoque.estoque_maximo
            )
            stmt_min = self._filtros_produto(
                select(ProdutoEstoque).where(alerta_min),
                apenas_ativos=apenas_ativos,
                q=q,
                tipo_item=tipo_item,
                categoria_id=categoria_id,
            )
            stmt_max = self._filtros_produto(
                select(ProdutoEstoque).where(alerta_max),
                apenas_ativos=apenas_ativos,
                q=q,
                tipo_item=tipo_item,
                categoria_id=categoria_id,
            )
            alertas = int(session.scalar(select(func.count()).select_from(stmt_min.subquery())) or 0)
            alertas_maximo = int(
                session.scalar(select(func.count()).select_from(stmt_max.subquery())) or 0
            )
        return {"total": total, "alertas": alertas, "alertas_maximo": alertas_maximo}

    def listar(
        self,
        *,
        q: str = "",
        page: int = 1,
        per_page: int = PAGE_SIZE_DEFAULT,
        apenas_ativos: bool = True,
        so_alerta: bool = False,
        tipo_item: str = "",
        categoria_id: str = "",
    ) -> dict[str, Any]:
        self.ensure_seed()
        page = max(1, int(page or 1))
        per_page = max(1, min(100, int(per_page or PAGE_SIZE_DEFAULT)))

        with session_scope() as session:
            cats, fors = self._mapas_auxiliares(session)
            base = select(ProdutoEstoque)
            base = self._filtros_produto(
                base,
                apenas_ativos=apenas_ativos,
                q=q,
                tipo_item=tipo_item,
                categoria_id=categoria_id,
                so_alerta=so_alerta,
            )
            total = int(session.scalar(select(func.count()).select_from(base.subquery())) or 0)
            pages = max(1, (total + per_page - 1) // per_page)
            if page > pages:
                page = pages
            offset = (page - 1) * per_page
            stmt = base.order_by(ProdutoEstoque.nome).offset(offset).limit(per_page)
            items = [
                self._enriquecer(r.to_dict(), cats, fors)
                for r in session.scalars(stmt).all()
            ]

            alerta_min = ProdutoEstoque.quantidade_atual <= ProdutoEstoque.quantidade_minima
            alerta_max = (ProdutoEstoque.estoque_maximo > 0) & (
                ProdutoEstoque.quantidade_atual > ProdutoEstoque.estoque_maximo
            )
            # Contagens de alerta respeitam filtros da lista (sem so_alerta)
            filt_min = self._filtros_produto(
                select(ProdutoEstoque).where(alerta_min),
                apenas_ativos=apenas_ativos,
                q=q,
                tipo_item=tipo_item,
                categoria_id=categoria_id,
            )
            filt_max = self._filtros_produto(
                select(ProdutoEstoque).where(alerta_max),
                apenas_ativos=apenas_ativos,
                q=q,
                tipo_item=tipo_item,
                categoria_id=categoria_id,
            )
            alertas = int(session.scalar(select(func.count()).select_from(filt_min.subquery())) or 0)
            alertas_maximo = int(
                session.scalar(select(func.count()).select_from(filt_max.subquery())) or 0
            )

        return {
            "items": items,
            "total": total,
            "page": page,
            "per_page": per_page,
            "pages": pages,
            "alertas": alertas,
            "alertas_maximo": alertas_maximo,
        }

    def get(self, produto_id: str) -> dict[str, Any] | None:
        self.ensure_seed()
        with session_scope() as session:
            row = session.get(ProdutoEstoque, produto_id)
            if row is None:
                return None
            cats, fors = self._mapas_auxiliares(session)
            return self._enriquecer(row.to_dict(), cats, fors)

    def _aplicar_campos(self, row: ProdutoEstoque, data: dict[str, Any], *, criar: bool) -> None:
        row.nome = str(data.get("nome") or row.nome).strip()
        row.sku = str(data.get("sku") or row.sku).strip().upper()
        row.codigo_barras = (str(data.get("codigo_barras") or "").strip() or None)
        row.descricao = (str(data.get("descricao") or "").strip() or None)
        row.categoria_id = (str(data.get("categoria_id") or "").strip() or None)
        row.tipo_item = (str(data.get("tipo_item") or "consumo").strip().lower())
        row.unidade_medida = (str(data.get("unidade_medida") or "Unidade").strip() or "Unidade")
        if criar:
            row.quantidade_atual = int(data.get("quantidade_atual") or 0)
        row.quantidade_minima = int(data.get("quantidade_minima") or 0)
        row.estoque_maximo = int(data.get("estoque_maximo") or 0)
        row.localizacao_fisica = (str(data.get("localizacao_fisica") or "").strip() or None)
        row.lote = (str(data.get("lote") or "").strip() or None)
        row.data_validade = parse_date(data.get("data_validade"))
        row.data_fabricacao = parse_date(data.get("data_fabricacao"))
        row.fornecedor_id = (str(data.get("fornecedor_id") or "").strip() or None)
        row.preco_custo = _parse_money(data.get("preco_custo"))
        row.preco_venda = _parse_money(data.get("preco_venda"))
        row.origem_recurso = (str(data.get("origem_recurso") or "").strip() or None)
        if row.quantidade_atual < 0:
            raise ValueError("Estoque não pode ficar negativo")
        if row.estoque_maximo > 0 and row.quantidade_minima > row.estoque_maximo:
            raise ValueError("Estoque mínimo não pode ser maior que o máximo")

    def create(self, data: dict[str, Any], *, usuario: str = "") -> dict[str, Any]:
        self.ensure_seed()
        nome = str(data.get("nome") or "").strip()
        sku = str(data.get("sku") or "").strip().upper()
        if not nome or not sku:
            raise ValueError("Nome e código interno são obrigatórios")

        with session_scope() as session:
            existente = session.scalar(
                select(ProdutoEstoque).where(func.lower(ProdutoEstoque.sku) == sku.lower())
            )
            if existente is not None:
                raise ValueError(f"Já existe item com código {sku}")

            ids = list(session.scalars(select(ProdutoEstoque.id)).all())
            novo_id = self._next_id("EST", r"EST-(\d+)$", ids)
            agora = self._now()
            row = ProdutoEstoque(
                id=novo_id,
                nome=nome,
                sku=sku,
                ativo=True,
                created_at=agora,
                updated_at=agora,
                usuario_cadastro=usuario or None,
            )
            self._aplicar_campos(row, data, criar=True)
            session.add(row)
            session.flush()
            cats, fors = self._mapas_auxiliares(session)
            return self._enriquecer(row.to_dict(), cats, fors)

    def update(self, produto_id: str, data: dict[str, Any], *, usuario: str = "") -> dict[str, Any]:
        self.ensure_seed()
        with session_scope() as session:
            row = session.get(ProdutoEstoque, produto_id)
            if row is None or not row.ativo:
                raise ValueError("Item não encontrado")

            sku = str(data.get("sku") or row.sku).strip().upper()
            outro = session.scalar(
                select(ProdutoEstoque).where(
                    func.lower(ProdutoEstoque.sku) == sku.lower(),
                    ProdutoEstoque.id != produto_id,
                )
            )
            if outro is not None:
                raise ValueError(f"Já existe item com código {sku}")

            self._aplicar_campos(row, {**data, "sku": sku}, criar=False)
            row.usuario_alteracao = usuario or row.usuario_alteracao
            row.updated_at = self._now()
            session.flush()
            cats, fors = self._mapas_auxiliares(session)
            return self._enriquecer(row.to_dict(), cats, fors)

    def desativar(self, produto_id: str, *, usuario: str = "") -> bool:
        with session_scope() as session:
            row = session.get(ProdutoEstoque, produto_id)
            if row is None or not row.ativo:
                return False
            row.ativo = False
            row.usuario_alteracao = usuario or row.usuario_alteracao
            row.updated_at = self._now()
            return True

    def movimentar(
        self,
        produto_id: str,
        *,
        tipo: str,
        quantidade: int,
        usuario: str,
        observacao: str = "",
        numero_nota_fiscal: str = "",
        motivo: str = "",
    ) -> dict[str, Any]:
        tipo = (tipo or "").strip().lower()
        if tipo not in {"entrada", "saida"}:
            raise ValueError("Tipo deve ser entrada ou saída")
        quantidade = int(quantidade)
        if quantidade <= 0:
            raise ValueError("Quantidade deve ser maior que zero")

        with session_scope() as session:
            row = session.get(ProdutoEstoque, produto_id)
            if row is None or not row.ativo:
                raise ValueError("Item não encontrado")

            anterior = int(row.quantidade_atual)
            if tipo == "entrada":
                nova = anterior + quantidade
                maximo = int(row.estoque_maximo or 0)
                if maximo > 0 and nova > maximo:
                    raise ValueError(
                        f"Entrada ultrapassa o estoque máximo ({maximo}). "
                        f"Disponível para entrar: {max(0, maximo - anterior)}"
                    )
            else:
                nova = anterior - quantidade
                if nova < 0:
                    raise ValueError(
                        f"Estoque insuficiente. Disponível: {anterior}. "
                        "Não é permitido estoque negativo."
                    )

            row.quantidade_atual = nova
            row.usuario_alteracao = usuario or None
            row.updated_at = self._now()

            ids = list(session.scalars(select(EstoqueMovimento.id)).all())
            mov_id = self._next_id("MOV", r"MOV-(\d+)$", ids)
            mov = EstoqueMovimento(
                id=mov_id,
                produto_id=produto_id,
                tipo=tipo,
                quantidade=quantidade,
                quantidade_anterior=anterior,
                quantidade_nova=nova,
                numero_nota_fiscal=(numero_nota_fiscal or "").strip() or None,
                motivo=(motivo or "").strip() or None,
                observacao=(observacao or "").strip() or None,
                usuario=usuario,
                created_at=self._now(),
            )
            session.add(mov)
            session.flush()
            cats, fors = self._mapas_auxiliares(session)
            return {
                "produto": self._enriquecer(row.to_dict(), cats, fors),
                "movimento": mov.to_dict(),
            }

    def listar_movimentos(self, produto_id: str = "", *, limite: int = 50) -> list[dict[str, Any]]:
        with session_scope() as session:
            stmt = select(EstoqueMovimento).order_by(EstoqueMovimento.created_at.desc()).limit(limite)
            if produto_id:
                stmt = stmt.where(EstoqueMovimento.produto_id == produto_id)
            movimentos = [r.to_dict() for r in session.scalars(stmt).all()]
            nomes = {
                p.id: p.nome
                for p in session.scalars(select(ProdutoEstoque)).all()
            }
            for mov in movimentos:
                mov["produto_nome"] = nomes.get(mov.get("produto_id") or "", "")
            return movimentos


_svc: EstoqueService | None = None


def get_estoque_service() -> EstoqueService:
    global _svc
    if _svc is None:
        _svc = EstoqueService()
    return _svc
