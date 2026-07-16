"""Geração da ficha individual de servidor."""

from __future__ import annotations

import io
from datetime import datetime

from app.core.timeutil import now_br, stamp_br
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .layout import (
    FICHA_COR_BORDA,
    FICHA_COR_CABECALHO,
    FICHA_COR_LABEL,
    FICHA_COR_LINHA,
    FICHA_COR_NOME_FUNDO,
    FICHA_COR_SECAO,
    FICHA_COR_SECAO_TEXTO,
    FICHA_COR_TEXTO,
    FICHA_MARGIN,
    FICHA_MARGIN_BOTTOM,
)

# Seções e campos da ficha (nome/ID/perfil ficam no cabeçalho)
# Tipos: ("pair", (campo, rótulo), (campo, rótulo)) | ("full", campo, rótulo) | ("obs", rótulo)
FICHA_SECOES: list[tuple[str, list]] = [
    ("1 — IDENTIFICAÇÃO", [
        ("pair", ("rg", "RG"), ("cpf", "CPF")),
        ("pair", ("nascimento", "Nascimento"), ("idade", "Idade")),
        ("pair", ("sexo", "Sexo"), ("raca_cor", "Raça/Cor")),
        ("pair", ("deficiencia", "Deficiência"), ("deficiencia_tipo", "Tipo")),
        ("pair", ("deficiencia_detalhe", "Detalhe"), ("deficiencia_multipla", "Deficiência múltipla")),
        ("full", "deficiencia_multipla_descricao", "Descrição da deficiência múltipla"),
    ]),
    ("2 — ESCOLARIDADE", [
        ("pair", ("escolaridade_grau", "Grau"), ("escolaridade_situacao", "Situação")),
    ]),
    ("3 — DADOS FUNCIONAIS", [
        ("pair", ("quadro", "Quadro"), ("cargo_funcao", "Cargo / Função")),
        ("pair", ("cat", "Categoria (CAT)"), ("di", "DI")),
        ("pair", ("rs_pv", "RS / PV"), ("faixa_nivel", "Faixa / Nível")),
        ("pair", ("tipo", "Tipo de vínculo"), ("data", "Data admissão/nomeação")),
        ("pair", ("acumulacao", "Acumulação"), ("escola_sede", "Escola sede")),
    ]),
    ("4 — SITUAÇÃO E LOCAL", [
        ("pair", ("afastamento", "Afastamento"), ("funcao", "Função")),
        ("pair", ("orgao", "Órgão"), ("municipio", "Município")),
    ]),
    ("5 — ATRIBUIÇÃO E JORNADA", [
        ("pair", ("jornada", "Jornada"), ("carga_horaria", "Carga horária")),
        ("pair", ("carga_suplementar", "Carga suplementar"), ("noturno", "Noturno")),
        ("pair", ("tipo_atribuicao", "Tipo de atribuição"), ("disciplina", "Disciplina")),
        ("pair", ("turma", "Turma"), ("turno", "Turno")),
    ]),
    ("6 — CONTATO", [
        ("pair", ("celular", "Celular"), ("email_pessoal", "E-mail pessoal")),
        ("pair", ("email_microsoft", "E-mail Microsoft"), ("email_google", "E-mail Google")),
    ]),
    ("7 — EMERGÊNCIA", [
        ("pair", ("contato", "1º Contato"), ("parentesco", "Parentesco")),
        ("full", "telefone", "Telefone de emergência"),
        ("pair", ("contato2", "2º Contato"), ("parentesco2", "Parentesco")),
        ("full", "telefone2", "Telefone de emergência"),
    ]),
    ("8 — OBSERVAÇÕES", [
        ("obs", "Observações"),
    ]),
]


class FichaMixin:
    def _valor_ficha(self, dados: dict, field: str) -> str:
        from app.core.formatters import formatar_rg, formatar_valor_exibicao

        if field == "rg":
            txt = formatar_rg(dados.get("rg"), dados.get("dig"))
        elif field == "obs":
            raw = dados.get("observacoes", "")
            from app.core.strings import normalizar_texto
            txt = normalizar_texto(raw) or ""
            return txt if txt else "—"
        else:
            txt = formatar_valor_exibicao(dados.get(field), field)
        return txt.strip() if txt else "—"

    def _estilo_label_ficha(self) -> ParagraphStyle:
        return ParagraphStyle(
            "FichaLabelCampo",
            fontName="Helvetica",
            fontSize=5.2,
            leading=6.2,
            textColor=FICHA_COR_LABEL,
            spaceAfter=0,
        )

    def _estilo_valor_ficha(self, destaque: bool = False) -> ParagraphStyle:
        return ParagraphStyle(
            "FichaValorCampo" + ("D" if destaque else ""),
            fontName="Helvetica-Bold" if destaque else "Helvetica",
            fontSize=7.4 if destaque else 6.6,
            leading=8.4 if destaque else 7.6,
            textColor=FICHA_COR_TEXTO,
            spaceAfter=0,
        )

    def _conteudo_campo(
        self,
        label: str,
        valor: str,
        *,
        destaque: bool = False,
        min_h: float | None = None,
    ) -> Table:
        """Conteúdo interno do campo (sem borda — a grade fica na tabela da seção)."""
        lbl = Paragraph(escape(label.upper()), self._estilo_label_ficha())
        val = Paragraph(escape(valor or "—"), self._estilo_valor_ficha(destaque=destaque))
        kwargs: dict[str, Any] = {"colWidths": ["*"]}
        if min_h is not None:
            kwargs["rowHeights"] = [8, max(min_h - 8, 12)]
        bloco = Table([[lbl], [val]], **kwargs)
        estilo = [
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (0, 0), 0),
            ("BOTTOMPADDING", (0, 0), (0, 0), 0.5),
            ("TOPPADDING", (0, 1), (0, 1), 0),
            ("BOTTOMPADDING", (0, 1), (0, 1), 0),
        ]
        if destaque:
            estilo.append(("BACKGROUND", (0, 0), (-1, -1), FICHA_COR_NOME_FUNDO))
        bloco.setStyle(TableStyle(estilo))
        return bloco

    def _faixa_secao(self, titulo: str, largura: float) -> Table:
        style = ParagraphStyle(
            "FichaSecao",
            fontName="Helvetica-Bold",
            fontSize=6.2,
            leading=7.2,
            textColor=FICHA_COR_SECAO_TEXTO,
        )
        t = Table([[Paragraph(escape(titulo), style)]], colWidths=[largura])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), FICHA_COR_SECAO),
            ("BOX", (0, 0), (-1, -1), 0.3, FICHA_COR_SECAO),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 1.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        return t

    def _cabecalho_ficha(self, dados: dict, largura: float) -> list:
        escola = self.settings.school_name or ""
        now = stamp_br("%d/%m/%Y %H:%M")
        id_srv = self._valor_ficha(dados, "id_servidor")
        perfil = self._valor_ficha(dados, "perfil")
        nome = self._valor_ficha(dados, "nome")

        st_escola = ParagraphStyle(
            "FichaEscola",
            fontName="Helvetica-Bold",
            fontSize=7,
            leading=8.5,
            alignment=TA_CENTER,
            textColor=FICHA_COR_SECAO,
        )
        st_titulo = ParagraphStyle(
            "FichaTituloDoc",
            fontName="Helvetica-Bold",
            fontSize=9.5,
            leading=11,
            alignment=TA_CENTER,
            textColor=FICHA_COR_TEXTO,
        )
        st_meta = ParagraphStyle(
            "FichaMeta",
            fontName="Helvetica",
            fontSize=5.8,
            leading=7,
            alignment=TA_CENTER,
            textColor=FICHA_COR_LABEL,
        )

        cab = Table(
            [
                [Paragraph(escape(escola), st_escola)],
                [Paragraph("FICHA DE CADASTRO INDIVIDUAL", st_titulo)],
                [Paragraph(
                    escape(f"ID: {id_srv}  ·  Perfil: {perfil}  ·  Emitido em: {now}"),
                    st_meta,
                )],
            ],
            colWidths=[largura],
        )
        cab.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), FICHA_COR_CABECALHO),
            ("BOX", (0, 0), (-1, -1), 0.5, FICHA_COR_SECAO),
            ("TOPPADDING", (0, 0), (-1, 0), 2),
            ("BOTTOMPADDING", (0, 0), (-1, 0), 0),
            ("TOPPADDING", (0, 1), (-1, 1), 0),
            ("BOTTOMPADDING", (0, 1), (-1, 1), 0),
            ("TOPPADDING", (0, 2), (-1, 2), 0),
            ("BOTTOMPADDING", (0, 2), (-1, 2), 2),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ]))

        half = largura / 2.0
        nome_cell = self._conteudo_campo("Nome completo", nome, destaque=True)
        nome_tbl = Table([[nome_cell, ""]], colWidths=[half, half])
        nome_tbl.setStyle(TableStyle([
            ("SPAN", (0, 0), (1, 0)),
            ("BOX", (0, 0), (-1, -1), 0.3, FICHA_COR_BORDA),
            ("BACKGROUND", (0, 0), (-1, -1), FICHA_COR_NOME_FUNDO),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 3),
            ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, -1), 1.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]))
        return [cab, Spacer(1, 2), nome_tbl, Spacer(1, 2)]

    def _montar_secao_ficha(self, titulo: str, campos: list, dados: dict, largura: float) -> list:
        """Monta seção com grade 50/50 fixa — linhas verticais alinhadas."""
        half = largura / 2.0
        linhas: list[list] = []
        spans: list[int] = []

        for item in campos:
            if item[0] == "pair":
                _, (f1, l1), (f2, l2) = item
                linhas.append([
                    self._conteudo_campo(l1, self._valor_ficha(dados, f1)),
                    self._conteudo_campo(l2, self._valor_ficha(dados, f2)),
                ])
            elif item[0] == "full":
                _, field, label = item
                linhas.append([
                    self._conteudo_campo(label, self._valor_ficha(dados, field)),
                    "",
                ])
                spans.append(len(linhas) - 1)
            elif item[0] == "obs":
                _, label = item
                valor = self._valor_ficha(dados, "obs")
                # Reserva mínima só quando vazio; texto longo pode ir para 2ª página
                min_h = 14 if valor == "—" else None
                linhas.append([
                    self._conteudo_campo(label, valor, min_h=min_h),
                    "",
                ])
                spans.append(len(linhas) - 1)

        if not linhas:
            return [self._faixa_secao(titulo, largura)]

        tabela = Table(linhas, colWidths=[half, half])
        estilos: list[tuple] = [
            ("GRID", (0, 0), (-1, -1), 0.3, FICHA_COR_BORDA),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 3),
            ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, -1), 1.2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1.8),
            ("BACKGROUND", (0, 0), (-1, -1), colors.white),
        ]
        for r in spans:
            estilos.append(("SPAN", (0, r), (1, r)))
        tabela.setStyle(TableStyle(estilos))

        return [
            self._faixa_secao(titulo, largura),
            tabela,
        ]

    def _montar_elementos_ficha(self, dados: dict, largura_util: float) -> list:
        elements: list = []
        elements.extend(self._cabecalho_ficha(dados, largura_util))
        for titulo_secao, campos in FICHA_SECOES:
            elements.extend(self._montar_secao_ficha(titulo_secao, campos, dados, largura_util))
            elements.append(Spacer(1, 1.2))
        return elements

    def _rodape_ficha(self, canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(FICHA_COR_LINHA)
        canvas.setLineWidth(0.4)
        y = 0.55 * cm
        canvas.line(FICHA_MARGIN, y + 7, A4[0] - FICHA_MARGIN, y + 7)
        canvas.setFont("Helvetica", 5.8)
        canvas.setFillColor(FICHA_COR_LABEL)
        now = now_br()
        canvas.drawString(
            FICHA_MARGIN, y,
            f"{self.settings.school_name}",
        )
        canvas.drawCentredString(
            A4[0] / 2, y,
            f"Emitido em {now.strftime('%d/%m/%Y %H:%M')}",
        )
        canvas.drawRightString(A4[0] - FICHA_MARGIN, y, f"Pág. {doc.page}")
        canvas.restoreState()

    def gerar_ficha(self, dados: dict[str, Any]) -> bytes:
        # Usa dados brutos do cadastro; a formatação é feita em _valor_ficha
        # (evita formatação dupla de RG/CPF/datas).
        # Layout compacto para caber em 1 página; 2ª só se o conteúdo exigir.
        buffer = io.BytesIO()
        largura_util = A4[0] - 2 * FICHA_MARGIN

        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            rightMargin=FICHA_MARGIN,
            leftMargin=FICHA_MARGIN,
            topMargin=FICHA_MARGIN,
            bottomMargin=FICHA_MARGIN_BOTTOM,
        )

        elements = self._montar_elementos_ficha(dados, largura_util)
        doc.build(elements, onFirstPage=self._rodape_ficha, onLaterPages=self._rodape_ficha)
        buffer.seek(0)
        return buffer.read()
