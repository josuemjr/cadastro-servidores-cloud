"""Geração de relatório tabular genérico."""

from __future__ import annotations

import io

from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table

from app.models.relatorios import RelatorioConfig

from .layout import (
    LANDSCAPE_MARGIN_BOTTOM,
    LANDSCAPE_MARGIN_LEFT,
    LANDSCAPE_MARGIN_RIGHT,
    LANDSCAPE_MARGIN_TOP,
    MARGIN_BOTTOM,
    MARGIN_LEFT,
    MARGIN_RIGHT,
    MARGIN_TOP,
)


class RelatorioMixin:
    def gerar_relatorio(self, config: RelatorioConfig) -> bytes:
        buffer = io.BytesIO()
        colunas = config.colunas or []
        dados = config.dados or []
        qtd_colunas = max(len(colunas), 1)

        # Tabelas largas em retrato passam automaticamente para paisagem A4
        orientacao = config.orientacao
        if orientacao != "landscape" and qtd_colunas >= 7:
            orientacao = "landscape"

        pagesize = landscape(A4) if orientacao == "landscape" else A4
        is_landscape = orientacao == "landscape"
        margin_left = LANDSCAPE_MARGIN_LEFT if is_landscape else MARGIN_LEFT
        margin_right = LANDSCAPE_MARGIN_RIGHT if is_landscape else MARGIN_RIGHT
        margin_top = LANDSCAPE_MARGIN_TOP if is_landscape else MARGIN_TOP
        margin_bottom = LANDSCAPE_MARGIN_BOTTOM if is_landscape else MARGIN_BOTTOM
        footer_fn = (
            self._header_footer_landscape
            if is_landscape
            else self._header_footer
        )

        doc = SimpleDocTemplate(
            buffer,
            pagesize=pagesize,
            rightMargin=margin_right,
            leftMargin=margin_left,
            topMargin=margin_top,
            bottomMargin=margin_bottom,
        )

        elements = [
            Paragraph(config.titulo, self.title_style),
        ]
        if config.subtitulo:
            elements.append(Paragraph(config.subtitulo, self.subtitle_style))
        elements.append(Spacer(1, 0.2 * cm))

        if colunas and dados:
            largura_util = self._largura_util(pagesize, margin_left, margin_right)
            font_size, col_widths = self._resolver_fonte_larguras(
                colunas, dados, largura_util, qtd_colunas, config.larguras_peso,
            )
            linhas = self._montar_linhas_tabela(colunas, dados, font_size)

            table = Table(
                linhas,
                colWidths=col_widths,
                repeatRows=1,
                splitByRow=1,
            )
            table.setStyle(self._estilo_tabela(qtd_colunas, len(linhas)))
            elements.append(table)

        doc.build(elements, onFirstPage=footer_fn, onLaterPages=footer_fn)
        buffer.seek(0)
        return buffer.read()
