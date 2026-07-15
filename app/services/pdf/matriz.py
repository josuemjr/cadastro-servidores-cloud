"""Geração da matriz pedagógica (turma × disciplina × professor)."""

from __future__ import annotations

import io

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .cells import FONT_MIN
from .layout import (
    MATRIZ_MARGIN_BOTTOM,
    MATRIZ_MARGIN_LEFT,
    MATRIZ_MARGIN_RIGHT,
    MATRIZ_MARGIN_TOP,
)


class MatrizMixin:
    def _preparar_colunas_matriz(
        self,
        disciplinas: list[str],
        matriz: dict,
        turmas_reg: list[dict],
        largura_util: float,
        font_header: float,
        font_cell: float,
    ) -> tuple[float, float, list[tuple[str, str, float]]]:
        """Larguras mínimas por conteúdo real — sem encolher abaixo do texto."""
        w_turma = max(
            self._largura_texto(
                max((t.get("nome", "") for t in turmas_reg), key=len, default="Turma"),
                "Helvetica-Bold", font_cell + 0.5,
            ),
            1.4 * cm,
        )
        w_turno = max(self._largura_texto("Vespertino", "Helvetica-Bold", font_header), 1.0 * cm)

        cols: list[tuple[str, str, float]] = []
        for d in disciplinas:
            tem_dado = any(
                matriz.get(t["id"], {}).get(d) for t in turmas_reg
            )
            if not tem_dado:
                continue
            w_col = self._largura_texto(d, "Helvetica-Bold", font_header)
            for t in turmas_reg:
                nomes = matriz.get(t["id"], {}).get(d, []) or []
                for n in nomes:
                    w_col = max(w_col, self._largura_texto(n, "Helvetica", font_cell))
            cols.append((d, d, max(w_col, 1.0 * cm)))

        total = w_turma + w_turno + sum(w for _, _, w in cols)
        if total > largura_util and cols:
            fator = (largura_util - w_turma - w_turno) / sum(w for _, _, w in cols)
            cols = [(d, h, w * fator) for d, h, w in cols]

        return w_turma, w_turno, cols

    def _resolver_fonte_matriz(
        self,
        disciplinas: list[str],
        matriz: dict,
        turmas_reg: list[dict],
        largura_util: float,
    ) -> tuple[float, float, float, float, list[tuple[str, str, float]]]:
        font_header, font_cell = 5.5, 5.0
        while font_cell >= FONT_MIN:
            w_turma, w_turno, cols = self._preparar_colunas_matriz(
                disciplinas, matriz, turmas_reg, largura_util, font_header, font_cell,
            )
            if w_turma + w_turno + sum(w for _, _, w in cols) <= largura_util * 1.02:
                return font_header, font_cell, w_turma, w_turno, cols
            font_header -= 0.5
            font_cell -= 0.5
        w_turma, w_turno, cols = self._preparar_colunas_matriz(
            disciplinas, matriz, turmas_reg, largura_util, FONT_MIN, FONT_MIN,
        )
        return FONT_MIN, FONT_MIN, w_turma, w_turno, cols

    def gerar_matriz_pedagogica(self, data: dict) -> bytes:
        """PDF da matriz pedagógica com nomes completos e layout compacto."""
        buffer = io.BytesIO()
        pagesize = landscape(A4)
        largura_util = pagesize[0] - MATRIZ_MARGIN_LEFT - MATRIZ_MARGIN_RIGHT

        turmas_reg = data.get("turmas_registros", [])
        disciplinas = data.get("disciplinas", [])
        matriz = data.get("matriz", {})

        font_header, font_cell, w_turma, w_turno, cols_disc = self._resolver_fonte_matriz(
            disciplinas, matriz, turmas_reg, largura_util,
        )
        col_widths = [w_turma, w_turno] + [w for _, _, w in cols_disc]
        col_widths = self._ajustar_larguras_pagina(col_widths, largura_util)

        cabecalho = [
            self._cel("Turma", font_header, header=True),
            self._cel("Turno", font_header, header=True),
        ]
        for _, nome_disc, _ in cols_disc:
            cabecalho.append(self._cel(nome_disc, font_header, header=True))

        linhas = [cabecalho]
        for t in turmas_reg:
            tid = t["id"]
            linha = [
                self._cel(t.get("nome", ""), font_cell, bold=True),
                self._cel(t.get("turno"), font_cell, center=True),
            ]
            for disc, _, _ in cols_disc:
                nomes = matriz.get(tid, {}).get(disc, []) or []
                linha.append(self._cel_professores(nomes, font_cell))
            linhas.append(linha)

        titulo_style = ParagraphStyle(
            "MatrizTitulo",
            parent=self.title_style,
            fontSize=11,
            spaceAfter=6,
        )

        doc = SimpleDocTemplate(
            buffer,
            pagesize=pagesize,
            rightMargin=MATRIZ_MARGIN_RIGHT,
            leftMargin=MATRIZ_MARGIN_LEFT,
            topMargin=MATRIZ_MARGIN_TOP,
            bottomMargin=MATRIZ_MARGIN_BOTTOM,
        )
        tabela = Table(linhas, colWidths=col_widths, repeatRows=1, splitByRow=1)
        tabela.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0078D4")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#C8C6C4")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F2F1")]),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 1),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
            ("LEFTPADDING", (0, 0), (-1, -1), 2),
            ("RIGHTPADDING", (0, 0), (-1, -1), 2),
            ("ALIGN", (1, 0), (1, -1), "CENTER"),
        ]))

        elements = [
            Paragraph("Matriz Pedagógica — Turma × Disciplina × Professor", titulo_style),
            Spacer(1, 0.1 * cm),
            tabela,
        ]
        doc.build(
            elements,
            onFirstPage=self._header_footer_matriz,
            onLaterPages=self._header_footer_matriz,
        )
        buffer.seek(0)
        return buffer.read()
