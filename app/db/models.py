"""Modelos SQLAlchemy — mapeamento 1:1 dos antigos stores JSON."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.timeutil import format_br
from app.db.base import Base


class ServidorRow(Base):
    __tablename__ = "servidores"

    id_servidor: Mapped[str] = mapped_column(String(32), primary_key=True)
    perfil: Mapped[str | None] = mapped_column(String(64), nullable=True)
    nome: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    rg: Mapped[str | None] = mapped_column(String(64), nullable=True)
    dig: Mapped[str | None] = mapped_column(String(8), nullable=True)
    cpf: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    cpf_digitos: Mapped[str | None] = mapped_column(String(11), nullable=True, index=True)
    nascimento: Mapped[date | None] = mapped_column(Date, nullable=True)
    sexo: Mapped[str | None] = mapped_column(String(32), nullable=True)
    raca_cor: Mapped[str | None] = mapped_column(String(64), nullable=True)
    deficiencia: Mapped[str | None] = mapped_column(String(16), nullable=True)
    deficiencia_tipo: Mapped[str | None] = mapped_column(String(64), nullable=True)
    deficiencia_detalhe: Mapped[str | None] = mapped_column(Text, nullable=True)
    deficiencia_multipla: Mapped[str | None] = mapped_column(String(16), nullable=True)
    deficiencia_multipla_descricao: Mapped[str | None] = mapped_column(Text, nullable=True)
    escolaridade_grau: Mapped[str | None] = mapped_column(String(128), nullable=True)
    escolaridade_situacao: Mapped[str | None] = mapped_column(String(128), nullable=True)
    quadro: Mapped[str | None] = mapped_column(String(64), nullable=True)
    cargo_funcao: Mapped[str | None] = mapped_column(String(128), nullable=True)
    cat: Mapped[str | None] = mapped_column(String(32), nullable=True)
    di: Mapped[str | None] = mapped_column(String(64), nullable=True)
    rs_pv: Mapped[str | None] = mapped_column(String(64), nullable=True)
    faixa_nivel: Mapped[str | None] = mapped_column(String(64), nullable=True)
    tipo: Mapped[str | None] = mapped_column(String(64), nullable=True)
    data: Mapped[date | None] = mapped_column(Date, nullable=True)
    escola_sede: Mapped[str | None] = mapped_column(String(255), nullable=True)
    acumulacao: Mapped[str | None] = mapped_column(String(16), nullable=True)
    jornada: Mapped[str | None] = mapped_column(String(64), nullable=True)
    carga_horaria: Mapped[str | None] = mapped_column(String(32), nullable=True)
    carga_suplementar: Mapped[str | None] = mapped_column(String(32), nullable=True)
    noturno: Mapped[str | None] = mapped_column(String(32), nullable=True)
    tipo_atribuicao: Mapped[str | None] = mapped_column(String(128), nullable=True)
    disciplina: Mapped[str | None] = mapped_column(String(128), nullable=True)
    turma: Mapped[str | None] = mapped_column(String(128), nullable=True)
    turno: Mapped[str | None] = mapped_column(String(64), nullable=True)
    afastamento: Mapped[str | None] = mapped_column(String(16), nullable=True)
    funcao: Mapped[str | None] = mapped_column(String(128), nullable=True)
    orgao: Mapped[str | None] = mapped_column(String(128), nullable=True)
    municipio: Mapped[str | None] = mapped_column(String(128), nullable=True)
    celular: Mapped[str | None] = mapped_column(String(32), nullable=True)
    email_pessoal: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email_microsoft: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email_google: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contato: Mapped[str | None] = mapped_column(String(255), nullable=True)
    parentesco: Mapped[str | None] = mapped_column(String(64), nullable=True)
    telefone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    contato2: Mapped[str | None] = mapped_column(String(255), nullable=True)
    parentesco2: Mapped[str | None] = mapped_column(String(64), nullable=True)
    telefone2: Mapped[str | None] = mapped_column(String(32), nullable=True)
    observacoes: Mapped[str | None] = mapped_column(Text, nullable=True)
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)

    def to_dict(self) -> dict[str, Any]:
        return {c.name: getattr(self, c.name) for c in self.__table__.columns}


class ListaItem(Base):
    __tablename__ = "listas"
    __table_args__ = (UniqueConstraint("chave", "valor", name="uq_lista_chave_valor"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chave: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    valor: Mapped[str] = mapped_column(String(255), nullable=False)
    ordem: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class UsuarioRow(Base):
    __tablename__ = "usuarios"

    username: Mapped[str] = mapped_column(String(64), primary_key=True)
    nome: Mapped[str] = mapped_column(String(255), nullable=False)
    perfil: Mapped[str] = mapped_column(String(32), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    def to_dict(self) -> dict[str, Any]:
        return {
            "username": self.username,
            "nome": self.nome,
            "perfil": self.perfil,
            "password_hash": self.password_hash,
            "ativo": self.ativo,
        }


class PedagogicoTurma(Base):
    __tablename__ = "pedagogico_turmas"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    nome: Mapped[str] = mapped_column(String(128), nullable=False)
    turno: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "nome": self.nome, "turno": self.turno, "ativo": self.ativo}


class PedagogicoDisciplina(Base):
    __tablename__ = "pedagogico_disciplinas"

    nome: Mapped[str] = mapped_column(String(128), primary_key=True)
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    padrao: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)


class PedagogicoAtribuicao(Base):
    __tablename__ = "pedagogico_atribuicoes"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    turma_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    turma: Mapped[str | None] = mapped_column(String(128), nullable=True)
    disciplina: Mapped[str | None] = mapped_column(String(128), nullable=True)
    id_servidor: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    professor: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "turma_id": self.turma_id,
            "turma": self.turma,
            "disciplina": self.disciplina,
            "id_servidor": self.id_servidor,
            "professor": self.professor,
            "ativo": self.ativo,
        }


class ProtocoloSeiRow(Base):
    __tablename__ = "protocolo_sei"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tipo: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    n_registro_sei: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    data: Mapped[date | None] = mapped_column(Date, nullable=True)
    assunto: Mapped[str | None] = mapped_column(Text, nullable=True)
    interessado: Mapped[str | None] = mapped_column(String(255), nullable=True)
    destinatario: Mapped[str | None] = mapped_column(String(255), nullable=True)
    origem: Mapped[str | None] = mapped_column(String(255), nullable=True)
    observacoes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="Pendente")
    conclusao: Mapped[date | None] = mapped_column(Date, nullable=True)
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)

    def to_dict(self) -> dict[str, Any]:
        d = {
            "id": self.id,
            "n_registro_sei": self.n_registro_sei,
            "data": self.data.isoformat() if self.data else None,
            "assunto": self.assunto,
            "interessado": self.interessado,
            "observacoes": self.observacoes,
            "status": self.status,
            "conclusao": self.conclusao.isoformat() if self.conclusao else None,
        }
        if self.tipo == "enviados":
            d["destinatario"] = self.destinatario
        else:
            d["origem"] = self.origem
        return d


class ProntuarioFuncionalRow(Base):
    __tablename__ = "prontuario_funcional"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tipo: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    nome: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    cpf: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    cargo_funcao: Mapped[str | None] = mapped_column(String(128), nullable=True)
    unidade_escolar: Mapped[str | None] = mapped_column(String(255), nullable=True)
    motivo: Mapped[str | None] = mapped_column(String(128), nullable=True)
    a_partir_de: Mapped[str | None] = mapped_column(String(32), nullable=True)
    observacoes: Mapped[str | None] = mapped_column(Text, nullable=True)
    usuario: Mapped[str | None] = mapped_column(String(64), nullable=True)
    criado_em: Mapped[str | None] = mapped_column(String(32), nullable=True)
    atualizado_em: Mapped[str | None] = mapped_column(String(32), nullable=True)
    atualizado_por: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="registrado")
    confirmado_em: Mapped[str | None] = mapped_column(String(32), nullable=True)
    confirmado_por: Mapped[str | None] = mapped_column(String(64), nullable=True)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "nome": self.nome,
            "cpf": self.cpf,
            "cargo_funcao": self.cargo_funcao,
            "unidade_escolar": self.unidade_escolar,
            "motivo": self.motivo,
            "a_partir_de": self.a_partir_de or "",
            "observacoes": self.observacoes,
            "usuario": self.usuario,
            "criado_em": self.criado_em,
            "atualizado_em": self.atualizado_em,
            "atualizado_por": self.atualizado_por,
            "status": self.status,
            "confirmado_em": self.confirmado_em,
            "confirmado_por": self.confirmado_por,
        }


class VantagensAts(Base):
    __tablename__ = "vantagens_ats"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)

    def to_dict(self) -> dict[str, Any]:
        data = dict(self.payload or {})
        data["id"] = self.id
        return data


class VantagensLp(Base):
    __tablename__ = "vantagens_lp"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)

    def to_dict(self) -> dict[str, Any]:
        data = dict(self.payload or {})
        data["id"] = self.id
        return data


class VantagensIntercorrencia(Base):
    __tablename__ = "vantagens_intercorrencias"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class VantagensHistoricoCalculo(Base):
    __tablename__ = "vantagens_historico_calculo"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class VantagensParametros(Base):
    __tablename__ = "vantagens_parametros"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    ats_anos: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    lp_anos: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    limiar_alerta_dias: Mapped[int] = mapped_column(Integer, nullable=False, default=90)
    tipos_ocorrencia: Mapped[list | None] = mapped_column(JSONB, nullable=True)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ats_anos": self.ats_anos,
            "lp_anos": self.lp_anos,
            "limiar_alerta_dias": self.limiar_alerta_dias,
        }


class EstoqueCategoria(Base):
    """Categorias do estoque escolar (Limpeza, Merenda, Didático…)."""

    __tablename__ = "estoque_categorias"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    nome: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "nome": self.nome, "ativo": bool(self.ativo)}


class EstoqueFornecedor(Base):
    """Fornecedores de materiais / merenda."""

    __tablename__ = "estoque_fornecedores"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    nome: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "nome": self.nome, "ativo": bool(self.ativo)}


class ProdutoEstoque(Base):
    """Item do estoque escolar (consumo, merenda ou permanente)."""

    __tablename__ = "estoque_produtos"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    # codigo_interno da escola — mantém nome "sku" por compatibilidade
    sku: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    codigo_barras: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    nome: Mapped[str] = mapped_column(String(255), nullable=False)
    descricao: Mapped[str | None] = mapped_column(Text, nullable=True)
    categoria_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    tipo_item: Mapped[str] = mapped_column(String(32), nullable=False, default="consumo", index=True)
    unidade_medida: Mapped[str] = mapped_column(String(32), nullable=False, default="Unidade")
    quantidade_atual: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quantidade_minima: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estoque_maximo: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    localizacao_fisica: Mapped[str | None] = mapped_column(String(255), nullable=True)
    lote: Mapped[str | None] = mapped_column(String(64), nullable=True)
    data_validade: Mapped[date | None] = mapped_column(Date, nullable=True)
    data_fabricacao: Mapped[date | None] = mapped_column(Date, nullable=True)
    fornecedor_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    preco_custo: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    preco_venda: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    origem_recurso: Mapped[str | None] = mapped_column(String(64), nullable=True)
    usuario_cadastro: Mapped[str | None] = mapped_column(String(64), nullable=True)
    usuario_alteracao: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    def to_dict(self) -> dict[str, Any]:
        qtd = int(self.quantidade_atual)
        minimo = int(self.quantidade_minima)
        maximo = int(self.estoque_maximo or 0)
        alerta_min = qtd <= minimo
        alerta_max = maximo > 0 and qtd > maximo
        return {
            "id": self.id,
            "sku": self.sku,
            "codigo_interno": self.sku,
            "codigo_barras": self.codigo_barras,
            "nome": self.nome,
            "descricao": self.descricao,
            "categoria_id": self.categoria_id,
            "tipo_item": self.tipo_item or "consumo",
            "unidade_medida": self.unidade_medida or "Unidade",
            "quantidade_atual": qtd,
            "quantidade_minima": minimo,
            "estoque_maximo": maximo,
            "localizacao_fisica": self.localizacao_fisica,
            "lote": self.lote,
            "data_validade": self.data_validade.isoformat() if self.data_validade else None,
            "data_fabricacao": self.data_fabricacao.isoformat() if self.data_fabricacao else None,
            "fornecedor_id": self.fornecedor_id,
            "preco_custo": float(self.preco_custo or 0),
            "preco_venda": float(self.preco_venda or 0),
            "origem_recurso": self.origem_recurso,
            "usuario_cadastro": self.usuario_cadastro,
            "usuario_alteracao": self.usuario_alteracao,
            "ativo": bool(self.ativo),
            "alerta_estoque": alerta_min,
            "alerta_maximo": alerta_max,
            "criado_em": self.created_at.isoformat() if self.created_at else None,
            "atualizado_em": self.updated_at.isoformat() if self.updated_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class EstoqueMovimento(Base):
    """Histórico de entradas e saídas — única via oficial de alterar saldo."""

    __tablename__ = "estoque_movimentos"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    produto_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    tipo: Mapped[str] = mapped_column(String(16), nullable=False)  # entrada | saida
    quantidade: Mapped[int] = mapped_column(Integer, nullable=False)
    quantidade_anterior: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quantidade_nova: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    numero_nota_fiscal: Mapped[str | None] = mapped_column(String(64), nullable=True)
    motivo: Mapped[str | None] = mapped_column(String(128), nullable=True)
    observacao: Mapped[str | None] = mapped_column(Text, nullable=True)
    usuario: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    def to_dict(self) -> dict[str, Any]:
        # Exibição amigável (padrão dos demais módulos: dd/mm/YYYY HH:MM:SS)
        if self.created_at:
            criado = format_br(self.created_at)
        else:
            criado = None
        return {
            "id": self.id,
            "produto_id": self.produto_id,
            "tipo": self.tipo,
            "quantidade": int(self.quantidade),
            "quantidade_anterior": int(self.quantidade_anterior),
            "quantidade_nova": int(self.quantidade_nova),
            "numero_nota_fiscal": self.numero_nota_fiscal,
            "motivo": self.motivo,
            "observacao": self.observacao,
            "usuario": self.usuario,
            "criado_em": criado,
            "created_at": criado,
        }


class BancoHorasConta(Base):
    __tablename__ = "banco_horas_contas"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    cpf: Mapped[str] = mapped_column(String(20), nullable=False, unique=True, index=True)
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)

    def to_dict(self) -> dict[str, Any]:
        data = dict(self.payload or {})
        data["id"] = self.id
        data["cpf"] = self.cpf
        data["ativo"] = self.ativo
        return data


class BancoHorasMovimento(Base):
    __tablename__ = "banco_horas_movimentos"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    cpf: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)

    def to_dict(self) -> dict[str, Any]:
        data = dict(self.payload or {})
        data["id"] = self.id
        data["cpf"] = self.cpf
        data["ativo"] = self.ativo
        return data


class ServidorMeta(Base):
    __tablename__ = "servidores_meta"

    id_servidor: Mapped[str] = mapped_column(String(32), primary_key=True)
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class BackupMeta(Base):
    __tablename__ = "backup_meta"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    excel_pendente: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ultimo_excel_em: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sei_pendente: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ultimo_sei_em: Mapped[str | None] = mapped_column(String(64), nullable=True)

    def to_dict(self) -> dict[str, Any]:
        return {
            "excel_pendente": self.excel_pendente,
            "ultimo_excel_em": self.ultimo_excel_em,
            "sei_pendente": self.sei_pendente,
            "ultimo_sei_em": self.ultimo_sei_em,
        }


class ContagemTempo(Base):
    """Ficha de contagem de tempo por servidor (payload com períodos e resultado)."""

    __tablename__ = "contagem_tempo"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    id_servidor: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    cpf: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)

    def to_dict(self) -> dict[str, Any]:
        data = dict(self.payload or {})
        data["id"] = self.id
        data["id_servidor"] = self.id_servidor
        data["cpf"] = self.cpf
        data["ativo"] = self.ativo
        return data


class ContagemHistoricoCalculo(Base):
    """Snapshot versionado do resultado da contagem (memória de cálculo)."""

    __tablename__ = "contagem_historico_calculo"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ficha_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)

    def to_dict(self) -> dict[str, Any]:
        data = dict(self.payload or {})
        data["id"] = self.id
        data["ficha_id"] = self.ficha_id
        return data


class ContagemRegra(Base):
    """Versão de regras de contagem (rascunho / ativa / arquivada) com config JSONB."""

    __tablename__ = "contagem_regras"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    versao: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="rascunho", index=True)
    configuracao: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    criado_por: Mapped[str | None] = mapped_column(String(64), nullable=True)
    atualizado_por: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ativado_por: Mapped[str | None] = mapped_column(String(64), nullable=True)
    criado_em: Mapped[str | None] = mapped_column(String(32), nullable=True)
    atualizado_em: Mapped[str | None] = mapped_column(String(32), nullable=True)
    ativado_em: Mapped[str | None] = mapped_column(String(32), nullable=True)
    observacoes: Mapped[str | None] = mapped_column(Text, nullable=True)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "versao": self.versao,
            "status": self.status,
            "configuracao": dict(self.configuracao or {}),
            "criado_por": self.criado_por,
            "atualizado_por": self.atualizado_por,
            "ativado_por": self.ativado_por,
            "criado_em": self.criado_em,
            "atualizado_em": self.atualizado_em,
            "ativado_em": self.ativado_em,
            "observacoes": self.observacoes or "",
        }


class AuditoriaRow(Base):
    __tablename__ = "auditoria"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    data: Mapped[str | None] = mapped_column(String(16), nullable=True)
    hora: Mapped[str | None] = mapped_column(String(16), nullable=True)
    usuario: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    operacao: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    registro: Mapped[str | None] = mapped_column(String(255), nullable=True)
    campo_alterado: Mapped[str | None] = mapped_column(String(128), nullable=True)
    valor_anterior: Mapped[str | None] = mapped_column(Text, nullable=True)
    valor_novo: Mapped[str | None] = mapped_column(Text, nullable=True)
    detalhes: Mapped[str | None] = mapped_column(Text, nullable=True)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "data": self.data,
            "hora": self.hora,
            "usuario": self.usuario,
            "ip": self.ip,
            "operacao": self.operacao,
            "registro": self.registro,
            "campo_alterado": self.campo_alterado,
            "valor_anterior": self.valor_anterior,
            "valor_novo": self.valor_novo,
            "detalhes": self.detalhes,
        }
