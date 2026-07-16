# Manual Técnico — Cadastro de Servidores

## Arquitetura

Sistema web corporativo baseado em **Clean Architecture** com as camadas:

```
Apresentação (Templates/Routers)
        ↓
    Schemas (Pydantic)
        ↓
    Services (Regras de Negócio)
        ↓
    PostgreSQL (SQLAlchemy)
        ↓
    Backup Excel opcional (exportação)
```

## Estrutura de Pastas

```
cadastro-servidores/
├── app/
│   ├── main.py              # FastAPI app
│   ├── core/                # Config, segurança, constantes, CSRF
│   ├── schemas/             # Validação Pydantic
│   ├── models/              # Entidades de domínio
│   ├── db/                  # SQLAlchemy models, session, migrations
│   ├── routers/             # Rotas HTTP
│   ├── services/            # Lógica de negócio
│   ├── templates/           # Jinja2 HTML
│   ├── static/              # CSS, JS, imagens
│   ├── excel/               # Modelo Excel opcional (export formatado)
│   ├── backups/             # Backups Excel (e export interno local)
│   ├── logs/                # Logs estruturados
│   ├── data/                # Artefatos legados / migração (não é fonte da verdade)
│   └── tests/               # Testes pytest
├── docs/                    # Documentação
├── requirements.txt
├── .env
└── run.py
```

## Fluxo de Dados

1. **Leitura/escrita do cadastro**: `ServidorService` → PostgreSQL (tabela `servidores`)
2. **Backup Excel**: automático com throttle (~1 h) e manual em `/backup/` (UI)
3. **Export interno local** (`backups/dados_*`): só em runtime local (disco persistente); oculto na UI de nuvem
4. **Exclusão lógica**: campo `ativo` (servidores, SEI, pedagógico, banco de horas, estoque)
5. **Auditoria**: tabela `auditoria` no PostgreSQL
6. **Restauração de emergência**: importação Excel em Configurações (exige digitar `RESTAURAR`; substitui a tabela `servidores`)
7. **Segurança**: `SECRET_KEY` obrigatória (≥32 chars fora de DEBUG); CSRF em todos os POSTs

## Mapeamento Excel (exportação)

| Linha | Conteúdo |
|-------|----------|
| 2 | Seções (DADOS PESSOAIS, FUNCIONAIS, etc.) |
| 3 | Cabeçalhos das colunas |
| 4+ | Dados dos servidores |

Colunas B (2) em diante — ver `app/core/constants.py` (`COL`)

## Rotas Principais

| Rota | Descrição |
|------|-----------|
| `/auth/login` | Autenticação |
| `/dashboard/` | KPIs e gráficos |
| `/cadastro/` | CRUD servidores |
| `/aniversariantes/` | Aniversariantes |
| `/livro-ponto/` | Livro ponto |
| `/relatorios/` | Relatórios diversos (inclui Atribuição Docente) |
| `/gerencial/` | Dados gerenciais |
| `/pedagogico/` | Matriz pedagógica |
| `/pendencias/` | Validação de dados |
| `/auditoria/` | Log de operações |
| `/usuarios/` | Gestão de usuários |
| `/backup/` | Backup Excel (exportação) |

## APIs JSON

- `GET /dashboard/api/data` — Dados do dashboard

## Serviços

| Serviço | Responsabilidade |
|---------|------------------|
| `ServidorService` | CRUD do cadastro em PostgreSQL |
| `ProtocoloSeiService` | CRUD Protocolo SEI em PostgreSQL + backup Excel |
| `ProntuarioFuncionalService` | CRUD recebimento/envio de prontuários (PostgreSQL) |
| `VantagensFuncionaisService` | ATS, LP e parâmetros (módulo isolado) |
| `BancoHorasService` | Banco de horas (módulo isolado; saldo em minutos) |
| `ExcelExportService` | Exportação PostgreSQL → Excel (backup) |
| `ExcelService` | Leitura de planilha (restauração/importação; escrita direta desativada) |
| `BackupService` | Backup Excel na UI; export interno local opcional; retenção 90 dias |
| `AuditoriaService` | Eventos na tabela `auditoria` (PostgreSQL) |
| `DashboardService` | KPIs e gráficos |
| `PDFService` | Geração ReportLab (`app/services/pdf/`) |
| `ValidacaoService` | Pendências |
| `RelatorioService` | Dados para relatórios |
| `UsuarioService` | Autenticação e usuários |

Persistência principal: PostgreSQL via SQLAlchemy. `app/core/json_io.py` permanece para artefatos/export local.

### Escola estável (produção)

- Porta fixa **8001** (`PORT` no `.env`). Sem fallback para 8002+.
- `DEBUG=false`. Reload do uvicorn **nunca** ligado via DEBUG — só com `CADASTRO_RELOAD=1`.
- Atalho Matrículas: `MATRICULAS_URL=http://127.0.0.1:8000/login`
- Após deploy/atualização: `Reiniciar Cadastro.bat` (mata a porta 8001 e sobe de novo)
- Diagnóstico: `Diagnostico Sistemas.bat`

### Remoção do Banco de Horas

Módulo isolado: dados em `banco_horas.json`. Para remover sem afetar o cadastro:

1. Tirar `banco_horas` de `app/main.py` (`import` + `include_router`)
2. Remover o link do menu em `app/templates/base.html`
3. Remover `"banco_horas.json"` de `BackupService.ARQUIVOS_DADOS`
4. Apagar `app/routers/banco_horas.py`, `app/services/banco_horas_*.py`, `app/schemas/banco_horas.py`, `app/templates/banco_horas/`, `app/tests/test_banco_horas.py` e (opcional) o JSON de dados

## Segurança

- Senhas bcrypt
- Sessão assinada (itsdangerous); cookie `Secure` em HTTPS ou `COOKIE_SECURE=true`
- CSRF no formulário de login
- Menu e rotas filtrados por permissão (`user_perms` / `require_permission`)
- CDN com Subresource Integrity (SRI)
- Logs de segurança separados

## Concorrência

Uso típico em estação única escolar. O Excel não é mais arquivo “vivo” do cadastro — falhas de exportação não bloqueiam o CRUD.
