"""Smoke test local — Vantagens ATS/LP sem matricula. Execute: venv\\Scripts\\python.exe scripts\\smoke_vantagens.py"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from app.core.constants import PerfilUsuario
from app.core.security import create_session_token
from app.main import app
from app.schemas.vantagens_funcionais import VantagemAtsForm


def main() -> int:
    # 1) Schema nao exige matricula
    fields = set(VantagemAtsForm.model_fields)
    assert "matricula" not in fields, f"matricula ainda no schema: {fields}"
    print("OK schema sem matricula:", sorted(fields))

    # 2) POST incluir/ats
    client = TestClient(app)
    token = create_session_token({
        "username": "smoke",
        "nome": "Smoke",
        "perfil": PerfilUsuario.ADMINISTRADOR.value,
    })
    client.cookies.set("session_token", token)

    r = client.post("/vantagens-funcionais/incluir/ats", data={
        "nome": "Smoke ATS",
        "cpf": "964.191.138-49",
        "cargo_funcao": "PEB-I",
        "data_ultimo_ats": "2025-01-10",
        "numero_ats": "1º",
        "observacoes": "",
    }, follow_redirects=False)
    print("POST incluir/ats ->", r.status_code, r.headers.get("location"))
    if r.status_code != 303:
        print(r.text[:500])
        return 1

    r2 = client.post("/vantagens-funcionais/incluir/lp", data={
        "nome": "Smoke LP",
        "cpf": "964.191.138-49",
        "cargo_funcao": "PEB-I",
        "data_ultima_lp_inicio": "2025-02-01",
        "data_ultima_lp_fim": "2025-02-15",
        "numero_lp": "1",
        "observacoes": "",
    }, follow_redirects=False)
    print("POST incluir/lp ->", r2.status_code, r2.headers.get("location"))
    if r2.status_code != 303:
        print(r2.text[:500])
        return 1

    print("SMOKE OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
