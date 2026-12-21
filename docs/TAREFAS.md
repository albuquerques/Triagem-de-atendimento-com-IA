# Plano de tarefas

[Briefing da v1](BRIEFING.md)

As dependências indicam quais entregas precisam estar disponíveis para iniciar a tarefa. Cada tarefa de implementação usa uma branch e um PR. A conclusão exige o critério da tarefa, Pytest e Ruff passando, revisão por outra IA e aprovação de Ricardo. O terminal 2 revisa o 3 e o 3 revisa o 2.

## Etapa 1 · Planejamento

### T01 · Estrutura inicial e plano

- **Terminal responsável** — 1 (Codex)
- **Dependências** — nenhuma.
- **Arquivos** — `.gitignore`, `.env.example`, `AGENTS.md`, `CLAUDE.md`, `docs/BRIEFING.md`, `docs/TAREFAS.md` e `.gitkeep` nas pastas vazias previstas no briefing.
- **Critério de pronto** — estrutura do briefing criada, briefing movido para `docs/`, `.env` ignorado, exemplo sem credenciais reais, `CLAUDE.md` apontando para `AGENTS.md` e primeiro commit local na `main`. Apresentar a árvore e aguardar a aprovação de Ricardo.

## Etapa 2 · Base

### T02 · Ambiente, dependências e serviços locais

- **Terminal responsável** — 1 (Codex)
- **Dependências** — T01 aprovada por Ricardo.
- **Arquivos** — `pyproject.toml`, `Dockerfile`, `compose.yaml`, `.env.example`, `.gitignore`.
- **Critério de pronto** — FastAPI, Jinja, PostgreSQL, SQLAlchemy, Alembic, Pydantic, Pytest e Ruff configurados para uso local. Docker Compose sobe um PostgreSQL saudável e define os serviços de API e worker para receber seus pontos de entrada. A configuração de desenvolvimento seleciona o cliente falso de IA por padrão.

### T03 · Esquema e migrações do PostgreSQL

- **Terminal responsável** — 1 (Codex)
- **Dependências** — T02.
- **Arquivos** — `alembic.ini`, `app/db/`, `tests/db/`.
- **Critério de pronto** — Alembic aplica o esquema inicial em um PostgreSQL vazio. As tabelas `tickets`, `classificacoes` e `tentativas_ia` têm os campos do briefing, integridade referencial e suporte à busca por tickets pendentes elegíveis. O plano de testes usa um banco de teste separado.

### T04 · Formatos compartilhados e cliente falso de IA

- **Terminal responsável** — 1 (Codex)
- **Dependências** — T03.
- **Arquivos** — `app/db/`, `app/ia/`, `tests/ia/`.
- **Critério de pronto** — categorias, prioridades, status e origens seguem o briefing. A interface da IA retorna categoria, prioridade, assunto e resposta sugerida em formato validado, identifica o modelo e a versão do prompt e distingue retorno inválido de falha da API. O cliente falso reproduz sucesso, JSON inválido, indisponibilidade e timeout de forma determinística.

### T05 · Testes e Ruff no GitHub Actions

- **Terminal responsável** — 1 (Codex)
- **Dependências** — T02, T03 e T04.
- **Arquivos** — `.github/workflows/ci.yml`.
- **Critério de pronto** — o workflow configura PostgreSQL de teste, aplica as migrações e executa Ruff e Pytest em PRs com o cliente falso. Rodar os comandos localmente e verificar o workflow no GitHub Actions quando o repositório remoto estiver autorizado e disponível. Aguardar aprovação de Ricardo antes da etapa 3.

## Etapa 3 · API, telas, worker, IA e avaliação

### T06 · Formulário público e criação do ticket

- **Terminal responsável** — 2 (Claude Code)
- **Dependências** — etapa 2 aprovada.
- **Arquivos** — `app/api/`, `app/web/`, `tests/api/`.
- **Critério de pronto** — formulário recebe nome, e-mail e mensagem, valida os campos e salva o ticket como `pendente` antes de qualquer chamada à IA. O envio confirma a criação mesmo com a IA indisponível.

### T07 · Painel com filtros

- **Terminal responsável** — 2 (Claude Code)
- **Dependências** — T06.
- **Arquivos** — `app/api/`, `app/web/`, `tests/api/`.
- **Critério de pronto** — painel lista tickets e permite combinar filtros por status, categoria e prioridade. Categoria e prioridade exibidas correspondem à classificação vigente. A listagem dá acesso ao detalhe do ticket.

### T08 · Detalhe e classificação manual

- **Terminal responsável** — 2 (Claude Code)
- **Dependências** — T07.
- **Arquivos** — `app/api/`, `app/web/`, `tests/api/`.
- **Critério de pronto** — detalhe mostra a mensagem, a classificação vigente e a resposta sugerida. O formulário permite classificar ou corrigir manualmente e grava a classificação com origem `manual` e status `classificado` na mesma transação.

### T09 · Reserva e recuperação da fila

- **Terminal responsável** — 3 (Codex)
- **Dependências** — etapa 2 aprovada.
- **Arquivos** — `app/worker/`, `tests/worker/`.
- **Critério de pronto** — worker reserva tickets elegíveis com `FOR UPDATE SKIP LOCKED` em uma transação curta e ajusta `proxima_tentativa_em` para cinco minutos à frente. Testes com PostgreSQL comprovam que dois workers não reservam o mesmo ticket simultaneamente e que o ticket de um worker que caiu volta à fila após o vencimento da reserva.

### T10 · Classificação, registros e tratamento de falhas

- **Terminal responsável** — 3 (Codex)
- **Dependências** — T09 e regras de tentativa e reagendamento confirmadas.
- **Arquivos** — `app/worker/`, `tests/worker/`.
- **Critério de pronto** — worker chama a IA fora da transação de reserva e registra o resultado de cada chamada em `tentativas_ia`. Para uma resposta válida, grava a classificação com origem `ia`, modelo e versão do prompt e muda o ticket para `classificado`. Confirma a vigência da reserva e preserva a classificação manual em uma atualização atômica, inclusive quando a correção manual ocorre durante a chamada. Dois retornos seguidos de JSON inválido, com repetição imediata, e três falhas de API encaminham o ticket a `revisao_manual`. Falhas da API abaixo do limite mantêm o ticket `pendente` e o reagendam. A suíte usa o cliente falso para cobrir sucesso, falhas e concorrência com a classificação manual.

### T11 · Cliente real e prompt de classificação

- **Terminal responsável** — 3 (Codex)
- **Dependências** — etapa 2 aprovada e provedor e modelo definidos.
- **Arquivos** — `app/ia/`, `tests/ia/`.
- **Critério de pronto** — cliente real usa a interface compartilhada, o prompt tem versão e o resultado fornece o modelo e a versão do prompt para persistência pelo worker. JSON inválido, indisponibilidade e timeout correspondem aos erros do contrato. A suíte usa o cliente falso e não exige credenciais reais.

### T12 · Avaliação com 50 mensagens fictícias

- **Terminal responsável** — 3 (Codex)
- **Dependências** — T11.
- **Arquivos** — `avaliacao/`, `tests/avaliacao/`.
- **Critério de pronto** — exatamente 50 mensagens fictícias têm categoria e prioridade rotuladas manualmente. O script usa o cliente configurado, compara previsões com os rótulos e mostra taxas de acerto por categoria e por prioridade com seus denominadores. Pytest verifica o cálculo com o cliente falso.

## Etapa 4 · Fechamento

### T13 · Integração e testes de falha de ponta a ponta

- **Terminal responsável** — 1 (Codex)
- **Dependências** — T06 a T12 revisadas e aprovadas.
- **Arquivos** — `compose.yaml`, `.env.example`, `tests/integracao/`.
- **Critério de pronto** — API e worker rodam como processos distintos com o mesmo PostgreSQL. A suíte com cliente falso comprova que o ticket enviado pelo formulário é salvo, classificado e pode ser acompanhado no painel. Também cobre criação com a IA indisponível, revisão manual após dois JSON inválidos ou três falhas da API, processamento por um único worker, recuperação após queda e preservação de uma correção manual.

### T14 · Documentação de execução e limitações

- **Terminal responsável** — 1 (Codex)
- **Dependências** — T13.
- **Arquivos** — `README.md`.
- **Critério de pronto** — README explica como configurar o ambiente local, subir API e worker, aplicar migrações, executar avaliação, testes e Ruff e acompanhar o ciclo de um ticket. Registra a ausência de login como limitação conhecida e orienta o uso local com dados fictícios. Os comandos documentados são verificados em um ambiente limpo.

## Decisões em aberto

- Antes da T02, confirmar o driver do PostgreSQL e o servidor ASGI dentro da lista de dependências autorizadas. Psycopg 3 e Uvicorn são propostas.
- Antes da T10, confirmar o tratamento de uma falha de API na repetição imediata após JSON inválido, o intervalo do reagendamento e o limite de tempo do processamento em relação à reserva de cinco minutos.
- Antes da T11, confirmar o provedor e o modelo de classificação.
