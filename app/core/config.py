"""Configurações da aplicação."""

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent

_INSECURE_SECRET_KEYS = frozenset({
    "",
    "change-me-in-production",
    "changeme",
    "secret",
    "secret_key",
})


def _corrigir_texto_utf8(valor: str) -> str:
    """Corrige mojibake comum (ex.: GonÃ§alves → Gonçalves)."""
    texto = (valor or "").strip()
    if not texto or "Ã" not in texto:
        return texto
    try:
        return texto.encode("latin-1").decode("utf-8")
    except (UnicodeDecodeError, UnicodeEncodeError):
        return (
            texto.replace("GonÃ§alves", "Gonçalves")
            .replace("SÃ£o", "São")
            .replace("ProntuÃ¡rio", "Prontuário")
        )


class Settings(BaseSettings):
    """Configurações carregadas via variáveis de ambiente."""

    model_config = SettingsConfigDict(
        env_file=(BASE_DIR / ".env", BASE_DIR.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Cadastro de Servidores"
    app_version: str = "1.0.0"
    secret_key: str = "change-me-in-production"
    session_expire_minutes: int = 60
    # True força Secure nos cookies; também ativa automaticamente em HTTPS
    cookie_secure: bool = False
    school_name: str = "Escola Estadual Coronel Firmino Gonçalves Silveira"
    school_city: str = "Campinas - São Paulo"

    @field_validator("school_name", "school_city", "app_name", mode="before")
    @classmethod
    def _utf8_campos_texto(cls, v: object) -> object:
        if isinstance(v, str):
            return _corrigir_texto_utf8(v)
        return v
    school_logo: str = "static/img/logo.png"
    excel_file: str = "excel/CADASTRO_DE_SERVIDORES.xlsx"
    protocolo_sei_excel_file: str = "excel/Protocolo SEI.xlsx"
    backup_retention_days: int = 90
    debug: bool = False
    host: str = "0.0.0.0"
    # 8001 evita conflito com Registro de Matrículas (API na 8000).
    # Em Render/nuvem, use a variável PORT (o painel injeta automaticamente).
    port: int = 8001
    # Atalho no menu para o outro sistema (vazio = ocultar). Produção = :8000
    matriculas_url: str = "http://127.0.0.1:8000/login"
    # UDP na LAN — desligado na nuvem (ENABLE_NETWORK_DISCOVERY=false)
    enable_network_discovery: bool = True
    # PostgreSQL (local ou Supabase). Ex.:
    # postgresql+psycopg://postgres:senha@localhost:5432/cadastro_servidores
    # postgresql://postgres.xxx:senha@aws-0-sa-east-1.pooler.supabase.com:6543/postgres
    database_url: str = ""

    @model_validator(mode="after")
    def _reject_insecure_secret_key(self) -> "Settings":
        """Bloqueia SECRET_KEY padrão fora de DEBUG (produção/escola)."""
        key = (self.secret_key or "").strip()
        insecure = key.lower() in _INSECURE_SECRET_KEYS
        too_short = len(key) < 32
        # Nuvem sempre exige chave forte; local com DEBUG=true permite default para testes.
        enforce = (not self.debug) or self.is_cloud_runtime
        if enforce and (insecure or too_short):
            raise ValueError(
                "SECRET_KEY insegura ou curta. Defina SECRET_KEY no .env com pelo menos "
                "32 caracteres aleatórios (não use change-me-in-production)."
            )
        return self

    @property
    def is_cloud_runtime(self) -> bool:
        """Render/Supabase: disco efêmero — não bloquear requests com backup local."""
        import os

        if os.environ.get("RENDER") or os.environ.get("RENDER_SERVICE_ID"):
            return True
        url = (self.database_url or "").lower()
        return "supabase.com" in url or "onrender.com" in url

    @property
    def base_dir(self) -> Path:
        return BASE_DIR

    @property
    def excel_path(self) -> Path:
        return BASE_DIR / self.excel_file

    @property
    def protocolo_sei_excel_path(self) -> Path:
        return BASE_DIR / self.protocolo_sei_excel_file

    @property
    def backups_dir(self) -> Path:
        return BASE_DIR / "backups"

    @property
    def logs_dir(self) -> Path:
        return BASE_DIR / "logs"

    @property
    def data_dir(self) -> Path:
        return BASE_DIR / "data"

    @property
    def templates_dir(self) -> Path:
        return BASE_DIR / "templates"

    @property
    def static_dir(self) -> Path:
        return BASE_DIR / "static"


@lru_cache
def get_settings() -> Settings:
    """Retorna instância cacheada das configurações."""
    return Settings()
