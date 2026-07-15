"""Geração de PDFs gerenciais (professores por turma / por turma e professor)."""

from __future__ import annotations

import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .layout import (
    LANDSCAPE_MARGIN_BOTTOM,
    LANDSCAPE_MARGIN_LEFT,
    LANDSCAPE_MARGIN_RIGHT,
    LANDSCAPE_MARGIN_TOP,
)


class GerencialMixin:
    def gerar_professores_por_turma(
        self,
        grupos: list[dict],
        titulo: str = "Professores por Turma",
    ) -> bytes:
        """PDF agrupado por turma, no mesmo espírito dos cards da tela."""
        buffer = io.BytesIO()
        pagesize = landscape(A4)
        doc = SimpleDocTemplate(
            buffer,
            pagesize=pagesize,
            rightMargin=LANDSCAPE_MARGIN_RIGHT,
            leftMargin=LANDSCAPE_MARGIN_LEFT,
            topMargin=LANDSCAPE_MARGIN_TOP,
            bottomMargin=LANDSCAPE_MARGIN_BOTTOM,
        )
        font_size = 7.5
        largura_util = self._largura_util(
            pagesize, LANDSCAPE_MARGIN_LEFT, LANDSCAPE_MARGIN_RIGHT,
        )

        card_title_style = ParagraphStyle(
            "CardTitle",
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=11,
            textColor=colors.HexColor("#0078D4"),
            spaceAfter=4,
        )

        elements = [Paragraph(titulo, self.title_style), Spacer(1, 0.2 * cm)]

        for grupo in grupos:
            turno_txt = grupo.get("turno") or ""
            titulo_card = grupo.get("turma", "")
            if turno_txt:
                titulo_card = f"{titulo_card} — {turno_txt}"
            titulo_card = f"{titulo_card}  ({grupo.get('total', 0)} prof.)"

            linhas_dados = []
            atribs = grupo.get("atribuicoes") or []
            if atribs:
                for a in atribs:
                    linhas_dados.append({
                        "disciplina": a.get("disciplina", ""),
                        "professor": a.get("professor", ""),
                    })
            else:
                linhas_dados.append({
                    "disciplina": "—",
                    "professor": "Nenhum professor atribuído",
                })

            colunas = [("disciplina", "Disciplina"), ("professor", "Professor")]
            _, col_widths = self._resolver_fonte_larguras(
                colunas, linhas_dados, largura_util, 2, [0.35, 0.65],
            )

            linhas = [[self._cel("Disciplina", font_size, header=True),
                       self._cel("Professor", font_size, header=True)]]
            for row in linhas_dados:
                linhas.append([
                    self._cel(row["disciplina"], font_size),
                    self._cel(row["professor"], font_size),
                ])

            tabela = Table(linhas, colWidths=col_widths, splitByRow=1)
            tabela.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0078D4")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#C8C6C4")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F2F1")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ]))

            bloco = [
                Paragraph(f"<b>{escape(titulo_card)}</b>", card_title_style),
                tabela,
                Spacer(1, 0.2 * cm),
            ]
            elements.append(KeepTogether(bloco))

        doc.build(
            elements,
            onFirstPage=self._header_footer_landscape,
            onLaterPages=self._header_footer_landscape,
        )
        buffer.seek(0)
        return buffer.read()

    def gerar_gerencial_por_turma_professor(
        self,
        grupos: list[dict],
        titulo: str = "Relatório Gerencial — Por Turma e Professor",
    ) -> bytes:
        """PDF com uma linha por turma; nomes, disciplinas e e-mails empilhados na célula."""
        buffer = io.BytesIO()
        pagesize = landscape(A4)
        doc = SimpleDocTemplate(
            buffer,
            pagesize=pagesize,
            rightMargin=LANDSCAPE_MARGIN_RIGHT,
            leftMargin=LANDSCAPE_MARGIN_LEFT,
            topMargin=LANDSCAPE_MARGIN_TOP,
            bottomMargin=LANDSCAPE_MARGIN_BOTTOM,
        )
        font_size = 7.0
        font_turma = 12.0
        largura_util = self._largura_util(
            pagesize, LANDSCAPE_MARGIN_LEFT, LANDSCAPE_MARGIN_RIGHT,
        )
        largura_turma = self._largura_coluna_turma_gerencial(grupos, font_turma, largura_util)
        restante = largura_util - largura_turma
        col_widths = self._ajustar_larguras_pagina([
            largura_turma,
            restante * 0.24,
            restante * 0.34,
            restante * 0.42,
        ], largura_util)

        linhas = [[
            self._cel("Turma", font_size, header=True),
            self._cel("Disciplina", font_size, header=True),
            self._cel("Nome", font_size, header=True),
            self._cel("E-mail Microsoft", font_size, header=True),
        ]]
        for grupo in grupos:
            profs = grupo.get("professores") or []
            nomes = [p.get("nome", "") for p in profs] or ["—"]
            disciplinas = [p.get("disciplinas_texto") or "—" for p in profs] or ["—"]
            emails = [p.get("email_microsoft") or "—" for p in profs] or ["—"]
            linhas.append([
                self._cel_turma_gerencial(grupo.get("turma", ""), font_turma),
                self._cel_professores(disciplinas, font_size),
                self._cel_professores(nomes, font_size),
                self._cel_professores(emails, font_size),
            ])

        tabela = Table(linhas, colWidths=col_widths, repeatRows=1, splitByRow=1)
        tabela.setStyle(self._estilo_tabela(4, len(linhas)))
        elements = [Paragraph(titulo, self.title_style), Spacer(1, 0.2 * cm), tabela]
        doc.build(
            elements,
            onFirstPage=self._header_footer_landscape,
            onLaterPages=self._header_footer_landscape,
        )
        buffer.seek(0)
        return buffer.read()
