"""Compat: reexporta PDFService e símbolos públicos do pacote modular."""

from app.services.pdf import PDFService
from app.services.pdf.cells import CelulaLinhaUnica, CelulaLinhasUnicas, CELL_PAD, FONT_MIN
from app.services.pdf.layout import (
    CAMPOS_ESTREITOS,
    CAMPOS_LARGOS,
    FICHA_MARGIN,
    FICHA_MARGIN_BOTTOM,
    LANDSCAPE_MARGIN_BOTTOM,
    LANDSCAPE_MARGIN_LEFT,
    LANDSCAPE_MARGIN_RIGHT,
    LANDSCAPE_MARGIN_TOP,
    MARGIN_BOTTOM,
    MARGIN_LEFT,
    MARGIN_RIGHT,
    MARGIN_TOP,
    MATRIZ_MARGIN_BOTTOM,
    MATRIZ_MARGIN_LEFT,
    MATRIZ_MARGIN_RIGHT,
    MATRIZ_MARGIN_TOP,
)
from app.services.pdf.text import _texto_lista_plano, _texto_plano

__all__ = [
    "PDFService",
    "CelulaLinhaUnica",
    "CelulaLinhasUnicas",
    "CELL_PAD",
    "FONT_MIN",
    "CAMPOS_ESTREITOS",
    "CAMPOS_LARGOS",
    "FICHA_MARGIN",
    "FICHA_MARGIN_BOTTOM",
    "LANDSCAPE_MARGIN_BOTTOM",
    "LANDSCAPE_MARGIN_LEFT",
    "LANDSCAPE_MARGIN_RIGHT",
    "LANDSCAPE_MARGIN_TOP",
    "MARGIN_BOTTOM",
    "MARGIN_LEFT",
    "MARGIN_RIGHT",
    "MARGIN_TOP",
    "MATRIZ_MARGIN_BOTTOM",
    "MATRIZ_MARGIN_LEFT",
    "MATRIZ_MARGIN_RIGHT",
    "MATRIZ_MARGIN_TOP",
    "_texto_lista_plano",
    "_texto_plano",
]
