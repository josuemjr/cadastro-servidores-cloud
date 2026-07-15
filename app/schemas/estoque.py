"""Schemas do módulo Controle de Estoque escolar."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, Field, field_validator, model_validator

TIPOS_ITEM = ("consumo", "merenda", "permanente")
UNIDADES_MEDIDA = (
    "Unidade",
    "Caixa",
    "Pacote",
    "Quilo",
    "Litro",
    "Metro",
    "Resma",
    "Fardo",
)
ORIGENS_RECURSO = (
    "PDDE",
    "Governo Estadual",
    "Governo Federal",
    "Recursos Próprios",
    "Doação",
    "Outros",
)
CATEGORIAS_PADRAO = (
    "Limpeza",
    "Secretaria",
    "Merenda",
    "Didático",
    "Informática",
    "Mobiliário",
    "Higiene",
    "Manutenção",
)


def _parse_money(value: object) -> Decimal:
    if value is None or value == "":
        return Decimal("0")
    if isinstance(value, Decimal):
        return value
    texto = str(value).strip().replace("R$", "").replace(" ", "")
    if "," in texto and "." in texto:
        texto = texto.replace(".", "").replace(",", ".")
    elif "," in texto:
        texto = texto.replace(",", ".")
    try:
        valor = Decimal(texto)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Valor monetário inválido") from exc
    if valor < 0:
        raise ValueError("Valor monetário não pode ser negativo")
    return valor.quantize(Decimal("0.01"))


def _parse_int(value: object, *, nome: str = "Quantidade") -> int:
    if value is None or value == "":
        return 0
    try:
        n = int(str(value).strip())
    except ValueError as exc:
        raise ValueError(f"{nome} inválida") from exc
    if n < 0:
        raise ValueError(f"{nome} não pode ser negativa")
    return n


def _parse_optional_date(value: object) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    texto = str(value).strip()[:10]
    try:
        return date.fromisoformat(texto)
    except ValueError as exc:
        raise ValueError("Data inválida") from exc


class ProdutoEstoqueForm(BaseModel):
    nome: str = Field(min_length=1, max_length=255)
    sku: str = Field(min_length=1, max_length=64)
    codigo_barras: str = ""
    descricao: str = ""
    categoria_id: str = ""
    tipo_item: str = "consumo"
    unidade_medida: str = "Unidade"
    quantidade_atual: int = Field(ge=0, default=0)
    quantidade_minima: int = Field(ge=0, default=0)
    estoque_maximo: int = Field(ge=0, default=0)
    localizacao_fisica: str = ""
    lote: str = ""
    data_validade: date | None = None
    data_fabricacao: date | None = None
    fornecedor_id: str = ""
    preco_custo: Decimal = Field(default=Decimal("0"))
    preco_venda: Decimal = Field(default=Decimal("0"))
    origem_recurso: str = ""

    @field_validator("nome")
    @classmethod
    def strip_nome(cls, value: str) -> str:
        texto = (value or "").strip()
        if not texto:
            raise ValueError("Campo obrigatório")
        return texto

    @field_validator("sku")
    @classmethod
    def normalize_sku(cls, value: str) -> str:
        texto = (value or "").strip().upper()
        if not texto:
            raise ValueError("Campo obrigatório")
        return texto

    @field_validator("tipo_item")
    @classmethod
    def tipo_ok(cls, value: str) -> str:
        tipo = (value or "consumo").strip().lower()
        if tipo not in TIPOS_ITEM:
            raise ValueError("Tipo de item inválido")
        return tipo

    @field_validator("unidade_medida")
    @classmethod
    def unidade_ok(cls, value: str) -> str:
        texto = (value or "Unidade").strip()
        return texto or "Unidade"

    @field_validator(
        "codigo_barras",
        "descricao",
        "categoria_id",
        "localizacao_fisica",
        "lote",
        "fornecedor_id",
        "origem_recurso",
        mode="before",
    )
    @classmethod
    def strip_opt(cls, value: object) -> str:
        return str(value or "").strip()

    @field_validator("preco_custo", "preco_venda", mode="before")
    @classmethod
    def money(cls, value: object) -> Decimal:
        return _parse_money(value)

    @field_validator(
        "quantidade_atual",
        "quantidade_minima",
        "estoque_maximo",
        mode="before",
    )
    @classmethod
    def inteiro(cls, value: object) -> int:
        return _parse_int(value)

    @field_validator("data_validade", "data_fabricacao", mode="before")
    @classmethod
    def datas(cls, value: object) -> date | None:
        return _parse_optional_date(value)

    @model_validator(mode="after")
    def maximo_ok(self) -> ProdutoEstoqueForm:
        if self.estoque_maximo > 0 and self.quantidade_minima > self.estoque_maximo:
            raise ValueError("Estoque mínimo não pode ser maior que o máximo")
        return self


class MovimentoEstoqueForm(BaseModel):
    tipo: str
    quantidade: int = Field(gt=0)
    numero_nota_fiscal: str = ""
    motivo: str = ""
    observacao: str = ""

    @field_validator("tipo")
    @classmethod
    def tipo_ok(cls, value: str) -> str:
        tipo = (value or "").strip().lower()
        if tipo not in {"entrada", "saida"}:
            raise ValueError("Tipo deve ser entrada ou saída")
        return tipo

    @field_validator("quantidade", mode="before")
    @classmethod
    def qtd(cls, value: object) -> int:
        n = _parse_int(value)
        if n <= 0:
            raise ValueError("Quantidade deve ser maior que zero")
        return n

    @field_validator("numero_nota_fiscal", "motivo", "observacao", mode="before")
    @classmethod
    def texto(cls, value: object) -> str:
        return str(value or "").strip()


class FornecedorEstoqueForm(BaseModel):
    nome: str = Field(min_length=1, max_length=255)

    @field_validator("nome")
    @classmethod
    def strip_nome(cls, value: str) -> str:
        texto = (value or "").strip()
        if not texto:
            raise ValueError("Nome do fornecedor é obrigatório")
        return texto
