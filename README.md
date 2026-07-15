# Cadastro de Servidores Escolares

Sistema web local para gestão de servidores escolares (Secretaria da Educação / SP).

## Escola estável — portas

| Sistema | Porta | URL |
|---------|-------|-----|
| Registro de Matrículas | **8000** | http://IP:8000/login |
| Cadastro de Servidores | **8001** | http://IP:8001/ |

- `DEBUG=false` e **reload desligado** no launcher (`run.py`)
- Após atualizar código: **`Reiniciar Cadastro.bat`**
- Preferir instalar em `C:\Apps\` (evitar OneDrive)

## Início rápido

| Arquivo | Uso |
|---------|-----|
| `Iniciar Ambos os Sistemas.vbs` | PC servidor — os dois sistemas |
| `Cadastro de Servidores.bat` | Só este sistema |
| `Reiniciar Cadastro.bat` | Mata a porta 8001 e sobe de novo |
| `Diagnostico Sistemas.bat` | Confere portas / IP / OpenAPI |

## Documentação

- **[PASSO A PASSO — Escola](../docs/PASSO%20A%20PASSO%20-%20Escola%20(servidor%20e%20clientes).txt)** ← instalação servidor + 4 clientes
- [Guia de Instalação](app/docs/GUIA_INSTALACAO.md)
- [Manual do Usuário](app/docs/MANUAL_USUARIO.md)
- [Manual Técnico](app/docs/MANUAL_TECNICO.md)
- [Serviço Windows](servico/LEIA-ME-SERVICO.txt)

## Características

- Cadastro em JSON (`app/data/`) com Excel como backup
- Dashboard, Pedagógico, Gerencial, Livro Ponto, Protocolo SEI
- Prontuário Funcional, Vantagens Funcionais, Banco de Horas
- Relatórios PDF, auditoria, backup automático, permissões

## Tecnologias

Python 3.12+ | FastAPI | OpenPyXL | ReportLab | Bootstrap 5 | Chart.js | DataTables

## Publicacao na nuvem (Render + Supabase)

Repositorio: https://github.com/josuemjr/cadastro-servidores

Na pasta `cloud-migration` (irma desta pasta no OneDrive), siga `PASSO_A_PASSO_NUVEM.txt` ou execute `publicar_nuvem.ps1` com `secrets.env`.

Variaveis essenciais no Render: `DATABASE_URL`, `SECRET_KEY`, `COOKIE_SECURE=true`, `ENABLE_NETWORK_DISCOVERY=false`, `MATRICULAS_URL`.
