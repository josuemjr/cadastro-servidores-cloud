"""Constantes globais do sistema."""

from enum import Enum

# Planilha Excel
SHEET_CADASTRO = "Cadastro Servidores"
SHEET_LISTA = "Lista"
HEADER_ROW = 3
MIN_SERVIDOR_ID_DIGITS = 4
DATA_START_ROW = 4
SECTION_ROW = 2


def format_servidor_id(numero: int) -> str:
    """Gera ID SERV-XXXX com largura mínima, expandindo conforme necessário."""
    largura = max(MIN_SERVIDOR_ID_DIGITS, len(str(numero)))
    return f"SERV-{numero:0{largura}d}"

# Mapeamento coluna -> índice (1-based openpyxl)
# Após SEXO: raça/cor, deficiência, escolaridade; demais colunas deslocadas +8
COL = {
    "id_servidor": 2,
    "perfil": 3,
    "nome": 4,
    "rg": 5,
    "dig": 6,
    "cpf": 7,
    "nascimento": 8,
    "idade": 9,
    "sexo": 10,
    "raca_cor": 11,
    "deficiencia": 12,
    "deficiencia_tipo": 13,
    "deficiencia_detalhe": 14,
    "deficiencia_multipla": 15,
    "deficiencia_multipla_descricao": 16,
    "escolaridade_grau": 17,
    "escolaridade_situacao": 18,
    "quadro": 19,
    "cargo_funcao": 20,
    "cat": 21,
    "di": 22,
    "rs_pv": 23,
    "faixa_nivel": 24,
    "tipo": 25,
    "data": 26,
    "escola_sede": 27,
    "acumulacao": 28,
    "jornada": 29,
    "carga_horaria": 30,
    "carga_suplementar": 31,
    "noturno": 32,
    "tipo_atribuicao": 33,
    "disciplina": 34,
    "turma": 35,
    "turno": 36,
    "afastamento": 37,
    "funcao": 38,
    "orgao": 39,
    "municipio": 40,
    "celular": 41,
    "email_pessoal": 42,
    "email_microsoft": 43,
    "email_google": 44,
    "contato": 45,
    "parentesco": 46,
    "telefone": 47,
    "contato2": 48,
    "parentesco2": 49,
    "telefone2": 50,
    "observacoes": 51,
}

# Colunas com fórmulas Excel (não sobrescrever com valor estático)
FORMULA_COLUMNS = {"id_servidor", "idade"}

# Campos editáveis pelo sistema
EDITABLE_FIELDS = [k for k in COL if k not in FORMULA_COLUMNS]

# Contatos de emergência (1º e 2º) — sempre processados no formulário
CAMPOS_EMERGENCIA = (
    "contato",
    "parentesco",
    "telefone",
    "contato2",
    "parentesco2",
    "telefone2",
)

# Campos de raça, deficiência e escolaridade
CAMPOS_PESSOAIS_EXTRA = (
    "raca_cor",
    "deficiencia",
    "deficiencia_tipo",
    "deficiencia_detalhe",
    "deficiencia_multipla",
    "deficiencia_multipla_descricao",
    "escolaridade_grau",
    "escolaridade_situacao",
)

FIELD_LABELS = {
    "id_servidor": "ID Servidor",
    "perfil": "Perfil",
    "nome": "Nome",
    "rg": "RG",
    "dig": "Dígito",
    "cpf": "CPF",
    "nascimento": "Nascimento",
    "idade": "Idade",
    "sexo": "Sexo",
    "raca_cor": "Raça/Cor",
    "deficiencia": "Deficiência",
    "deficiencia_tipo": "Tipo de Deficiência",
    "deficiencia_detalhe": "Detalhe da Deficiência",
    "deficiencia_multipla": "Deficiência Múltipla",
    "deficiencia_multipla_descricao": "Descrição da Deficiência Múltipla",
    "escolaridade_grau": "Grau de Escolaridade",
    "escolaridade_situacao": "Situação da Escolaridade",
    "quadro": "Quadro",
    "cargo_funcao": "Cargo/Função",
    "cat": "Categoria",
    "di": "DI",
    "rs_pv": "RS/PV",
    "faixa_nivel": "Faixa/Nível",
    "tipo": "Tipo",
    "data": "Data",
    "escola_sede": "Escola Sede",
    "acumulacao": "Acumulação",
    "jornada": "Jornada",
    "carga_horaria": "Carga Horária",
    "carga_suplementar": "Carga Suplementar",
    "noturno": "Noturno",
    "tipo_atribuicao": "Tipo de Atribuição",
    "disciplina": "Disciplina",
    "turma": "Turma",
    "turno": "Turno",
    "afastamento": "Afastamento",
    "funcao": "Função",
    "orgao": "Órgão",
    "municipio": "Município",
    "celular": "Celular",
    "email_pessoal": "E-mail Pessoal",
    "email_microsoft": "E-mail Microsoft",
    "email_google": "E-mail Google",
    "contato": "Contato Emergência 1",
    "parentesco": "Parentesco 1",
    "telefone": "Telefone 1",
    "contato2": "Contato Emergência 2",
    "parentesco2": "Parentesco 2",
    "telefone2": "Telefone 2",
    "observacoes": "Observações",
}

MESES = [
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
]


class PerfilUsuario(str, Enum):
    ADMINISTRADOR = "administrador"
    GESTAO = "gestao"
    CONSULTA = "consulta"


PERFIL_LABELS = {
    PerfilUsuario.ADMINISTRADOR: "Administrador",
    PerfilUsuario.GESTAO: "Gestão",
    PerfilUsuario.CONSULTA: "Consulta",
}


class OperacaoAuditoria(str, Enum):
    INCLUSAO = "Inclusão"
    ALTERACAO = "Alteração"
    EXCLUSAO = "Exclusão"
    LOGIN = "Login"
    LOGOUT = "Logout"
    EXPORTACAO = "Exportação"


PERMISSOES = {
    PerfilUsuario.ADMINISTRADOR: {
        "consultar", "incluir", "alterar", "excluir",
        "auditoria", "usuarios", "configuracoes", "backup",
    },
    PerfilUsuario.GESTAO: {"consultar", "incluir", "alterar"},
    PerfilUsuario.CONSULTA: {"consultar"},
}

CARGOS_DOCENTES = {
    "PEB-I", "PEB-II", "PEFM", "PDI", "PDI I", "PDI II", "PDI III",
    "PROFESSOR", "PROFESSOR DE ENSINO FUNDAMENTAL", "PROFESSOR DE ENSINO MÉDIO",
}

CARGOS_GERENCIAIS = {
    "DIRETOR DE ESCOLA", "VICE DIRETOR", "VICE-DIRETOR",
    "GERENTE DE ORG. ESCOLAR", "GERENTE DE ORGANIZAÇÃO ESCOLAR",
}

# Campos do cadastro verificados em Pendências (ordem das abas do formulário).
# Excluídos de propósito:
#   id_servidor, idade — gerados pelo sistema
#   dig — parte do RG
#   observacoes — campo livre opcional
#   afastamento — Só "Sim" exige função/órgão/município
#   carga_suplementar, noturno — opcionais
#   email_microsoft, email_google — opcionais (mantém e-mail pessoal)
# Detalhes condicionais são avaliados no ValidacaoService.
# Incluir/alterar no Cadastro NÃO exige estes campos — só o nome e formatos.
# Pendências lista o que falta para completar o registro.
PENDENCIAS_CAMPOS: list[str] = [
    # Dados pessoais
    "perfil",
    "rg",
    "cpf",
    "nascimento",
    "sexo",
    "raca_cor",
    "deficiencia",
    "deficiencia_tipo",
    "deficiencia_detalhe",
    "deficiencia_multipla",
    "deficiencia_multipla_descricao",
    # Escolaridade
    "escolaridade_grau",
    "escolaridade_situacao",
    # Dados funcionais
    "quadro",
    "cargo_funcao",
    "cat",
    "di",
    "rs_pv",
    "faixa_nivel",
    "tipo",
    "data",
    "escola_sede",
    "acumulacao",
    # Jornada
    "jornada",
    "carga_horaria",
    # Atribuição (docentes; turma/disciplina/turno se houver atribuição)
    "tipo_atribuicao",
    "disciplina",
    "turma",
    "turno",
    # Afastamento (só se afastamento = Sim)
    "funcao",
    "orgao",
    "municipio",
    # Contatos essenciais
    "celular",
    "email_pessoal",
    # Emergência — 1º contato
    "contato",
    "parentesco",
    "telefone",
    # Emergência — 2º contato
    "contato2",
    "parentesco2",
    "telefone2",
]

# Campos de atribuição/jornada docente — só para perfil Professor
PENDENCIAS_CAMPOS_DOCENTE = frozenset({
    "carga_horaria",
    "tipo_atribuicao",
    "disciplina",
    "turma",
    "turno",
})

# Exigidos só quando o docente tem atribuição efetiva (não "Sem atribuição")
PENDENCIAS_CAMPOS_COM_ATRIBUICAO = frozenset({
    "disciplina",
    "turma",
    "turno",
})

# Campos de afastamento — só se afastamento = Sim
PENDENCIAS_CAMPOS_AFASTAMENTO = frozenset({
    "funcao",
    "orgao",
    "municipio",
})


# Listas de seleção por módulo do cadastro (disciplina/turma vêm do Pedagógico).
# Inclua novas listas no módulo correspondente — LISTAS_GERENCIADAS é derivado daqui.
LISTAS_MODULOS: list[dict[str, object]] = [
    {
        "id": "pessoais",
        "rotulo": "Dados Pessoais",
        "listas": {
            "perfil": "Perfil",
            "sexo": "Sexo",
            "raca_cor": "Raça/Cor",
            "deficiencia_tipo": "Tipo de Deficiência",
            "deficiencia_auditiva": "Deficiência Auditiva",
            "deficiencia_fisica": "Deficiência Física",
            "deficiencia_visual": "Deficiência Visual",
        },
    },
    {
        "id": "escolaridade",
        "rotulo": "Escolaridade",
        "listas": {
            "escolaridade_grau": "Grau de Escolaridade",
            "escolaridade_situacao": "Situação da Escolaridade",
        },
    },
    {
        "id": "funcionais",
        "rotulo": "Dados Funcionais",
        "listas": {
            "quadro": "Quadro",
            "cargo": "Cargo/Função",
            "cat": "Categoria",
            "tipo": "Tipo",
        },
    },
    {
        "id": "jornada",
        "rotulo": "Jornada",
        "listas": {
            "jornada": "Jornada",
        },
    },
    {
        "id": "atribuicao",
        "rotulo": "Atribuição",
        "listas": {
            "tipo_atribuicao": "Tipo de Atribuição",
            "turno": "Turno",
        },
    },
    {
        "id": "emergencia",
        "rotulo": "Emergência",
        "listas": {
            "parentesco": "Parentesco",
        },
    },
    {
        "id": "gerais",
        "rotulo": "Opções gerais",
        "listas": {
            "sim_nao": "Sim/Não",
        },
    },
]

LISTAS_GERENCIADAS: dict[str, str] = {}
for _mod in LISTAS_MODULOS:
    LISTAS_GERENCIADAS.update(_mod["listas"])  # type: ignore[arg-type]


def modulo_da_lista(chave: str) -> str | None:
    """Retorna o id do módulo que contém a lista, ou None."""
    for mod in LISTAS_MODULOS:
        if chave in mod["listas"]:  # type: ignore[operator]
            return str(mod["id"])
    return None

