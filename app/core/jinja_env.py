"""Configuração centralizada do ambiente Jinja2."""



from functools import lru_cache



from fastapi.templating import Jinja2Templates



from app.core.config import get_settings
from app.core.formatters import formatar_data, formatar_data_input, formatar_rg, formatar_valor_exibicao
from app.core.permissions import has_permission
from app.core.strings import texto_exibicao, valor_formulario
from app.core.timeutil import format_br


def _register_filters(env) -> None:
    env.filters["fmt_data"] = formatar_data
    env.filters["fmt_data_input"] = formatar_data_input
    env.filters["fmt_datetime"] = format_br
    env.filters["fmt_valor"] = formatar_valor_exibicao
    env.filters["fmt_rg"] = formatar_rg
    env.filters["fmt_texto"] = texto_exibicao
    env.filters["fmt_campo"] = valor_formulario
    try:
        from jinja2.filters import do_tojson
        env.filters["tojson"] = do_tojson
    except ImportError:
        import json
        env.filters["tojson"] = lambda v: json.dumps(v, ensure_ascii=False)


@lru_cache
def get_templates() -> Jinja2Templates:
    settings = get_settings()
    templates = Jinja2Templates(directory=str(settings.templates_dir))
    _register_filters(templates.env)
    templates.env.globals["matriculas_url"] = (settings.matriculas_url or "").strip()
    templates.env.globals["has_permission"] = has_permission
    return templates


