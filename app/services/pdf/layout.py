"""Constantes e helpers de layout compartilhados pelos geradores PDF."""

from __future__ import annotations

from datetime import datetime

from app.core.timeutil import now_br
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import cm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import TableStyle

from .cells import CELL_PAD, FONT_MIN, CelulaLinhaUnica, CelulaLinhasUnicas
from .text import _texto_plano

# Margens — ficha individual (formulário institucional A4, 1 página quando possível)
FICHA_MARGIN = 0.5 * cm
FICHA_MARGIN_BOTTOM = 0.85 * cm

# Cores — ficha individual (impressão: contraste sem fundos escuros amplos)
FICHA_COR_SECAO = colors.HexColor("#1E3A5F")
FICHA_COR_SECAO_TEXTO = colors.white
FICHA_COR_CABECALHO = colors.HexColor("#F0F4F8")
FICHA_COR_LABEL = colors.HexColor("#475569")
FICHA_COR_BORDA = colors.HexColor("#94A3B8")
FICHA_COR_TEXTO = colors.HexColor("#0F172A")
FICHA_COR_LINHA = colors.HexColor("#CBD5E1")
FICHA_COR_NOME_FUNDO = colors.HexColor("#E8EEF5")

MARGIN_LEFT = 1.2 * cm
MARGIN_RIGHT = 1.2 * cm
MARGIN_TOP = 2.4 * cm
MARGIN_BOTTOM = 1.5 * cm

# Margens compactas — relatórios em paisagem (mais linhas por folha A4)
LANDSCAPE_MARGIN_LEFT = 0.8 * cm
LANDSCAPE_MARGIN_RIGHT = 0.8 * cm
LANDSCAPE_MARGIN_TOP = 2.0 * cm
LANDSCAPE_MARGIN_BOTTOM = 1.1 * cm

# Margens compactas — matriz pedagógica
MATRIZ_MARGIN_LEFT = 0.5 * cm
MATRIZ_MARGIN_RIGHT = 0.5 * cm
MATRIZ_MARGIN_TOP = 1.6 * cm
MATRIZ_MARGIN_BOTTOM = 0.8 * cm

# Campos com conteúdo curto — coluna estreita e alinhamento central
CAMPOS_ESTREITOS = {
    "id_servidor", "dia", "mes", "cat", "turno", "rg", "cpf",
    "ano_completar", "idade_atual", "idade_completar",
    "carga_horaria", "carga_suplementar", "noturno", "jornada",
    "faixa_nivel", "turma",
}

# Campos com conteúdo longo — coluna mais larga
CAMPOS_LARGOS = {
    "nome", "professor", "servidor", "cargo_funcao", "pendencia",
    "email_pessoal", "email_microsoft", "contato", "disciplina",
    "escola_sede", "tipo_atribuicao", "turma_label", "celular", "telefone",
}


class LayoutMixin:
    """Larguras, células, estilos de tabela e cabeçalhos/rodapés."""

    @staticmethod
    def _largura_util_com_margens(pagesize: tuple[float, float], left: float, right: float) -> float:
        return pagesize[0] - left - right

    @staticmethod
    def _ajustar_larguras_pagina(col_widths: list[float], largura_util: float) -> list[float]:
        """Escala colunas para caber na largura útil da página A4 sem cortar conteúdo."""
        if not col_widths:
            return col_widths
        total = sum(col_widths)
        if total <= largura_util:
            diff = largura_util - total
            larguras = list(col_widths)
            larguras[-1] += diff
            return larguras
        fator = largura_util / total
        larguras = [w * fator for w in col_widths]
        diff = largura_util - sum(larguras)
        if larguras:
            larguras[-1] += diff
        return larguras

    @staticmethod
    def _largura_util(
        pagesize: tuple[float, float],
        left: float = MARGIN_LEFT,
        right: float = MARGIN_RIGHT,
    ) -> float:
        return pagesize[0] - left - right

    @staticmethod
    def _fonte_para_colunas(qtd_colunas: int) -> float:
        if qtd_colunas <= 4:
            return 8
        if qtd_colunas <= 6:
            return 7
        if qtd_colunas <= 9:
            return 6.5
        if qtd_colunas <= 12:
            return 6
        if qtd_colunas <= 15:
            return 5.5
        return 5

    @staticmethod
    def _largura_texto(texto: str, font_name: str, font_size: float) -> float:
        return stringWidth(_texto_plano(texto), font_name, font_size) + CELL_PAD

    def _larguras_minimas_colunas(
        self,
        colunas: list[tuple[str, str]],
        dados: list[dict],
        font_size: float,
        font_header: float | None = None,
    ) -> list[float]:
        fh = font_header or font_size
        mins: list[float] = []
        for field, label in colunas:
            w = self._largura_texto(label, "Helvetica-Bold", fh)
            for item in dados:
                w = max(w, self._largura_texto(str(item.get(field, "")), "Helvetica", font_size))
            mins.append(max(w, 0.35 * cm))
        return mins

    @staticmethod
    def _distribuir_largura_extra(
        mins: list[float],
        largura_util: float,
        pesos: list[float],
    ) -> list[float]:
        extra = largura_util - sum(mins)
        if extra <= 0:
            return LayoutMixin._ajustar_larguras_pagina(mins, largura_util)
        sp = sum(max(0.5, p) for p in pesos) or 1
        return [m + extra * (max(0.5, p) / sp) for m, p in zip(mins, pesos)]

    def _resolver_fonte_larguras(
        self,
        colunas: list[tuple[str, str]],
        dados: list[dict],
        largura_util: float,
        qtd_colunas: int,
        pesos_custom: list[float] | None = None,
    ) -> tuple[float, list[float]]:
        font_size = self._fonte_para_colunas(qtd_colunas)
        while font_size >= FONT_MIN:
            mins = self._larguras_minimas_colunas(colunas, dados, font_size)
            if sum(mins) <= largura_util:
                if pesos_custom and len(pesos_custom) == len(colunas):
                    return font_size, self._distribuir_largura_extra(mins, largura_util, pesos_custom)
                larguras = list(mins)
                larguras[-1] += largura_util - sum(larguras)
                return font_size, larguras
            font_size -= 0.5
        mins = self._larguras_minimas_colunas(colunas, dados, FONT_MIN)
        return FONT_MIN, self._ajustar_larguras_pagina(mins, largura_util)

    def _cel(
        self,
        valor: Any,
        font_size: float,
        *,
        header: bool = False,
        center: bool = False,
        bold: bool = False,
    ) -> CelulaLinhaUnica:
        return CelulaLinhaUnica(
            valor,
            font_size=font_size,
            bold=bold or header,
            align=TA_CENTER if (header or center) else TA_LEFT,
            text_color=colors.white if header else colors.black,
        )

    def _cel_professores(self, nomes: list[str], font_size: float) -> CelulaLinhasUnicas:
        return CelulaLinhasUnicas(nomes, font_size=font_size)

    def _cel_turma_gerencial(self, texto: Any, font_alvo: float = 12) -> CelulaLinhaUnica:
        """Célula de turma no PDF gerencial — fonte grande."""
        return CelulaLinhaUnica(_texto_plano(texto), font_size=font_alvo, bold=True)

    def _largura_coluna_turma_gerencial(
        self,
        grupos: list[dict],
        font_turma: float,
        largura_util: float,
    ) -> float:
        """Largura mínima para exibir o nome completo da turma em fonte grande."""
        max_w = self._largura_texto("Turma", "Helvetica-Bold", 7.0)
        for grupo in grupos:
            turma = _texto_plano(grupo.get("turma", ""))
            if turma != "—":
                max_w = max(max_w, self._largura_texto(turma, "Helvetica-Bold", font_turma))
        return min(max(max_w, 0.75 * cm), largura_util * 0.18)

    def _montar_linhas_tabela(
        self,
        colunas: list[tuple[str, str]],
        dados: list[dict],
        font_size: float,
    ) -> list[list[CelulaLinhaUnica]]:
        linhas: list[list[CelulaLinhaUnica]] = [
            [self._cel(label, font_size, header=True) for _, label in colunas],
        ]
        for item in dados:
            linhas.append([
                self._cel(
                    item.get(field, ""),
                    font_size,
                    center=field in CAMPOS_ESTREITOS,
                )
                for field, _ in colunas
            ])
        return linhas

    def _estilo_tabela(self, qtd_colunas: int, qtd_linhas: int) -> TableStyle:
        return TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0078D4")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#C8C6C4")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F2F1")]),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ("LEFTPADDING", (0, 0), (-1, -1), 3),
            ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ])

    def _header_footer(self, canvas, doc):
        canvas.saveState()
        now = now_br()
        w, h = A4
        logo_path = self.settings.base_dir / self.settings.school_logo
        if logo_path.exists():
            try:
                canvas.drawImage(
                    str(logo_path), 2 * cm, h - 2 * cm,
                    width=1.5 * cm, height=1.5 * cm, preserveAspectRatio=True,
                )
            except Exception:
                pass
        canvas.setFont("Helvetica-Bold", 11)
        canvas.drawString(4 * cm, h - 1.5 * cm, self.settings.school_name)
        canvas.setFont("Helvetica", 8)
        canvas.drawString(4 * cm, h - 2 * cm, f"Emitido em {now.strftime('%d/%m/%Y')} às {now.strftime('%H:%M')}")
        canvas.line(2 * cm, h - 2.3 * cm, w - 2 * cm, h - 2.3 * cm)
        canvas.setFont("Helvetica", 7)
        canvas.drawCentredString(
            w / 2, 1 * cm,
            "Secretaria da Educação do Estado de São Paulo - Sistema de Cadastro de Servidores",
        )
        canvas.drawRightString(w - 2 * cm, 1 * cm, f"Página {doc.page}")
        canvas.restoreState()

    def _header_footer_landscape(self, canvas, doc):
        canvas.saveState()
        now = now_br()
        w, h = landscape(A4)
        canvas.setFont("Helvetica-Bold", 10)
        canvas.drawString(LANDSCAPE_MARGIN_LEFT, h - 1.35 * cm, self.settings.school_name)
        canvas.setFont("Helvetica", 7)
        canvas.drawString(
            LANDSCAPE_MARGIN_LEFT, h - 1.75 * cm,
            f"Emitido em {now.strftime('%d/%m/%Y')} às {now.strftime('%H:%M')}",
        )
        canvas.line(
            LANDSCAPE_MARGIN_LEFT, h - 1.95 * cm,
            w - LANDSCAPE_MARGIN_RIGHT, h - 1.95 * cm,
        )
        canvas.setFont("Helvetica", 6)
        canvas.drawCentredString(w / 2, 0.7 * cm, "Secretaria da Educação do Estado de São Paulo")
        canvas.drawRightString(w - LANDSCAPE_MARGIN_RIGHT, 0.7 * cm, f"Página {doc.page}")
        canvas.restoreState()

    def _header_footer_matriz(self, canvas, doc):
        """Cabeçalho/rodapé compacto para matriz pedagógica."""
        canvas.saveState()
        now = now_br()
        w, h = landscape(A4)
        canvas.setFont("Helvetica-Bold", 9)
        canvas.drawString(MATRIZ_MARGIN_LEFT, h - 1.1 * cm, self.settings.school_name)
        canvas.setFont("Helvetica", 7)
        canvas.drawString(
            MATRIZ_MARGIN_LEFT, h - 1.55 * cm,
            f"Emitido em {now.strftime('%d/%m/%Y')} às {now.strftime('%H:%M')}",
        )
        canvas.line(MATRIZ_MARGIN_LEFT, h - 1.75 * cm, w - MATRIZ_MARGIN_RIGHT, h - 1.75 * cm)
        canvas.setFont("Helvetica", 6)
        canvas.drawCentredString(w / 2, 0.55 * cm, "Secretaria da Educação do Estado de São Paulo")
        canvas.drawRightString(w - MATRIZ_MARGIN_RIGHT, 0.55 * cm, f"Página {doc.page}")
        canvas.restoreState()
