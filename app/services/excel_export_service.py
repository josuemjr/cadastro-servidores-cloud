"""Exportação do cadastro para planilha Excel no formato original."""

import shutil
import tempfile
import zipfile
from datetime import date, datetime
from pathlib import Path
from typing import Any

import openpyxl
from loguru import logger

from app.core.config import Settings, get_settings
from app.core.constants import (
    COL,
    DATA_START_ROW,
    EDITABLE_FIELDS,
    FIELD_LABELS,
    HEADER_ROW,
    LISTAS_GERENCIADAS,
    SECTION_ROW,
    SHEET_CADASTRO,
    SHEET_LISTA,
)
from app.services.lista_service import get_lista_service, header_para_chave
from app.services.pedagogico_service import PedagogicoService
from app.core.formatters import formatar_cpf

# Seções da linha 2 (colunas alinhadas ao modelo legado)
_SECOES_CADASTRO = {
    2: "DADOS PESSOAIS",
    17: "ESCOLARIDADE",
    19: "DADOS FUNCIONAIS",
    28: "JORNADA / CARGA HORÁRIA",
    33: "ATRIBUIÇÃO",
    37: "AFASTAMENTOS",
    41: "CONTATOS",
    45: "EMERGÊNCIA",
    51: "COMPLEMENTO",
}


class ExcelExportService:
    """Gera planilha Excel a partir dos dados JSON."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()

    @staticmethod
    def _value_to_cell(value: Any) -> Any:
        if value is None or value == "":
            return None
        if isinstance(value, datetime):
            return value
        if isinstance(value, date):
            return datetime.combine(value, datetime.min.time())
        return value

    @staticmethod
    def _preparar_aba_cadastro(ws, total_servidores: int) -> None:
        """Remove tabela Excel e filtros que corrompem o arquivo ao salvar com openpyxl."""
        if ws.tables:
            ws.tables.clear()
        ws.auto_filter.ref = None
        ultima_linha = max(DATA_START_ROW + total_servidores, ws.max_row)
        for row in range(DATA_START_ROW, ultima_linha + 1):
            for col in COL.values():
                ws.cell(row, col).value = None

    def _preencher_cadastro(self, wb: openpyxl.Workbook) -> int:
        ws = wb[SHEET_CADASTRO]
        from app.services.servidor_service import get_servidor_service

        servidores = get_servidor_service().get_all(apenas_ativos=False)
        self._garantir_estrutura_planilha(ws)
        self._preparar_aba_cadastro(ws, len(servidores))

        for i, srv in enumerate(servidores):
            row = DATA_START_ROW + i
            for field in EDITABLE_FIELDS:
                valor = getattr(srv, field, None)
                if field == "cpf" and valor:
                    valor = formatar_cpf(valor)
                ws.cell(row, COL[field]).value = self._value_to_cell(valor)
            ws.cell(row, COL["id_servidor"]).value = srv.id_servidor
            ws.cell(row, COL["idade"]).value = srv.idade

        return len(servidores)

    @staticmethod
    def _garantir_estrutura_planilha(ws) -> None:
        """Garante colunas de raça/deficiência/escolaridade e emergência."""
        from openpyxl.utils import get_column_letter

        def hdr(col: int) -> str:
            return str(ws.cell(3, col).value or "").strip().upper()

        # Inserir 8 colunas após SEXO se ainda não existirem
        h11 = hdr(11)
        if "RAÇA" not in h11 and "RACA" not in h11 and h11 in {"QUADRO", ""}:
            for rng in list(ws.merged_cells.ranges):
                if rng.min_col <= 55:
                    try:
                        ws.unmerge_cells(str(rng))
                    except ValueError:
                        pass
            ws.insert_cols(11, amount=8)

        for col in range(2, 52):
            try:
                ws.cell(SECTION_ROW, col).value = None
            except AttributeError:
                pass
        for col, texto in _SECOES_CADASTRO.items():
            ws.cell(SECTION_ROW, col).value = texto

        headers = {
            11: "RAÇA/COR",
            12: "DEFICIÊNCIA",
            13: "TIPO DEFICIÊNCIA",
            14: "DETALHE DEFICIÊNCIA",
            15: "DEFICIÊNCIA MÚLTIPLA",
            16: "DESC. DEF. MÚLTIPLA",
            17: "ESCOLARIDADE GRAU",
            18: "ESCOLARIDADE SITUAÇÃO",
            45: "CONTATO",
            46: "PARENTESCO",
            47: "TELEFONE",
            48: "CONTATO 2",
            49: "PARENTESCO 2",
            50: "TELEFONE 2",
            51: "OBSERVAÇÕES",
        }
        for col, texto in headers.items():
            ws.cell(HEADER_ROW, col).value = texto
        for col in range(11, 19):
            ws.column_dimensions[get_column_letter(col)].width = 16

    def _criar_workbook_basico(self) -> openpyxl.Workbook:
        """Cria planilha mínima a partir de constants (sem modelo .xlsx)."""
        from openpyxl.utils import get_column_letter

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = SHEET_CADASTRO
        for col, texto in _SECOES_CADASTRO.items():
            ws.cell(SECTION_ROW, col).value = texto
        for field, col in COL.items():
            label = FIELD_LABELS.get(field, field).upper()
            ws.cell(HEADER_ROW, col).value = label
            ws.column_dimensions[get_column_letter(col)].width = 14

        ws_lista = wb.create_sheet(SHEET_LISTA)
        colunas_lista = list(LISTAS_GERENCIADAS.items()) + [
            ("disciplina", "Disciplina"),
            ("turma", "Turma"),
        ]
        for i, (_chave, rotulo) in enumerate(colunas_lista, start=1):
            ws_lista.cell(1, i).value = rotulo
            ws_lista.column_dimensions[get_column_letter(i)].width = 18
        return wb

    def _preencher_listas(self, wb: openpyxl.Workbook) -> None:
        if SHEET_LISTA not in wb.sheetnames:
            return
        ws = wb[SHEET_LISTA]
        listas = get_lista_service().get_all()
        ped = PedagogicoService()
        disciplinas = list(ped.get_disciplinas())
        turmas = [t["nome"] for t in ped.get_turmas_registros()]

        headers: dict[int, str] = {}
        for col in range(1, ws.max_column + 1):
            h = ws.cell(1, col).value
            if h:
                headers[col] = str(h).strip()

        rotulo_para_chave = {v: k for k, v in LISTAS_GERENCIADAS.items()}
        col_por_chave: dict[str, int] = {}
        for col, header in headers.items():
            chave = header_para_chave(header)
            if chave:
                col_por_chave[chave] = col
            elif header in rotulo_para_chave:
                col_por_chave[rotulo_para_chave[header]] = col
            elif header.strip().lower() in ("disciplina", "turma"):
                col_por_chave[header.strip().lower()] = col

        dados_por_col: dict[int, list[str]] = {}
        for chave, col in col_por_chave.items():
            if chave in ("disciplina", "turma"):
                continue
            dados_por_col[col] = list(listas.get(chave, []))

        if "disciplina" in col_por_chave:
            merged = list(dict.fromkeys(disciplinas))
            dados_por_col[col_por_chave["disciplina"]] = merged

        if "turma" in col_por_chave:
            dados_por_col[col_por_chave["turma"]] = turmas

        max_linhas = max((len(v) for v in dados_por_col.values()), default=0)

        for row in range(2, max(ws.max_row, max_linhas + 1) + 1):
            for col in headers:
                ws.cell(row, col).value = None

        for col, valores in dados_por_col.items():
            for i, val in enumerate(valores):
                ws.cell(2 + i, col).value = val

    @staticmethod
    def _validar_arquivo_xlsx(caminho: Path) -> None:
        with zipfile.ZipFile(caminho) as zf:
            if "xl/tables/table1.xml" in zf.namelist():
                raise RuntimeError("Exportação Excel inválida: tabela estrutural remanescente")
        wb = openpyxl.load_workbook(caminho, read_only=True, data_only=True)
        wb.close()

    def gerar_arquivo(self, destino: Path) -> Path:
        """Gera planilha Excel no destino informado (usa modelo se existir)."""
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mktemp(suffix=".xlsx"))
        template = self.settings.excel_path
        try:
            if template.exists():
                shutil.copy2(template, tmp)
                wb = openpyxl.load_workbook(tmp, data_only=False)
            else:
                wb = self._criar_workbook_basico()
            total = self._preencher_cadastro(wb)
            self._preencher_listas(wb)
            wb.save(tmp)
            wb.close()
            self._validar_arquivo_xlsx(tmp)
            shutil.move(str(tmp), str(destino))
        except Exception:
            tmp.unlink(missing_ok=True)
            raise
        logger.info(f"Excel exportado: {destino.name} ({total} servidores)")
        return destino

    def gerar_bytes(self) -> bytes:
        import tempfile

        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
            path = Path(tmp.name)
        try:
            self.gerar_arquivo(path)
            return path.read_bytes()
        finally:
            path.unlink(missing_ok=True)
