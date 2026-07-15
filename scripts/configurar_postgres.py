"""Configura PostgreSQL local: cria banco, grava DATABASE_URL e importa JSON.

Uso:
  python scripts/configurar_postgres.py
  python -m scripts.configurar_postgres
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote_plus

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

PSQL_CANDIDATES = (
    Path(r"C:\Program Files\PostgreSQL\17\bin\psql.exe"),
    Path(r"C:\Program Files\PostgreSQL\16\bin\psql.exe"),
)
DEFAULT_PORT = 5433
FALLBACK_PORT = 5432
DB_NAME = "cadastro_servidores"
DB_USER = "postgres"


def _find_psql() -> Path:
    for path in PSQL_CANDIDATES:
        if path.exists():
            return path
    raise SystemExit(
        "psql.exe não encontrado. Instale o PostgreSQL ou ajuste PSQL_CANDIDATES."
    )


def _run_psql(
    psql: Path,
    *,
    port: int,
    password: str,
    database: str,
    sql: str,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PGPASSWORD"] = password
    return subprocess.run(
        [
            str(psql),
            "-U",
            DB_USER,
            "-p",
            str(port),
            "-d",
            database,
            "-v",
            "ON_ERROR_STOP=1",
            "-tAc",
            sql,
        ],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


def _detect_port(psql: Path, password: str) -> int:
    erros: list[str] = []
    for port in (DEFAULT_PORT, FALLBACK_PORT):
        result = _run_psql(psql, port=port, password=password, database="postgres", sql="SELECT 1")
        if result.returncode == 0:
            return port
        msg = (result.stderr or result.stdout or "falha").strip().splitlines()[-1]
        erros.append(f"  porta {port}: {msg}")
    raise SystemExit(
        "Nao foi possível conectar ao PostgreSQL com essa senha.\n"
        + "\n".join(erros)
        + "\n\nSe voce nao lembra a senha do Postgres 17:\n"
        "  1) Clique com o botao direito em 'Redefinir Senha Postgres.bat'\n"
        "  2) Executar como administrador\n"
        "  3) Defina uma senha nova\n"
        "  4) Rode novamente configurar_postgres.bat com essa senha"
    )


def _ensure_database(psql: Path, port: int, password: str) -> None:
    check = _run_psql(
        psql,
        port=port,
        password=password,
        database="postgres",
        sql=f"SELECT 1 FROM pg_database WHERE datname='{DB_NAME}'",
    )
    if check.returncode != 0:
        raise SystemExit(check.stderr.strip() or "Falha ao consultar pg_database")
    if check.stdout.strip() == "1":
        print(f"Banco '{DB_NAME}' já existe.")
        return
    created = _run_psql(
        psql,
        port=port,
        password=password,
        database="postgres",
        sql=f"CREATE DATABASE {DB_NAME}",
    )
    if created.returncode != 0:
        raise SystemExit(created.stderr.strip() or "Falha ao criar banco")
    print(f"Banco '{DB_NAME}' criado.")


def _write_database_url(url: str) -> Path:
    env_path = _ROOT / ".env"
    if not env_path.exists():
        example = _ROOT / ".env.example"
        if example.exists():
            env_path.write_text(example.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            env_path.write_text("", encoding="utf-8")

    content = env_path.read_text(encoding="utf-8")
    line = f"DATABASE_URL={url}"
    if re.search(r"(?m)^DATABASE_URL=", content):
        content = re.sub(r"(?m)^DATABASE_URL=.*$", line, content)
    else:
        if content and not content.endswith("\n"):
            content += "\n"
        content += line + "\n"
    env_path.write_text(content, encoding="utf-8")
    return env_path


def _ler_senha() -> str:
    """Leitura visível — no Windows getpass parece 'travado' (não mostra teclas)."""
    print("Digite a senha do usuario postgres e pressione Enter.")
    print("(A senha aparecera na tela enquanto voce digita.)")
    print()
    try:
        password = input("Senha: ").strip()
    except EOFError:
        raise SystemExit(
            "Nao foi possivel ler a senha neste terminal.\n"
            "Abra o Prompt de Comando, va ate a pasta do projeto e execute:\n"
            "  configurar_postgres.bat"
        ) from None
    return password


def main() -> None:
    print("============================================")
    print(" Cadastro de Servidores - Configurar PostgreSQL")
    print("============================================")
    print()
    # Garante stdin interativo (duplo clique no .bat / alguns terminais)
    if not sys.stdin.isatty():
        raise SystemExit(
            "Este script precisa de um terminal interativo.\n"
            "Feche e execute com duplo clique em configurar_postgres.bat\n"
            "ou pelo Prompt de Comando (cmd)."
        )
    password = _ler_senha()
    if not password:
        raise SystemExit("Senha vazia. Abortado.")

    psql = _find_psql()
    port = _detect_port(psql, password)
    print(f"Conectado em localhost:{port}")
    _ensure_database(psql, port, password)

    # quote_plus evita quebra com senhas especiais (# @ ! etc.)
    url = (
        f"postgresql+psycopg://{DB_USER}:{quote_plus(password)}"
        f"@localhost:{port}/{DB_NAME}"
    )
    env_path = _write_database_url(url)
    print(f"DATABASE_URL gravada em {env_path.name}")

    # Recarrega settings e importa
    from app.core.config import get_settings

    get_settings.cache_clear()
    from scripts.importar_json_para_postgres import importar

    counts = importar()
    print("Importação concluída:")
    for key, value in counts.items():
        print(f"  - {key}: {value}")
    print()
    print("Pronto. Inicie o sistema normalmente (Cadastro de Servidores.bat).")


if __name__ == "__main__":
    main()
