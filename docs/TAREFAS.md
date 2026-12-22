# Plano de tarefas

[Briefing da v1](BRIEFING.md) · [Decisões da v1](DECISOES.md)

As dependências indicam quais entregas precisam estar disponíveis para iniciar a tarefa. Cada tarefa de implementação usa uma branch e um PR. A conclusão exige o critério da tarefa, Pytest e Ruff passando, revisão por outra IA e aprovação de Ricardo. O terminal 2 revisa o 3 e o 3 revisa o 2.

## Etapa 1 · Planejamento

### T01 · Estrutura inicial e plano

- **Terminal responsável** — 1 (Codex)
- **Dependências** — nenhuma.
- **Arquivos** — `.gitignore`, `.env.example`, `AGENTS.md`, `CLAUDE.md`, `docs/BRIEFING.md`, `docs/TAREFAS.md`, `docs/DECISOES.md` e `.gitkeep` nas pastas vazias previstas no briefing.
- **Critério de pronto** — estrutura do briefing criada, briefing movido para `docs/`, `.env` ignorado, exemplo sem credenciais reais, `CLAUDE.md` apontando para `AGENTS.md` e primeiro commit local na `main`. Apresentar a árvore e aguardar a aprovação de Ricardo.

## v0.1 · Base (etapa 2)

### T02 · Ambiente, dependências e serviços locais

- **Terminal responsável** — 1 (Codex)
- **Dependências** — T01 aprovada por Ricardo.
- **Arquivos** — `pyproject.toml`, `Dockerfile`, `compose.yaml`, `.env.example`, `.gitignore`, `app/` e `tests/test_config.py`.
- **Critério de pronto** — stack local configurada com Uvicorn e Psycopg 3 síncrono. Docker Compose sobe um PostgreSQL saudável e disponibiliza os pontos de entrada da API e do worker. O cliente falso é o padrão. A configuração valida o tempo total da IA abaixo dos cinco minutos da reserva e define o limite por chamada para acomodar duas chamadas.

### T03 · Esquema e migrações do PostgreSQL

- **Terminal responsável** — 1 (Codex)
- **Dependências** — T02.
- **Arquivos** — `alembic.ini`, `app/db/`, `tests/db/`.
- **Critério de pronto** — Alembic aplica o esquema inicial em um PostgreSQL vazio. As tabelas `tickets`, `classificacoes` e `tentativas_ia` têm os campos do briefing, integridade referencial e suporte à busca por tickets pendentes elegíveis. A reserva no banco conta a tentativa. Um teste com PostgreSQL comprova que a terceira reserva vencida leva a `revisao_manual` sem uma quarta reserva. Os testes usam um banco separado.

### T04 · Formatos compartilhados e cliente falso de IA

- **Terminal responsável** — 1 (Codex)
- **Dependências** — T03.
- **Arquivos** — `app/db/`, `app/ia/`, `tests/ia/`.
- **Critério de pronto** — categorias, prioridades, status e origens seguem o briefing. A interface da IA retorna categoria, prioridade, assunto e resposta sugerida em formato validado, identifica o modelo e a versão do prompt e distingue retorno inválido de falha da API. O cliente falso reproduz sucesso, JSON inválido, indisponibilidade e timeout de forma determinística.

### T05 · Testes e Ruff no GitHub Actions

- **Terminal responsável** — 1 (Codex)
- **Dependências** — T02, T03 e T04.
- **Arquivos** — `.github/workflows/ci.yml`.
- **Critério de pronto** — o workflow configura PostgreSQL de teste, aplica as migrações e executa Ruff e Pytest em PRs com o cliente falso. Rodar os comandos localmente e verificar o workflow no GitHub Actions quando o repositório remoto estiver autorizado e disponível. Aguardar a aprovação de Ricardo para iniciar a etapa 3.

## v0.2 · API e telas (etapa 3)

Nas tarefas T05A a T08, o terminal 2 pode editar `app/main.py` para registrar as rotas da API e servir o build do React. A edição desse arquivo na etapa 3 cabe exclusivamente ao terminal 2 nessas tarefas.

### T05A · Projeto React e integração com FastAPI (concluída)

- **Terminal responsável** — 2 (Claude Code)
- **Dependências** — v0.1 aprovada por Ricardo. Para o frontend, estão autorizadas as dependências do preset shadcn/ui, `react-router`, Vitest, Testing Library e jsdom. [docs/VISUAL.md](VISUAL.md)
- **Arquivos** — `frontend/`, `app/api/`, `app/main.py`, `Dockerfile`, `.dockerignore`, `.gitignore`, `compose.yaml`, `.env.example` e `.github/workflows/ci.yml`. A autorização do terminal 2 para editar os arquivos de configuração da raiz e do CI vale apenas para esta tarefa.
- **Critério de pronto** — projeto iniciado em `frontend/` com React, TypeScript, Vite, Tailwind e shadcn/ui. Next.js e Redux ficam fora do escopo. No Docker, o FastAPI serve o build do React no mesmo endereço da API, cujas rotas JSON ficam sob `/api`. Em desenvolvimento, o Vite tem porta configurável por worktree e usa proxy de `/api` para o FastAPI. A chave da IA fica apenas no backend. O CI preserva as verificações do backend e executa lint, checagem de tipos, testes e build do frontend.

### T06 · Formulário público e criação do ticket (concluída)

- **Terminal responsável** — 2 (Claude Code)
- **Dependências** — T05A. Para o frontend, estão autorizadas as dependências do preset shadcn/ui, `react-router`, Vitest, Testing Library e jsdom. Para a API, está autorizada a dependência `email-validator`. [docs/VISUAL.md](VISUAL.md)
- **Arquivos** — `app/api/`, `app/main.py`, `tests/api/`, `frontend/`, `pyproject.toml`.
- **Critério de pronto** — o formulário React envia nome, e-mail e mensagem em JSON. A API e a tela aplicam limites de tamanho para nome, e-mail e mensagem. A API valida os dados, salva o ticket como `pendente` antes de qualquer chamada à IA e confirma a criação em JSON mesmo com a IA indisponível. Testes da API e da tela cobrem o envio válido e a apresentação dos erros de validação.

### T07 · Painel com filtros

- **Terminal responsável** — 2 (Claude Code)
- **Dependências** — T06. Para o frontend, estão autorizadas as dependências do preset shadcn/ui, `react-router`, Vitest, Testing Library e jsdom. [docs/VISUAL.md](VISUAL.md)
- **Arquivos** — `app/api/`, `app/main.py`, `tests/api/`, `frontend/`.
- **Critério de pronto** — a API e o painel consideram abertos os tickets com `resolvido_em` nulo. O painel mostra Abertos por padrão e oferece Resolvidos e Todos. Esse filtro combina com status de triagem, categoria e prioridade. O painel mostra a categoria e a prioridade da classificação vigente e dá acesso ao detalhe. Encaminha aparece no topo das telas, no título da página e no título da API. No formulário público, retirar “para acompanhar o pedido”, usar fundo cinza claro com conteúdo em cartão branco e validar caractere nulo na API com HTTP 422. Testes da API e da tela cobrem a validação, os filtros combinados e a apresentação dos resultados.

### T08 · Detalhe e classificação manual

- **Terminal responsável** — 2 (Claude Code)
- **Dependências** — T07. Para o frontend, estão autorizadas as dependências do preset shadcn/ui, `react-router`, Vitest, Testing Library e jsdom. [docs/VISUAL.md](VISUAL.md)
- **Arquivos** — `app/api/`, `app/main.py`, `tests/api/`, `frontend/`.
- **Critério de pronto** — a API devolve o detalhe em JSON e recebe a classificação manual ou a correção em JSON. A tela React mostra a mensagem, a classificação vigente e a resposta sugerida quando disponível. A API grava a origem `manual` e o status `classificado` na mesma transação. O detalhe tem os botões “Marcar como resolvido” e “Reabrir”. Só ticket classificado pode ser resolvido. Resolver preenche `tickets.resolvido_em` e reabrir volta a deixar o campo nulo, mantendo o status da triagem. Testes da API e da tela cobrem resolução, reabertura, correção e a apresentação de um ticket sem resposta sugerida.

## v0.3 · Worker e IA (etapa 3)

A v0.2 e a v0.3 podem avançar em paralelo após a aprovação da v0.1.

### T09 · Reserva e recuperação da fila (concluída)

- **Terminal responsável** — 3 (Codex)
- **Dependências** — v0.1 aprovada por Ricardo.
- **Arquivos** — `app/worker/`, `tests/worker/`.
- **Critério de pronto** — worker usa a reserva do banco com `FOR UPDATE SKIP LOCKED`, incremento de tentativas e prazo de cinco minutos na mesma transação. Testes com PostgreSQL comprovam que dois workers não reservam o mesmo ticket simultaneamente, que uma queda consome a tentativa e que um ticket com a terceira reserva vencida vai para `revisao_manual` sem chamar a IA.

### T10 · Classificação, registros e tratamento de falhas (concluída)

- **Terminal responsável** — 3 (Codex)
- **Dependências** — T09.
- **Arquivos** — `app/worker/`, `tests/worker/`, `app/iniciar_worker.py`, `app/config.py`, `compose.yaml`, `.env.example`.
- **Critério de pronto** — worker chama a IA fora da transação de reserva e registra cada chamada, inclusive a repetição imediata, respeitando o limite por chamada e o prazo total configurado. Para uma resposta válida, grava a classificação com origem `ia`, modelo e versão do prompt e muda o ticket para `classificado`. Confirma a vigência da reserva e preserva a classificação manual em uma atualização atômica. Dois JSON inválidos seguidos levam a `revisao_manual`. Timeout ou indisponibilidade, inclusive após JSON inválido, reagenda o ticket pelo intervalo configurado enquanto houver tentativas. Uma falha da API na terceira tentativa leva a `revisao_manual`. O processo roda em ciclo com intervalo de consulta configurável, encerra de forma limpa e continua em execução se o processamento de um ticket falhar. A suíte usa o cliente falso para cobrir essas regras e a concorrência com a classificação manual.

### T11 · Cliente real e prompt de classificação

- **Terminal responsável** — 3 (Codex)
- **Dependências** — v0.1 aprovada por Ricardo. API Gemini do Google no nível gratuito, apenas com dados fictícios.
- **Arquivos** — `app/ia/`, `tests/ia/`, `pyproject.toml`, `app/config.py`, `app/iniciar_worker.py`, `compose.yaml` e `.env.example`.
- **Critério de pronto** — cliente real usa a interface compartilhada, o prompt tem versão e o resultado fornece o modelo e a versão do prompt para persistência pelo worker. JSON inválido, indisponibilidade e timeout correspondem aos erros do contrato. Usar o SDK oficial `google-genai` com saída estruturada e sem tentativas automáticas, pois o worker controla as tentativas. Limite de uso excedido conta como indisponibilidade. Disponibilizar os tokens de cada chamada para a T12. `IA_CLIENTE` aceita `falso` (padrão) ou `gemini`. `IA_MODELO` tem padrão `gemini-3.8-flash`. `GEMINI_API_KEY` vai apenas para o worker e fica fora da API, dos logs e do frontend. O prompt descreve uma plataforma de cursos online por assinatura e usa as regras de prioridade de [DECISOES.md](DECISOES.md). A suíte funciona com cliente falso e sem credenciais reais.

## v0.4 · Avaliação (etapa 3)

### T12 · Avaliação com 50 mensagens fictícias

- **Terminal responsável** — 3 (Codex)
- **Dependências** — T11.
- **Arquivos** — `avaliacao/`, `tests/avaliacao/`.
- **Critério de pronto** — exatamente 50 mensagens fictícias têm categoria e prioridade rotuladas manualmente. Ricardo revisa os rótulos. O script compara Gemini 3.8 Flash (`gemini-3.8-flash`), Gemini 3.5 Flash-Lite (`gemini-3.5-flash-lite`) e GLM-5.3-Flash (`z-ai/glm-5.3-flash`, API gratuita da NVIDIA só para avaliação) usando os mesmos exemplos e respeitando os limites gratuitos. Mostra taxas de acerto por categoria e por prioridade com seus denominadores, tempo e tokens. Pytest verifica o cálculo com o cliente falso.

## v1.0 · Integração, README e demonstração (etapa 4)

### T13 · Integração e testes de falha de ponta a ponta

- **Terminal responsável** — 1 (Codex)
- **Dependências** — T06 a T12 revisadas e aprovadas.
- **Arquivos** — `compose.yaml`, `.env.example`, `tests/integracao/`.
- **Critério de pronto** — API e worker rodam como processos distintos com o mesmo PostgreSQL. A suíte com cliente falso comprova que o ticket enviado pelo formulário é salvo, classificado e pode ser acompanhado no painel. Também cobre criação com a IA indisponível, revisão manual após dois JSON inválidos ou falha da API na terceira tentativa, processamento por um único worker, recuperação após queda, revisão manual após a terceira reserva vencida e preservação de uma correção manual.

### T14 · Documentação de execução e limitações

- **Terminal responsável** — 1 (Codex)
- **Dependências** — T13.
- **Arquivos** — `README.md`.
- **Critério de pronto** — README explica como configurar o ambiente local, subir API e worker, aplicar migrações, executar avaliação, testes e Ruff e acompanhar o ciclo de um ticket. Registra a ausência de login como limitação conhecida e orienta o uso local com dados fictícios. Os comandos documentados são verificados em um ambiente limpo.

### T15 · Prints e vídeo curto da demonstração

- **Terminal responsável** — 1 (Codex)
- **Dependências** — T13 e T14.
- **Arquivos** — imagens e vídeo em `docs/demo/`, links em `README.md`.
- **Critério de pronto** — prints mostram o formulário, o painel e o detalhe do ticket. O vídeo curto mostra o envio, a classificação pelo worker e uma correção manual. Os exemplos usam dados fictícios e os links do README abrem os artefatos.

## Decisão adiada

- Definir o provedor e o modelo de classificação na v0.3, antes de iniciar a T11.
