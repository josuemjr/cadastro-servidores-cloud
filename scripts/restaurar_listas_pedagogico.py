"""Restaura listas e estrutura pedagógica após truncate acidental."""

from __future__ import annotations

from loguru import logger

from app.db.session import init_db
from app.services.excel_service import get_excel_service
from app.services.lista_service import get_lista_service
from app.services.pedagogico_service import PedagogicoService
from app.services.servidor_service import get_servidor_service


def main() -> None:
    init_db()
    excel = get_excel_service()
    listas = get_lista_service()
    ped = PedagogicoService()
    servidores = get_servidor_service()

    n_listas = listas.importar_do_excel(excel)
    logger.info(f"Listas restauradas do Excel: {n_listas} itens")

    # Recria turmas a partir dos servidores docentes
    turmas_criadas = 0
    disciplinas_criadas = 0
    for srv in servidores.get_all(apenas_ativos=False):
        if not srv.is_docente:
            continue
        if srv.disciplina:
            if srv.disciplina not in ped.get_disciplinas():
                try:
                    ped.add_disciplina(srv.disciplina)
                    disciplinas_criadas += 1
                except ValueError:
                    pass
        if srv.turma:
            existentes = ped.get_turmas_registros()
            ja = any(
                (t["nome"] or "").casefold() == srv.turma.casefold()
                and (t.get("turno") or "").casefold() == (srv.turno or "").casefold()
                for t in existentes
            )
            if not ja:
                try:
                    ped.add_turma(srv.turma, turno=srv.turno or "")
                    turmas_criadas += 1
                except ValueError:
                    pass

    # Atribuições a partir do cadastro
    atrib = ped.importar_do_excel(excel)
    logger.info(
        f"Pedagógico: +{disciplinas_criadas} disciplinas, +{turmas_criadas} turmas, "
        f"{atrib} atribuições importadas"
    )
    print(
        f"OK listas={n_listas} turmas=+{turmas_criadas} "
        f"disciplinas=+{disciplinas_criadas} atribuicoes={atrib}"
    )
    print(
        f"Totais agora: listas={sum(len(v) for v in listas.get_all().values())} "
        f"turmas={len(ped.get_turmas_registros())} "
        f"disciplinas={len(ped.get_disciplinas())} "
        f"atribuicoes={len(ped.get_atribuicoes())}"
    )


if __name__ == "__main__":
    main()
