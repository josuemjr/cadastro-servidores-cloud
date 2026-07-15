"""Serviço de geração de PDFs com ReportLab (composição modular)."""

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet

from app.core.config import get_settings

from .ficha import FichaMixin
from .gerencial import GerencialMixin
from .layout import LayoutMixin
from .matriz import MatrizMixin
from .relatorio import RelatorioMixin


class PDFService(
    LayoutMixin,
    RelatorioMixin,
    FichaMixin,
    MatrizMixin,
    GerencialMixin,
):
    """Gera PDFs profissionais institucionais com tabelas enquadradas."""

    def __init__(self):
        self.settings = get_settings()
        self.styles = getSampleStyleSheet()
        self.title_style = ParagraphStyle(
            "CustomTitle",
            parent=self.styles["Heading1"],
            fontSize=13,
            alignment=TA_CENTER,
            spaceAfter=6,
        )
        self.subtitle_style = ParagraphStyle(
            "CustomSubtitle",
            parent=self.styles["Normal"],
            fontSize=10,
            alignment=TA_CENTER,
            textColor=colors.grey,
        )
