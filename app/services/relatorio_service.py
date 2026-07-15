"""Prepara dados para exportação PDF dos módulos."""

from app.core.formatters import formatar_linha_servidor
from app.models.relatorios import RelatorioConfig
from app.services.aniversariante_service import AniversarianteService, MES_ATUAL
from app.services.pedagogico_service import PedagogicoService
from app.services.servidor_service import get_servidor_service
from app.services.validacao_service import ValidacaoService


class RelatorioService:
    """Monta RelatorioConfig para PDFs exportados em cada módulo."""

    def __init__(self):
        self.servidores = get_servidor_service()
        self.aniversariantes_svc = AniversarianteService(self.servidores)
        self.validacao = ValidacaoService(self.servidores)

    def livro_ponto(self, tipo: str = "todos") -> RelatorioConfig:
        # get_all com cache TTL — reutilizado entre HTML e PDF no mesmo minuto
        servidores = self.servidores.get_all()
        if tipo == "funcionarios":
            servidores = [s for s in servidores if s.is_funcionario]
            colunas = [
                ("nome", "Nome"), ("rg", "RG"), ("cpf", "CPF"), ("cargo_funcao", "Cargo/Função"),
                ("cat", "Cat."), ("faixa_nivel", "Faixa/Nível"), ("jornada", "Jornada"),
                ("carga_horaria", "C.H."), ("noturno", "Noturno"),
                ("turno", "Turno"), ("escola_sede", "Escola Sede"),
            ]
            larguras = [3, 1.2, 1.5, 2.5, 0.8, 1.2, 1, 0.8, 0.8, 1, 2]
        elif tipo == "docentes":
            servidores = [s for s in servidores if s.is_docente]
            colunas = [
                ("nome", "Nome"), ("rg", "RG"), ("cpf", "CPF"), ("cargo_funcao", "Cargo/Função"),
                ("cat", "Cat."), ("faixa_nivel", "Faixa/Nível"), ("jornada", "Jornada"),
                ("carga_horaria", "C.H."), ("carga_suplementar", "C.S."), ("noturno", "Noturno"),
                ("tipo_atribuicao", "Atribuição"), ("disciplina", "Disciplina"),
                ("turma", "Turma"), ("turno", "Turno"), ("escola_sede", "Escola Sede"),
            ]
            larguras = [3, 1.2, 1.5, 2.5, 0.8, 1.2, 1, 0.8, 0.8, 0.8, 1.5, 2, 0.8, 0.8, 2]
        else:
            colunas = [
                ("nome", "Nome"), ("rg", "RG"), ("cpf", "CPF"), ("cargo_funcao", "Cargo/Função"),
                ("cat", "Cat."), ("faixa_nivel", "Faixa/Nível"), ("jornada", "Jornada"),
                ("carga_horaria", "C.H."), ("carga_suplementar", "C.S."), ("noturno", "Noturno"),
                ("tipo_atribuicao", "Atribuição"), ("disciplina", "Disciplina"),
                ("turma", "Turma"), ("turno", "Turno"), ("escola_sede", "Escola Sede"),
            ]
            larguras = [3, 1.2, 1.5, 2.5, 0.8, 1.2, 1, 0.8, 0.8, 0.8, 1.5, 2, 0.8, 0.8, 2]
        return RelatorioConfig(
            titulo=f"Livro Ponto - {tipo.title()}",
            orientacao="landscape",
            colunas=colunas,
            dados=[
                formatar_linha_servidor(s.to_dict(), incluir_rg=True)
                for s in servidores
            ],
            larguras_peso=larguras,
        )

    def gerencial(self) -> RelatorioConfig:
        return RelatorioConfig(
            titulo="Relatório Gerencial — Contato geral",
            orientacao="landscape",
            colunas=[
                ("nome", "Nome"),
                ("cargo_funcao", "Cargo/Função"),
                ("celular", "Celular"),
                ("email_pessoal", "E-mail Pessoal"),
                ("email_microsoft", "E-mail Microsoft"),
                ("contato", "Contato 1"),
                ("parentesco", "Parentesco 1"),
                ("telefone", "Telefone 1"),
                ("contato2", "Contato 2"),
                ("parentesco2", "Parentesco 2"),
                ("telefone2", "Telefone 2"),
            ],
            dados=[
                formatar_linha_servidor(s.to_dict(), incluir_rg=False)
                for s in self.servidores.get_all()
            ],
            larguras_peso=[2.4, 1.8, 1.2, 2.0, 2.0, 1.4, 1.1, 1.2, 1.4, 1.1, 1.2],
        )

    def gerencial_por_servidor(self) -> RelatorioConfig:
        """Funcionários (perfil Servidor) com contatos de emergência em colunas separadas."""
        return RelatorioConfig(
            titulo="Relatório Gerencial — Por Servidor (funcionários)",
            orientacao="landscape",
            colunas=[
                ("nome", "Nome"),
                ("cargo_funcao", "Cargo/Função"),
                ("celular", "Celular"),
                ("email_pessoal", "E-mail Pessoal"),
                ("email_microsoft", "E-mail Microsoft"),
                ("contato", "Contato 1"),
                ("parentesco", "Parentesco 1"),
                ("telefone", "Telefone 1"),
                ("contato2", "Contato 2"),
                ("parentesco2", "Parentesco 2"),
                ("telefone2", "Telefone 2"),
            ],
            dados=[
                formatar_linha_servidor(s.to_dict(), incluir_rg=False)
                for s in self.servidores.get_all()
                if s.is_funcionario
            ],
            larguras_peso=[2.2, 1.7, 1.2, 1.9, 1.9, 1.3, 1.1, 1.2, 1.3, 1.1, 1.2],
        )

    def gerencial_por_turma_professor(self) -> list[dict]:
        """Agrupa professores por turma (fonte: módulo Pedagógico) com e-mail Microsoft."""
        ped = PedagogicoService()
        servidores = {
            s.id_servidor: s
            for s in self.servidores.get_all(apenas_ativos=False)
            if s.id_servidor
        }
        atribuicoes_por_turma: dict[str, list[dict]] = {}
        for atr in ped.get_atribuicoes():
            tid = atr.get("turma_id") or ""
            if tid:
                atribuicoes_por_turma.setdefault(tid, []).append(atr)

        grupos: list[dict] = []
        for turma in ped.get_turmas_registros():
            prof_map: dict[str, dict] = {}
            for atr in atribuicoes_por_turma.get(turma["id"], []):
                sid = (atr.get("id_servidor") or "").strip()
                chave = sid or (atr.get("professor") or "").upper()
                if not chave:
                    continue
                srv = servidores.get(sid) if sid else None
                if chave not in prof_map:
                    prof_map[chave] = {
                        "nome": (atr.get("professor") or (srv.nome if srv else "") or "").strip(),
                        "email_microsoft": (srv.email_microsoft if srv else None) or "",
                        "disciplinas": [],
                    }
                disc = (atr.get("disciplina") or "").strip()
                if disc and disc not in prof_map[chave]["disciplinas"]:
                    prof_map[chave]["disciplinas"].append(disc)
            professores = sorted(prof_map.values(), key=lambda p: p["nome"])
            for p in professores:
                p["disciplinas_texto"] = ", ".join(p["disciplinas"]) if p["disciplinas"] else ""
            grupos.append({
                "turma": turma["nome"],
                "turno": turma.get("turno") or "",
                "professores": professores,
            })
        return grupos

    def pendencias(self) -> RelatorioConfig:
        pends = self.validacao.verificar_pendencias()
        return RelatorioConfig(
            titulo="Relatório de Pendências",
            orientacao="landscape",
            colunas=[
                ("servidor", "Servidor"),
                ("pendencia", "Pendências"),
            ],
            dados=pends,
            larguras_peso=[2, 5],
        )

    def aniversariantes(self, mes: int = MES_ATUAL) -> RelatorioConfig:
        dados = self.aniversariantes_svc.listar(mes)
        return RelatorioConfig(
            titulo="Aniversariantes",
            orientacao="landscape",
            colunas=[
                ("dia", "Dia"), ("mes", "Mês"), ("nome", "Nome"),
                ("cargo_funcao", "Cargo"), ("idade_atual", "Idade Atual"),
                ("idade_completar", "Completará"),
                ("ano_completar", "Ano"),
            ],
            dados=dados,
            larguras_peso=[0.8, 1.2, 4, 2.5, 1.2, 1.2, 1],
        )
