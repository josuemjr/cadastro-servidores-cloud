"""Inicialização do banco: schema + seeds essenciais."""

from __future__ import annotations

from loguru import logger

from app.db.session import init_db


def bootstrap_database() -> None:
    """Cria tabelas e aplica seeds mínimos (admin, disciplinas, parâmetros, SEI)."""
    init_db()

    from app.services.pedagogico_service import PedagogicoService
    from app.services.protocolo_sei_service import ProtocoloSeiService
    from app.services.usuario_service import UsuarioService
    from app.services.vantagens_funcionais_service import VantagensFuncionaisService
    from app.services.contagem_tempo_service import ContagemTempoService
    from app.services.contagem_regras_service import ContagemRegrasService

    from app.services.estoque_service import EstoqueService

    UsuarioService().ensure_seed()
    PedagogicoService().ensure_seed()
    VantagensFuncionaisService().ensure_seed()
    ContagemRegrasService().ensure_seed()
    ContagemTempoService().ensure_seed()
    ProtocoloSeiService().ensure_seed()
    EstoqueService().ensure_seed()
    logger.info("PostgreSQL inicializado (schema + seeds)")
