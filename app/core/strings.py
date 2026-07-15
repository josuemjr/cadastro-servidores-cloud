"""Normalização de textos em campos do cadastro."""

from typing import Any

_VALORES_VAZIOS = frozenset({"none", "null", "nan", "n/a"})


def normalizar_texto(value: Any) -> str | None:
    """Converte None, vazio e literais 'None'/'null' em None."""
    if value is None:
        return None
    s = str(value).strip()
    if not s or s.lower() in _VALORES_VAZIOS:
        return None
    return s


def texto_exibicao(value: Any, padrao: str = "-") -> str:
    """Texto para exibição em telas; vazios viram traço."""
    s = normalizar_texto(value)
    return s if s is not None else padrao


def valor_formulario(value: Any) -> str:
    """Valor seguro para inputs HTML; None/'None'/vazio viram string vazia."""
    s = normalizar_texto(value)
    return s if s is not None else ""
