"""Modelos de relatórios."""

from dataclasses import dataclass
from typing import Any


@dataclass
class RelatorioConfig:
    titulo: str
    subtitulo: str = ""
    colunas: list[tuple[str, str]] = None  # (field, label)
    dados: list[dict[str, Any]] = None
    orientacao: str = "portrait"  # portrait | landscape
    # Pesos relativos opcionais por coluna (mesma ordem de colunas)
    larguras_peso: list[float] | None = None

    def __post_init__(self):
        if self.colunas is None:
            self.colunas = []
        if self.dados is None:
            self.dados = []
