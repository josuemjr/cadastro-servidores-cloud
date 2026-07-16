# Manual do Usuário — Cadastro de Servidores

## Login

1. Acesse `http://127.0.0.1:8001/auth/login` (servidor) ou `http://IP-DO-SERVIDOR:8001/` (outros PCs).
2. Utilize o usuário e a senha fornecidos pelo administrador do sistema.
3. Perfis: Administrador, Gestão, Consulta

> Porta do Cadastro: **8001**. Matrículas: **8000**.
> Se aparecer `{"detail":"Not Found"}` após atualizar o sistema, no servidor execute `Reiniciar Cadastro.bat`.

## Dashboard

Visualize KPIs e gráficos interativos com Chart.js.

## Cadastro de Servidores

### Inclusão
Menu → Cadastro → Inclusão → Preencha as abas → Salvar

### Alteração
Menu → Alteração → Busque por Nome/ID/CPF/RG → Editar → Salvar

### Exclusão
Exclusão lógica (registro marcado INATIVO, histórico preservado)

### Consulta
Listagem com pesquisa instantânea e DataTables

### Ficha Individual
Visualize todos os dados, gere PDF ou imprima

## Módulos

- **Aniversariantes**: Filtro por mês, PDF
- **Livro Ponto**: Funcionários/Docentes, PDF
- **Atribuição**: Somente docentes com filtros
- **Gerencial**: Contatos e emergência
- **Pedagógico**: Turmas, disciplinas, matriz visual
- **Prontuário Funcional**: Receber/enviar prontuários (transferência/remoção), histórico, Excel e PDF
- **Vantagens Funcionais**: ATS, Licença-Prêmio, painel e parâmetros legais
- **Banco de Horas**: Saldo inicial, créditos, débitos, consulta e extrato
- **Protocolo SEI**: Controle de protocolos enviados e recebidos (PostgreSQL; Excel como backup)
- **Pendências**: Campos obrigatórios vazios

### Prontuário Funcional

1. Menu → **Prontuário Funcional** (abaixo de Gerencial)
2. Abas: **Receber prontuário**, **Enviar prontuário** e **Histórico**
3. Campos: nome, CPF, cargo/função, unidade (origem ou destino), motivo, data “A partir de” e observações — todos obrigatórios
4. Filtros por nome/CPF, unidade, motivo e período; exportação Excel/PDF
5. Inclusão/alteração: Gestão ou Administrador; exclusão: só Administrador
6. Cada registro guarda usuário e data/hora da operação

### Vantagens Funcionais

1. Menu → **Vantagens Funcionais**
2. Abas: **Painel**, **ATS**, **Licença-Prêmio** e **Parâmetros** (só administrador)
3. ATS: Nº ATS é escolha de **1º a 10º**; previsão = data do último ATS + anos configurados
4. LP: informe o **período** (início e término) da última LP; a próxima previsão usa a data de término
5. Exportação Excel/PDF nas abas ATS e LP

### Banco de Horas

1. Menu → **Banco de Horas**
2. Abas: **Saldos**, **Movimentar**, **Consulta** e **Histórico**
3. Cadastre o saldo inicial na implantação; depois use crédito/débito (não há saldo negativo)
4. Formatos de horas: `42h30`, `8h`, `02:30` ou `1,5`
5. Relatórios: saldos e extrato (Excel/PDF)
6. Inclusão/alteração: Gestão ou Administrador; exclusão: só Administrador

### Protocolo SEI

1. Menu → **Protocolo SEI**
2. Abas: **Enviados**, **Recebidos** e **Concluídos**
3. Inclusão/alteração: Gestão ou Administrador. Exclusão de registro, **Excluir todos**, **Backup Excel** e **Restaurar do Excel**: só Administrador
4. Campos principais: nº SEI, data, assunto, interessado, destinatário/origem, status e conclusão
5. O Excel `Protocolo SEI.xlsx` é gerado sob demanda (backup), não é a base operacional

## Relatórios

Todos disponíveis em PDF com cabeçalho institucional.

## Backup

Os dados ficam no PostgreSQL. Na tela **Backup**, use **Backup Excel** para cópia legível/externa (automática no máximo 1× por hora; o botão força geração imediata). Retenção: 90 dias.

## Auditoria

Registro de inclusões, alterações, exclusões, logins e exportações.
