"""Redefine a senha do usuario postgres no PostgreSQL 17 (porta 5433).

PRECISA ser executado como Administrador.
Metodo: trust local temporario -> ALTER USER -> restaura autenticacao.
"""

from __future__ import annotations

import ctypes
import os
import re
import subprocess
import sys
import time
from pathlib import Path

DATA_DIR = Path(r"C:\Program Files\PostgreSQL\17\data")
HBA = DATA_DIR / "pg_hba.conf"
HBA_BAK = DATA_DIR / "pg_hba.conf.bak_cadastro_reset"
PSQL = Path(r"C:\Program Files\PostgreSQL\17\bin\psql.exe")
SERVICE = "postgresql-x64-17"
PORT = 5433


def _is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _run(cmd: list[str], *, env: dict | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, env=env, check=False)


def _restart_service() -> None:
    stop = _run(["net", "stop", SERVICE])
    if stop.returncode != 0 and "não foi iniciado" not in (stop.stdout + stop.stderr).lower():
        # continua mesmo se já estava parado
        pass
    time.sleep(2)
    start = _run(["net", "start", SERVICE])
    if start.returncode != 0:
        raise SystemExit(
            "Falha ao reiniciar o serviço PostgreSQL 17.\n"
            f"{start.stdout}\n{start.stderr}"
        )
    time.sleep(2)


def _set_hba_method(method: str) -> None:
    """Altera autenticacao local/host para trust ou scram-sha-256."""
    if not HBA.exists():
        raise SystemExit(f"Arquivo nao encontrado: {HBA}")
    raw = HBA.read_bytes()
    # Evita BOM que o Postgres nao aceita
    text = raw.decode("utf-8-sig")
    lines = text.splitlines(keepends=True)
    out: list[str] = []
    for line in lines:
        stripped = line.lstrip()
        if stripped.startswith("#") or not stripped.strip():
            out.append(line)
            continue
        # local ...  OU  host ... 127.0.0.1/32  OU  host ... ::1/128
        if re.match(r"^(local|host)\s+", stripped):
            parts = stripped.split()
            if len(parts) >= 4:
                # substitui so o metodo (ultimo campo tipico)
                parts[-1] = method
                indent = line[: len(line) - len(line.lstrip())]
                newline = "\n" if line.endswith("\n") else ""
                # preserva \r\n se havia
                if line.endswith("\r\n"):
                    newline = "\r\n"
                elif line.endswith("\n"):
                    newline = "\n"
                out.append(indent + "\t".join(parts) + newline)
                continue
        out.append(line)
    HBA.write_bytes("".join(out).encode("utf-8"))


def main() -> None:
    print("============================================")
    print(" Redefinir senha PostgreSQL 17 (porta 5433)")
    print("============================================")
    print()
    if not _is_admin():
        raise SystemExit(
            "Este script PRECISA ser executado como Administrador.\n"
            "Feche e clique com o botao direito em:\n"
            "  Redefinir Senha Postgres.bat\n"
            "-> Executar como administrador"
        )
    if not PSQL.exists():
        raise SystemExit(f"psql nao encontrado: {PSQL}")

    print("Digite a NOVA senha para o usuario postgres.")
    print("(Aparecera na tela. Anote em lugar seguro.)")
    print()
    nova = input("Nova senha: ").strip()
    if not nova:
        raise SystemExit("Senha vazia. Abortado.")
    conf = input("Confirme a nova senha: ").strip()
    if nova != conf:
        raise SystemExit("Senhas nao conferem.")

    if not HBA_BAK.exists():
        HBA_BAK.write_bytes(HBA.read_bytes())
        print("Backup de pg_hba.conf criado.")

    print("1/4 Liberando acesso local temporario...")
    _set_hba_method("trust")
    _restart_service()

    print("2/4 Alterando senha...")
    # Com trust, PGPASSWORD nao e necessario
    env = os.environ.copy()
    env.pop("PGPASSWORD", None)
    # Escape aspas simples na senha SQL
    senha_sql = nova.replace("'", "''")
    alter = _run(
        [
            str(PSQL),
            "-U",
            "postgres",
            "-p",
            str(PORT),
            "-d",
            "postgres",
            "-v",
            "ON_ERROR_STOP=1",
            "-c",
            f"ALTER USER postgres PASSWORD '{senha_sql}';",
        ],
        env=env,
    )
    if alter.returncode != 0:
        print("ERRO ao alterar senha. Restaurando autenticacao...")
        if HBA_BAK.exists():
            HBA.write_bytes(HBA_BAK.read_bytes())
            _restart_service()
        raise SystemExit(alter.stderr or alter.stdout or "Falha no ALTER USER")

    print("3/4 Restaurando autenticacao segura...")
    _set_hba_method("scram-sha-256")
    _restart_service()

    print("4/4 Testando nova senha...")
    env = os.environ.copy()
    env["PGPASSWORD"] = nova
    test = _run(
        [
            str(PSQL),
            "-U",
            "postgres",
            "-p",
            str(PORT),
            "-d",
            "postgres",
            "-tAc",
            "SELECT current_user",
        ],
        env=env,
    )
    if test.returncode != 0 or "postgres" not in (test.stdout or ""):
        raise SystemExit(
            "Senha alterada, mas o teste falhou. Verifique pelo pgAdmin.\n"
            f"{test.stderr}"
        )

    print()
    print("Senha redefinida com sucesso no PostgreSQL 17 (porta 5433).")
    print("Agora execute (sem admin): configurar_postgres.bat")
    print("e use ESSA mesma senha nova.")


if __name__ == "__main__":
    try:
        main()
    except SystemExit as exc:
        print()
        print(str(exc))
        raise
    finally:
        print()
        input("Pressione Enter para fechar...")
