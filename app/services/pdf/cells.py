"""Flowables de célula em linha única (sem quebra de texto)."""

from __future__ import annotations

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import Flowable

from .text import _texto_plano

CELL_PAD = 6
FONT_MIN = 3.0


class CelulaLinhaUnica(Flowable):
    """Desenha texto em linha única via drawString — nunca quebra."""

    def __init__(
        self,
        texto,
        font_size: float = 7,
        bold: bool = False,
        align: int = TA_LEFT,
        text_color=colors.black,
    ):
        self.texto = _texto_plano(texto)
        self.font_size = font_size
        self.bold = bold
        self.align = align
        self.text_color = text_color
        self._w = 0

    def wrap(self, availWidth, availHeight):
        self._w = availWidth
        return availWidth, self.font_size + 4

    def draw(self):
        canv = self.canv
        fn = "Helvetica-Bold" if self.bold else "Helvetica"
        canv.setFont(fn, self.font_size)
        canv.setFillColor(self.text_color)
        tw = stringWidth(self.texto, fn, self.font_size)
        x = 3.0
        if self.align == TA_CENTER:
            x = max(3.0, (self._w - tw) / 2)
        canv.drawString(x, 2.0, self.texto)


class CelulaLinhasUnicas(Flowable):
    """Vários docentes na mesma célula — cada nome em linha única, um abaixo do outro."""

    def __init__(
        self,
        nomes: list[str],
        font_size: float = 5,
        bold: bool = False,
        align: int = TA_LEFT,
        text_color=colors.black,
    ):
        self.linhas = [_texto_plano(n) for n in nomes if _texto_plano(n) != "—"]
        if not self.linhas:
            self.linhas = ["—"]
        self.font_size = font_size
        self.bold = bold
        self.align = align
        self.text_color = text_color
        self._w = 0
        self._h = 0

    def wrap(self, availWidth, availHeight):
        self._w = availWidth
        self._h = len(self.linhas) * (self.font_size + 2) + 2
        return availWidth, self._h

    def draw(self):
        canv = self.canv
        fn = "Helvetica-Bold" if self.bold else "Helvetica"
        canv.setFont(fn, self.font_size)
        canv.setFillColor(self.text_color)
        line_h = self.font_size + 2
        y = self._h - self.font_size - 1
        for texto in self.linhas:
            tw = stringWidth(texto, fn, self.font_size)
            x = 3.0
            if self.align == TA_CENTER:
                x = max(3.0, (self._w - tw) / 2)
            canv.drawString(x, y, texto)
            y -= line_h
