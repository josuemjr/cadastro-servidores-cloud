"""Testes do cálculo centralizado de idades."""

from datetime import date

import pytest

from app.models.servidor import Servidor
from app.services.aniversariante_service import AniversarianteService, MES_ATUAL, MES_TODOS
from app.services.idade_service import (
    calcular_idade_atual,
    calcular_idade_proximo_aniversario,
    calcular_idades,
    dias_ate_proximo_aniversario,
    proximo_aniversario,
    servidor_para_aniversariante,
)

REF = date(2026, 7, 9)  # 09/07/2026


class TestCalcularIdades:
    def test_aniversario_ainda_nao_passou_este_mes(self):
        # Nascido 10/07/1981 — aniversário amanhã
        idades = calcular_idades(date(1981, 7, 10), REF)
        assert idades.atual == 44
        assert idades.completar == 45

    def test_aniversario_ja_passou_este_mes(self):
        # Nascido 05/07/1981 — próximo aniversário em 2027
        idades = calcular_idades(date(1981, 7, 5), REF)
        assert idades.atual == 45
        assert idades.completar == 46

    def test_aniversario_hoje(self):
        idades = calcular_idades(date(1981, 7, 9), REF)
        assert idades.atual == 45
        assert idades.completar == 45

    def test_mes_ja_passou_no_ano(self):
        # Janeiro — próximo aniversário em janeiro/2027
        idades = calcular_idades(date(1970, 1, 16), REF)
        assert idades.atual == 56
        assert idades.completar == 57

    def test_mes_futuro_no_ano(self):
        # Agosto ainda não chegou em 2026
        idades = calcular_idades(date(1980, 8, 20), REF)
        assert idades.atual == 45
        assert idades.completar == 46

    def test_karin_julho_1(self):
        """Caso real: aniversário já passou no mês atual."""
        idades = calcular_idades(date(1971, 7, 1), REF)
        assert idades.atual == 55
        assert idades.completar == 56

    def test_sem_nascimento(self):
        assert calcular_idades(None) is None

    def test_proximo_aniversario_29_fevereiro(self):
        nasc = date(2000, 2, 29)
        prox = proximo_aniversario(nasc, date(2025, 3, 1))
        assert prox == date(2026, 2, 28)

    def test_dias_faltam_hoje(self):
        assert dias_ate_proximo_aniversario(date(1981, 7, 9), REF) == 0

    def test_dias_faltam_amanha(self):
        assert dias_ate_proximo_aniversario(date(1981, 7, 10), REF) == 1

    def test_dias_faltam_ja_passou(self):
        # 05/07 já passou → próximo em 2027-07-05
        assert dias_ate_proximo_aniversario(date(1981, 7, 5), REF) == 361


class TestServidorParaAniversariante:
    def test_servidor_ativo(self):
        srv = Servidor(
            row_index=1,
            nome="TESTE",
            nascimento=date(1956, 7, 10),
            ativo=True,
        )
        item = servidor_para_aniversariante(srv, REF)
        assert item["idade_atual"] == 69
        assert item["idade_completar"] == 70
        assert item["ano_completar"] == 2026
        assert item["completar_exibicao"] == "70 em 2026"
        assert item["dias_faltam"] == 1

    def test_servidor_inativo_excluido(self):
        srv = Servidor(
            row_index=1,
            nome="INATIVO",
            nascimento=date(1980, 1, 1),
            ativo=False,
        )
        assert servidor_para_aniversariante(srv, REF) is None


class TestAniversarianteService:
    def test_todos_servidores_com_idade_valida(self):
        service = AniversarianteService()
        dados = service.listar(MES_TODOS, referencia=REF)
        assert len(dados) > 0
        for item in dados:
            assert item["idade_completar"] >= item["idade_atual"]
            assert item["idade_completar"] - item["idade_atual"] in (0, 1)
            assert item["ano_completar"] >= REF.year
            assert item["completar_exibicao"] == f"{item['idade_completar']} em {item['ano_completar']}"

    def test_todos_servidores_batem_com_calculo(self):
        service = AniversarianteService()
        dados = service.listar(MES_TODOS, referencia=REF)
        for item in dados:
            nasc = date(REF.year - item["idade_completar"], item["mes_num"], item["dia"])
            # Ajusta ano de nascimento pelo completar do próximo aniversário
            for ano in range(REF.year - 80, REF.year):
                try:
                    nasc = date(ano, item["mes_num"], item["dia"])
                except ValueError:
                    nasc = date(ano, item["mes_num"], 28)
                esperado = calcular_idades(nasc, REF)
                if esperado and esperado.atual == item["idade_atual"]:
                    assert esperado.completar == item["idade_completar"]
                    break

    def test_mes_atual_somente_mes_correto(self):
        service = AniversarianteService()
        dados = service.listar(MES_ATUAL, referencia=REF)
        for item in dados:
            assert item["mes_num"] == REF.month

    def test_mes_especifico(self):
        service = AniversarianteService()
        dados = service.listar(1, referencia=REF)
        for item in dados:
            assert item["mes_num"] == 1
            assert item["idade_completar"] == item["idade_atual"] + 1

    def test_integracao_excel_todos_ativos(self):
        from app.services.servidor_service import get_servidor_service

        servidores = get_servidor_service()
        service = AniversarianteService(servidores)
        ativos_com_nasc = [
            s for s in servidores.get_all(apenas_ativos=True) if s.nascimento
        ]
        dados = service.listar(MES_TODOS, referencia=REF)
        assert len(dados) == len(ativos_com_nasc)
