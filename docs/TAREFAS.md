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

### T07 · Painel com filtros (concluída)

- **Terminal responsável** — 2 (Claude Code)
- **Dependências** — T06. Para o frontend, estão autorizadas as dependências do preset shadcn/ui, `react-router`, Vitest, Testing Library e jsdom. [docs/VISUAL.md](VISUAL.md)
- **Arquivos** — `app/api/`, `app/main.py`, `tests/api/`, `frontend/`.
- **Critério de pronto** — a API e o painel consideram abertos os tickets com `resolvido_em` nulo. O painel mostra Abertos por padrão e oferece Resolvidos e Todos. Esse filtro combina com status de triagem, categoria e prioridade. O painel mostra a categoria e a prioridade da classificação vigente e dá acesso ao detalhe. Encaminha aparece no topo das telas, no título da página e no título da API. No formulário público, retirar “para acompanhar o pedido”, usar fundo cinza claro com conteúdo em cartão branco e validar caractere nulo na API com HTTP 422. Testes da API e da tela cobrem a validação, os filtros combinados e a apresentação dos resultados.

### T08 · Detalhe e classificação manual (concluída)

- **Terminal responsável** — 2 (Claude Code)
- **Dependências** — T07. Para o frontend, estão autorizadas as dependências do preset shadcn/ui, `react-router`, Vitest, Testing Library e jsdom. [docs/VISUAL.md](VISUAL.md)
- **Arquivos** — `app/api/`, `app/main.py`, `tests/api/`, `frontend/`.
- **Critério de pronto** — a API devolve o detalhe em JSON e recebe a classificação manual ou a correção em JSON. A tela React mostra a mensagem, a classificação vigente e a resposta sugerida quando disponível. A API grava a origem `manual` e o status `classificado` na mesma transação. O detalhe tem os botões “Marcar como resolvido” e “Reabrir”. Só ticket classificado pode ser resolvido. Resolver preenche `tickets.resolvido_em` e reabrir volta a deixar o campo nulo, mantendo o status da triagem. O botão “Responder por e-mail” abre o programa de e-mail com o destinatário, o assunto e a sugestão preenchidos quando disponíveis. No painel, o assunto usa a cor normal do texto e fica sublinhado ao passar o mouse, e os filtros ficam em duas colunas no celular. Testes da API e da tela cobrem resolução, reabertura, correção e a apresentação de um ticket sem resposta sugerida.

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

### T11 · Cliente real e prompt de classificação (concluída)

- **Terminal responsável** — 3 (Codex)
- **Dependências** — v0.1 aprovada por Ricardo. API Gemini do Google no nível gratuito, apenas com dados fictícios.
- **Arquivos** — `app/ia/`, `tests/ia/`, `pyproject.toml`, `app/config.py`, `app/iniciar_worker.py`, `app/worker/`, `tests/worker/`, `tests/test_config.py`, `compose.yaml` e `.env.example`.
- **Estado** — Ricardo testou o cliente Gemini com dados fictícios em 24 de dezembro de 2026, com sucesso.
- **Critério de pronto** — cliente real usa a interface compartilhada, o prompt tem versão e o resultado fornece o modelo e a versão do prompt para persistência pelo worker. JSON inválido, indisponibilidade e timeout correspondem aos erros do contrato. Usar o SDK oficial `google-genai` com saída estruturada e sem tentativas automáticas, pois o worker controla as tentativas. Limite de uso excedido conta como indisponibilidade. Disponibilizar os tokens de cada chamada para a T12. `IA_CLIENTE` aceita `falso` (padrão) ou `gemini`. `IA_MODELO` tem padrão `gemini-3.5-flash-lite`. Limites gratuitos confirmados por Ricardo: Gemini 3.5 Flash-Lite, 15 chamadas por minuto e 500 por dia. Gemini 3.8 Flash, 5 chamadas por minuto e 20 por dia. Configurar por variável de ambiente o intervalo mínimo entre inícios de chamada, com padrão de 4 segundos para o Gemini e zero para o cliente falso. Aplicar também à repetição após JSON inválido, dentro do prazo total e preservando o encerramento limpo do worker. `GEMINI_API_KEY` vai apenas para o worker e fica fora da API, dos logs e do frontend. O prompt descreve uma plataforma de cursos online por assinatura e usa as regras de prioridade de [DECISOES.md](DECISOES.md). A suíte funciona com cliente falso e sem credenciais reais.

## v0.4 · Avaliação (etapa 3)

### T12 · Avaliação com 50 mensagens fictícias (concluída)

- **Terminal responsável** — 2 (Claude Code)
- **Dependências** — T11.
- **Arquivos** — `avaliacao/`, `tests/avaliacao/`, `app/ia/` (autorizado apenas nesta tarefa).
- **Estado** — CSV, rótulos, script e rodada entregues. Os rótulos das 50 mensagens foram propostos por IA e revisados por Ricardo: financeiro 11, acesso_conta 8, cancelamento 8, problema_tecnico 12 e outros 11; alta 14, media 20 e baixa 16. A regra do cancelamento entrou na versão `2` do prompt. A rodada de 24 de dezembro de 2026 está em `avaliacao/rodadas/2026-12-24.jsonl`: o Gemini 3.5 Flash-Lite respondeu 49 das 50 mensagens, com 44/49 de categoria, 44/49 de prioridade, 41/49 com as duas certas e 14/14 das prioridades altas, a 1,5 s de mediana e 378 tokens por mensagem. O Gemini 3.8 Flash estourou o prazo de 60 segundos em três chamadas seguidas e a rodada dele parou; como o sistema dá 30 segundos por chamada, o escolhido foi o Flash-Lite. O cliente do GLM-5.3-Flash foi adiado e esse modelo não entrou na comparação.
- **Critério de pronto** — o primeiro PR entrega só um CSV com 50 mensagens fictícias variadas em português, com casos ambíguos, erros de digitação e mensagens curtas e longas. O cabeçalho é `id,mensagem,categoria,prioridade`. Ricardo preenche as colunas `categoria` e `prioridade`, que chegam vazias. O script fica para uma entrega posterior. O script compara Gemini 3.8 Flash (`gemini-3.8-flash`), Gemini 3.5 Flash-Lite (`gemini-3.5-flash-lite`) e GLM-5.3-Flash (`z-ai/glm-5.3-flash`, API gratuita da NVIDIA só para avaliação) usando os mesmos exemplos e respeitando os limites gratuitos. Salva cada resultado assim que chega e retoma de onde parou. Com 20 chamadas por dia, o Gemini 3.8 Flash precisará de três dias para processar os 50 exemplos. Mostra taxas de acerto por categoria e por prioridade com seus denominadores, tempo e tokens. Pytest verifica o cálculo com o cliente falso.

## v1.0 · Integração, README e demonstração (etapa 4)

### T08A · Redesenho visual das três telas (concluída)

- **Terminal responsável** — 2 (Claude Code)
- **Dependências** — T08 concluída e novo `docs/VISUAL.md` aprovado por Ricardo.
- **Arquivos** — `frontend/`, `app/api/` e `tests/api/`. No backend, apenas a rota `GET /api/contagens` do guia visual.
- **Estado** — entregue no PR #12, aprovada por Ricardo e integrada na `main`.
- **Critério de pronto** — redesenhar visualmente as três telas conforme `docs/VISUAL.md` e `docs/referencias/previa.html`, antes da T13. Busca e contagens fazem parte da tarefa. Não adicionar dependências.

### T13 · Integração e testes de falha de ponta a ponta (concluída)

- **Terminal responsável** — 1 (Codex ou Claude Code)
- **Dependências** — T06 a T11 revisadas e aprovadas e T08A concluída. A T13 começa antes da avaliação da T12, que aguarda os rótulos de Ricardo, porque usa só o cliente falso e não depende do resultado da comparação entre modelos.
- **Arquivos** — `compose.yaml`, `.env.example`, `tests/integracao/`.
- **Estado** — entregue no PR #13 e integrada na `main`. A suíte sobe a API e os workers como processos separados do sistema operacional, no mesmo PostgreSQL de teste, e fala com a API por HTTP. O ponto de entrada de teste em `tests/integracao/worker_de_teste.py` roteiriza o cliente falso sem mudar `app/`. Oito testes, um por caso do critério, em cerca de 7,5 s.
- **Critério de pronto** — API e worker rodam como processos distintos com o mesmo PostgreSQL. A suíte com cliente falso comprova que o ticket enviado pelo formulário é salvo, classificado e pode ser acompanhado no painel. Também cobre criação com a IA indisponível, revisão manual após dois JSON inválidos ou falha da API na terceira tentativa, processamento por um único worker, recuperação após queda, revisão manual após a terceira reserva vencida e preservação de uma correção manual.

### T14 · Documentação de execução e limitações (concluída)

- **Terminal responsável** — 1 (Codex ou Claude Code)
- **Dependências** — T13.
- **Arquivos** — `README.md`.
- **Estado** — README escrito para quem chega de fora: o que é o Encaminha, o caminho de um ticket em diagrama, as telas, as decisões técnicas com o motivo de cada uma, o que os testes provam, a avaliação com resultados em andamento, como rodar com Docker, as limitações e as próximas versões. Os comandos do Docker foram verificados em um clone limpo, com projeto Compose e portas próprios, do clone ao primeiro ticket classificado.
- **Critério de pronto** — README explica como configurar o ambiente local, subir API e worker, aplicar migrações, executar avaliação, testes e Ruff e acompanhar o ciclo de um ticket. Registra a ausência de login como limitação conhecida e orienta o uso local com dados fictícios. Os comandos documentados são verificados em um ambiente limpo.

### T15 · Prints e vídeo curto da demonstração

- **Terminal responsável** — 1 (Codex ou Claude Code). O vídeo fica com Ricardo.
- **Dependências** — T13 e T14.
- **Arquivos** — imagens e vídeo em `docs/demo/`, links em `README.md`.
- **Estado** — prints do formulário, do painel e do detalhe entregues em `docs/demo/`, a 1440×900, e ligados ao README. Os 18 tickets fictícios dos prints saem de `docs/demo/dados_de_exemplo.py`, que cobre as cinco categorias, as três prioridades, um pendente, dois em revisão manual, três resolvidos e três conversas do Telegram, refeitos na v1.1 para incluírem o canal. As classificações e as respostas dos prints são de exemplo e seguem as regras de prioridade do briefing e do prompt. Falta só o vídeo, que fica com Ricardo e foi remarcado para a v1.5.
- **Critério de pronto** — prints mostram o formulário, o painel e o detalhe do ticket. O vídeo curto mostra o envio, a classificação pelo worker e uma correção manual. Os exemplos usam dados fictícios e os links do README abrem os artefatos.

## v1.1 · Canal Telegram (etapa 5, concluída)

O cliente escreve ao bot e o ticket nasce com o canal de origem. O atendente lê a
conversa no detalhe, revisa a resposta e envia pelo painel. O envio fica
registrado e pode ser tentado de novo quando falha. A integração usa long
polling curto, sem expor o sistema à internet, e não acrescenta dependências.

A v1.1 tem três processos: API, worker e o processo do Telegram. Só o processo do
Telegram conhece `TELEGRAM_BOT_TOKEN` e só ele fala com a API do bot. A API
nunca chama o Telegram: ela grava a mensagem como pendente de envio, e o
processo do Telegram a envia depois.

A v1.1 foi concluída em 28 de dezembro de 2026, com as quatro tarefas revisadas,
aprovadas por Ricardo e integradas na `main` pelos PRs #16 a #20. Ricardo testou
o canal com o Telegram real: recebimento, junção das mensagens, classificação e
envio funcionaram, e os três ajustes que o teste apontou entraram no PR #19.

A T16 fica só com o terminal 1. Depois que Ricardo aprovar o merge dela, o
terminal 1 coordena a versão pelo Maestri: a T17 vai para o terminal 3 e a T18
para o terminal 2, e as duas correm ao mesmo tempo, cada uma em um `git worktree`
e em uma branch próprios, criados a partir da `main` já com a T16. O terminal 1
revisa as duas entregas e faz a T19. Mudança em `app/db/` ou em `app/api/` passa
pelo terminal 1, que também pode editar todos os caminhos da versão para
integrar as entregas. Cada tarefa continua com uma branch e um PR.

### T16 · Conversa no banco e na API

- **Terminal responsável** — 1 (Codex ou Claude Code)
- **Estado** — entregue no PR #16 e integrada na `main`. A revisão pediu que a marca de espera ignorasse as mensagens de `sistema` e os tickets resolvidos.
- **Dependências** — v1.0 concluída.
- **Arquivos** — `app/formatos.py`, `app/db/`, `app/api/`, `tests/db/`, `tests/api/`.
- **Critério de pronto** — uma migração nova acrescenta `canal` (`formulario` ou
  `telegram`) e `telegram_chat_id` em `tickets`, preservando os dados atuais: o
  e-mail é obrigatório no formulário e opcional no Telegram, o chat é
  obrigatório no Telegram e um índice único parcial garante um só ticket aberto
  por chat. A tabela `mensagens` guarda ticket, autor (`cliente`, `atendente` ou
  `sistema`), texto, data, os ids de chat e de mensagem do Telegram em par
  único, uma chave de envio única e o controle de envio (`pendente`,
  `enviando`, `enviado`, `falhou`, tentativas, próxima tentativa e erro). Cada
  ticket já existente ganha sua primeira mensagem na conversa. `tickets.mensagem`
  continua sendo o texto que a IA classifica e o worker não muda. Na API, o
  detalhe traz o canal e a conversa, e a lista traz o canal e se o cliente
  aguarda resposta. `POST /api/tickets/{id}/mensagens` recebe texto de até 4096
  caracteres e uma chave UUID, grava a mensagem apenas como pendente de envio,
  devolve a mesma mensagem quando a chave se repete e responde 409 quando o
  canal é formulário ou o ticket está resolvido. Há um POST para reenviar uma
  mensagem que falhou, e reabrir devolve 409 claro quando o chat já tem outro
  ticket aberto. A API nunca chama o Telegram. Os testes cobrem a migração com
  dados existentes, a ida e a volta da migração e a concorrência nos índices
  únicos. O frontend atual continua funcionando.

### T17 · Processo do Telegram

- **Terminal responsável** — 3 (Codex)
- **Estado** — entregue nos PRs #17 e #19 e integrada na `main`. A revisão encontrou um `/start` com resposta falha que travava a entrada inteira, e o teste de Ricardo com rede lenta encontrou um timeout de leitura que entregava a mesma resposta três vezes.
- **Dependências** — T16 aprovada e integrada na `main`. Corre em paralelo com a T18.
- **Arquivos** — `app/iniciar_telegram.py`, `app/telegram/`, `app/config.py`,
  `tests/telegram/`, `compose.yaml`, `.env.example`.
- **Critério de pronto** — o processo `app.iniciar_telegram` é o único com
  `TELEGRAM_BOT_TOKEN`: recebe as mensagens por long polling curto e envia as
  pendentes. Ele só confirma o recebimento ao Telegram depois do commit, e a
  duplicata é barrada pelo par de chat e id da mensagem, não pelo `update_id`.
  Aceita apenas conversas privadas. A saudação do `/start` sai fora da fila, por
  não ter ticket a que pertencer. A legenda de uma mídia vale como texto; sem
  legenda e sem ticket aberto, o bot pede texto fora da fila, sem criar ticket e
  sem chamar a IA; sem legenda e com ticket aberto, a conversa registra
  “[Foto ou arquivo enviado pelo Telegram]”, que não entra no texto da IA, e o
  aviso sai pela fila, com autor `sistema`. Uma mensagem nova em um ticket
  pendente que ainda não teve tentativa entra no texto que a IA classifica e
  adia a classificação em 15 segundos, até 60 segundos no total. Dentro de um
  mesmo chat, uma mensagem só sai depois que as anteriores foram enviadas ou
  falharam de vez, de modo que uma nova tentativa não seja ultrapassada pela
  mensagem seguinte. No envio, um 429 respeita o `retry_after`, um 5xx e as
  falhas anteriores à saída do pedido são tentados três vezes, o bot bloqueado
  falha na hora e um resultado incerto vira falha com “pode ter sido entregue”,
  sem reenvio automático. Timeout ou queda depois que o pedido saiu é resultado
  incerto, e na dúvida vale o incerto. Uma mensagem presa em `enviando` depois
  de uma queda também vira falha, e a recuperação roda a cada volta do ciclo.
  Um HTTP 401 encerra o processo com mensagem clara. Os testes usam um cliente
  falso do Telegram, e a regra do envio incerto é provada com um servidor HTTP
  local que aceita a conexão e não responde.

### T18 · Telas da conversa

- **Terminal responsável** — 2 (Claude Code)
- **Estado** — entregue nos PRs #18 e #19 e integrada na `main`. A revisão encontrou a triagem que apagava o rascunho do atendente, e o teste de Ricardo encontrou a ação lenta que prendia a tela do ticket seguinte.
- **Dependências** — T16 aprovada e integrada na `main`. Corre em paralelo com a
  T17. O guia visual aprovado continua valendo. Não adicionar dependências.
  [docs/VISUAL.md](VISUAL.md)
- **Arquivos** — `frontend/`.
- **Critério de pronto** — o painel mostra o canal de cada ticket e destaca quem
  aguarda resposta. O detalhe de um ticket do Telegram mostra a conversa em
  ordem, com o autor de cada mensagem, e tem a caixa de resposta que envia pela
  API com uma chave UUID gerada na tela, de modo que um clique repetido não gera
  mensagem duplicada. O estado do envio aparece em cada mensagem e uma mensagem
  que falhou tem a ação de reenviar. Um ticket do formulário mantém a tela de
  hoje, com “Responder por e-mail”; no Telegram essa ação dá lugar a “Enviar
  pelo Telegram”, porque a resposta sai pelo próprio canal e o cliente do bot
  não informa endereço. Os testes das telas cobrem o envio, a repetição da chave, o
  reenvio e os dois canais.

### T19 · Integração e documentação da v1.1

- **Terminal responsável** — 1 (Codex ou Claude Code)
- **Estado** — suíte de ponta a ponta com os três processos e um servidor local que imita a API do bot, por um ponto de entrada de teste que só troca o endereço. Quinze testes de integração, sete deles do canal. README com o Telegram na abertura, no diagrama, nas decisões, no passo a passo do bot e no print da conversa.
- **Dependências** — T16, T17 e T18, com as duas últimas revisadas pelo terminal 1.
- **Arquivos** — `tests/integracao/`, `compose.yaml`, `.env.example`,
  `README.md`, `docs/`.
- **Critério de pronto** — o Compose sobe os três processos e o README explica
  como criar o bot, onde a chave fica e como acompanhar uma conversa de ponta a
  ponta. A suíte de integração, com o cliente falso do Telegram, comprova que a
  mensagem recebida vira ticket com o canal de origem, que a resposta enviada
  pelo painel chega ao cliente, que uma falha de envio fica registrada e pode
  ser reenviada e que o mesmo chat não abre dois tickets ao mesmo tempo. As
  decisões da versão ficam registradas em [DECISOES.md](DECISOES.md).

## v1.2 · Base de conhecimento (etapa 6)

Textos de apoio que a IA consulta para sugerir a resposta, para a sugestão
deixar de sair só da mensagem do cliente. Hoje o prompt descreve a plataforma de
cursos, mas não conhece o prazo de reembolso nem as formas de pagamento aceitas,
então a sugestão fala em termos gerais e quem atende reescreve quase tudo. A
v1.2 guarda essas regras no banco, procura as que combinam com a mensagem e as
entrega à IA junto do texto do cliente.

As regras ficam na tabela `artigos`, que o atendente mantém pelo painel. Não
existe exclusão: um artigo sai de circulação sendo desativado, porque as
classificações que o usaram continuam apontando para ele. Cada classificação
guarda uma cópia do título e do texto das regras que usou, de modo que editar a
regra depois não reescreve o que a IA leu na época.

A v1.2 tem quatro tarefas. A T20 fica só com o terminal 1. Depois que Ricardo
aprovar o merge dela, o terminal 1 coordena a versão pelo Maestri: a T21 vai
para o terminal 3 e a T22 para o terminal 2, e as duas correm ao mesmo tempo,
cada uma em um `git worktree` e em uma branch próprios, criados a partir da
`main` já com a T20. O terminal 1 revisa as duas entregas e faz a T23. Mudança
em `app/db/` ou em `app/api/` passa pelo terminal 1, que também pode editar
todos os caminhos da versão para integrar as entregas. Cada tarefa continua com
uma branch e um PR.

### T20 · Banco, busca, API e regras iniciais (concluída)

- **Terminal responsável** — 1 (Codex ou Claude Code)
- **Dependências** — v1.1 concluída.
- **Arquivos** — `app/db/`, `app/conhecimento/`, `app/api/`, `app/formatos.py`,
  `tests/db/`, `tests/api/`, `tests/conhecimento/` e
  `avaliacao/artigos_esperados.csv`.
- **Critério de pronto** — uma migração nova cria a tabela `artigos`, com
  título de até 120 caracteres, conteúdo de até 2000, categoria opcional, a
  marca de ativo e as datas de criação e de atualização. Não há exclusão: um
  artigo sai de circulação sendo desativado. Outra tabela guarda as regras
  usadas em cada classificação com uma cópia do título e do texto, de modo que
  editar a regra depois não mude o histórico. A busca fica em um módulo que o
  worker e a avaliação possam chamar: usa a busca textual do PostgreSQL em
  português, dá peso maior ao título, une as palavras da mensagem por OU,
  devolve no máximo 3 resultados, considera só os artigos ativos e se apoia em
  um índice, sem extensão do PostgreSQL e sem dependência nova. Uma mensagem sem
  palavra útil, como “oi”, devolve lista vazia. A API lista, cria, edita, ativa
  e desativa artigos, e o detalhe do ticket traz, na classificação vigente, as
  regras que ela usou. De 12 a 15 regras fictícias da plataforma de cursos ficam
  em um arquivo versionado, com um comando para carregá-las; rodar o comando de
  novo não duplica nem sobrescreve o que foi editado pelo painel. As regras
  cobrem reembolso, cobrança duplicada, formas de pagamento, comprovante, senha
  e bloqueio, troca de e-mail ou telefone, cancelamento, pausa, problema
  técnico, certificado, plano família e novos cursos, e uma delas registra que o
  Telegram só recebe texto, sem foto, áudio ou arquivo. As regras são escritas
  sem consultar `avaliacao/mensagens.csv`, para a medição da busca ser honesta.
  Só depois de prontas as regras, a coluna `artigos_esperados` entra em um
  arquivo separado, `avaliacao/artigos_esperados.csv`, por id de mensagem e
  vazia quando nenhuma regra serve, para Ricardo revisar. A medição conta
  quantas vezes a regra certa aparece entre as 3 primeiras; abaixo de 75%, os
  erros vão para Ricardo antes de qualquer mudança de técnica. Os testes cobrem
  a migração, os limites de tamanho, o artigo inativo fora dos resultados, os
  acentos e o histórico preservado depois de uma edição.
- **Estado** — entregue nos PRs #22 e #23 e integrada na `main`. A tabela
  `artigos` e a cópia histórica em `classificacao_artigos` vieram na migração
  nova. A busca textual em português está em `app/conhecimento/`, com peso maior
  no título e no máximo 3 resultados. As 13 regras ficam em
  `app/conhecimento/regras_iniciais.json`, carregadas por
  `python -m app.carregar_regras`. O PR #23 corrigiu a contradição da regra do
  reembolso, tirou da regra do Telegram o anexo que nenhum canal aceita e fez a
  correção manual que conserva a sugestão herdar as regras da classificação
  anterior.

### T21 · IA, worker e avaliação da busca (concluída)

- **Terminal responsável** — 3 (Codex)
- **Dependências** — T20 aprovada e integrada na `main`. Corre em paralelo com
  a T22. Não adicionar dependências.
- **Arquivos** — `app/ia/`, `app/worker/`, `avaliacao/`, `tests/ia/`,
  `tests/worker/` e `tests/avaliacao/`.
- **Critério de pronto** — o worker busca as regras da mensagem e as passa ao
  cliente de IA. Quando a busca não devolve nada, a classificação segue
  normalmente, sem regra nenhuma. A IA devolve também os ids das regras que
  usou; um id que não estava entre os oferecidos é descartado e registrado no
  log, porque ele não veio da base. A versão 3 do prompt diz que as regras da
  empresa só podem vir dos textos oferecidos: sem regra aplicável, a sugestão
  não inventa prazo, valor nem política, e pede ao cliente o que falta. A
  mensagem do cliente e as regras vão em blocos separados, e uma instrução
  escrita dentro da mensagem do cliente não muda as regras. A avaliação mede a
  busca sem gastar chamada de IA e repete a medição de categoria e de
  prioridade, para comparar o prompt 3 com o 2 nos mesmos exemplos. Os testes
  usam o cliente falso.
- **Estado** — entregue no PR #24 e integrada na `main`. O worker busca até três
  regras, passa os textos à IA e grava só as usadas, com cópia do título e do
  texto, na transação da classificação. O prompt 3 separa o bloco das regras do
  texto do cliente e proíbe prazo, valor ou política fora das regras oferecidas.
  A avaliação mede a busca sem gastar chamada de IA e separa os resultados do
  prompt 2 e do 3. A rodada do prompt 3 fica na T23.

### T22 · Telas da base de conhecimento (concluída)

- **Terminal responsável** — 2 (Claude Code)
- **Dependências** — T20 aprovada e integrada na `main`. Corre em paralelo com
  a T21. O guia visual aprovado continua valendo. Não adicionar dependências.
  [docs/VISUAL.md](VISUAL.md)
- **Arquivos** — `frontend/`.
- **Critério de pronto** — o menu ganha o item “Base de conhecimento”, que
  lista, cria, edita, ativa e desativa artigos. No detalhe do ticket, a sugestão
  mostra as regras que a classificação usou, com o texto da época, e um ticket
  classificado sem regra mostra “Nenhuma regra da empresa foi usada”. Os testes
  das telas cobrem a listagem, a criação, a edição, a ativação e a desativação,
  e os dois casos do detalhe.
- **Estado** — entregue no PR #25 e integrada na `main`. O menu tem “Base de
  conhecimento”, com lista, busca, filtros de categoria e de estado, criação,
  edição, ativação e desativação com confirmação. No detalhe, o bloco “Baseada
  em” mostra as regras da classificação com o texto da época e avisa quando a
  regra foi editada depois. Os limites do artigo entraram no `LIMITES` da API e
  em `frontend/src/api/limites.ts`, com o teste de paridade cobrindo os dois
  lados.

### T23 · Integração, rodada da avaliação e README (concluída)

- **Terminal responsável** — 1 (Codex ou Claude Code)
- **Dependências** — T20, T21 e T22, com as duas últimas revisadas pelo
  terminal 1.
- **Arquivos** — `tests/integracao/`, `compose.yaml`, `.env.example`,
  `README.md` e `docs/`.
- **Critério de pronto** — a suíte de integração, com o cliente falso, comprova
  que um ticket cuja mensagem casa com uma regra chega à IA com ela, que um
  ticket sem regra aplicável é classificado do mesmo jeito e que as regras
  usadas aparecem no detalhe com o texto da época mesmo depois de a regra ser
  editada. A rodada da avaliação compara o prompt 3 com o 2 e mede a busca, e o
  resultado fica registrado aqui. O README explica o que é a base de
  conhecimento, como carregar as regras iniciais e como mantê-las pelo painel.
  As decisões da versão ficam registradas em [DECISOES.md](DECISOES.md).
- **Estado** — entregue no PR #28 e mesclada na `main` em `67755f7`, junto com
  os PRs #26 e #27. A rodada do prompt 3 na IA real **foi feita** por Ricardo em
  29 de dezembro de 2026 e está registrada abaixo.

  Sete testes de ponta a ponta em `tests/integracao/test_base_de_conhecimento.py`,
  sobre as 13 regras do arquivo versionado, com API, worker e Telegram em
  processos separados. Cada um confere o que o worker levou à IA e o que a API
  mostra no detalhe: a regra que chega e aparece, a desativada que não é
  oferecida e continua na base, a reativação, a edição que não mexe no ticket
  antigo, a mensagem sem regra, a correção manual que conserva a sugestão e o
  caminho pelo Telegram.

  Medição da busca, que não gasta cota: **mensagens com regra esperada entre as
  3, 36/42 (86%)**, com 8 mensagens sem regra aplicável, no código do PR #26.
  O número anterior, 37/50 (74%), era a métrica por regra, que o #26 trocou pela
  métrica por mensagem.

  **Rodada do prompt 3 concluída** por Ricardo em 29 de dezembro de 2026, em
  `avaliacao/rodadas/2026-12-29.jsonl`. No Gemini 3.5 Flash-Lite: 49 das 50
  respondidas, categoria 43/49, prioridade 43/49, as duas 40/49, alta 13/13 com
  1 alarme falso, mediana de 1,4 s, 1.081 tokens por mensagem, 5 falhas em 54
  chamadas e regra usada certa 34/49. Cerca de US$ 9 por mês com 500 mensagens
  por dia, contra US$ 5 do prompt 2.

  **Empate com o prompt 2 na classificação**, diferença de uma mensagem em cada
  medida, dentro do ruído de 50 exemplos. O prompt 3 fica porque responde com as
  regras da empresa, não porque classifica melhor. Dos 15 erros de regra: em 6 a
  busca não trouxe a esperada, em 7 trouxe e a IA não usou nenhuma, em 2 a IA
  usou uma a mais — dois problemas diferentes, um da busca e um do prompt.

  Os números foram reconferidos aqui contra o arquivo da rodada e batem com os
  que Ricardo apurou por fora. O relatório da ferramenta usa denominador 50, o
  total de exemplos rotulados; as tabelas de [AVALIACAO.md](AVALIACAO.md) usam
  as respondidas de cada rodada, que é 49 nesta.

  **O que a rodada não pegou.** Um teste manual depois dela mostrou o prompt 3
  respondendo "Atualmente não oferecemos desconto específico para estudantes
  universitários" a uma pergunta sobre desconto de estudante. Nenhuma regra da
  base diz isso: a IA tratou a falta de regra como um "não", e a negativa chega
  ao cliente como política oficial. A medição por categoria e prioridade não
  tinha como mostrar isso, porque a classificação estava certa. Tratado na T29,
  com a versão 4 do prompt.

  O README ganhou a seção da base de conhecimento, com o que ela é, o comando
  da carga inicial e a manutenção pelo painel, mais dois prints novos
  (`docs/demo/base-de-conhecimento.png` e `docs/demo/detalhe-regras.png`),
  gerados pelos dados de exemplo.

## v1.3 · Indicadores (etapa 7)

Números de atendimento no painel: tempo até resolver, volume por categoria e
por prioridade, e com que frequência a equipe mudou o que a IA propôs.

O contrato da rota e as definições estão em [INDICADORES.md](INDICADORES.md),
escritos antes do código: a T26 e a T27 implementam as duas pontas da mesma
conta, e um rótulo que discorde do número faz o indicador enganar quem lê.

Os três indicadores saem de colunas que já existem — `tickets.criado_em`,
`tickets.resolvido_em`, `classificacoes.categoria`, `.prioridade` e `.origem`.
**Nenhuma migração de dados nesta versão.**

Fora do escopo: nada por atendente (não existe coluna de usuário e o login só
chega na v1.4), exportação e comparação entre períodos.

A T25 fica só com o terminal 1 e sai primeiro. Depois que Ricardo aprovar o
merge dela, a T26 e a T27 correm ao mesmo tempo, cada uma em um `git worktree`
e em uma branch próprios. O terminal 1 revisa as duas e faz a T28.

### T25 · Contrato dos indicadores (concluída)

- **Terminal responsável** — 1 (Codex ou Claude Code)
- **Dependências** — v1.2 na `main`. Sai sozinha, antes da T26 e da T27.
- **Arquivos** — `docs/`. Sem código.
- **Critério de pronto** — `docs/INDICADORES.md` traz o contrato de
  `GET /api/indicadores`, o corpo da resposta campo a campo, e as definições de
  período, fuso, classificação vigente, tempo até resolver, corrigidos pela
  equipe e não classificados pela IA, cada uma com o motivo da escolha. As
  decisões da versão ficam em [DECISOES.md](DECISOES.md).

### T26 · Consultas, rota e testes (concluída)

- **Terminal responsável** — 3 (Codex)
- **Dependências** — T25 aprovada e integrada na `main`. Corre em paralelo com
  a T27. Não adicionar dependências.
- **Arquivos** — `app/api/indicadores.py` (módulo novo), `app/api/rotas.py`,
  `app/api/esquemas.py`, `tests/api/` e `tests/avaliacao/`.
- **Critério de pronto** — `GET /api/indicadores?periodo=7|30|90` responde o
  corpo de [INDICADORES.md](INDICADORES.md), com o padrão 30 e 422 para valor
  fora dos três. Os testes cobrem, no mínimo: ticket reaberto e resolvido de
  novo contando uma vez só; período sem ticket nenhum respondendo 200 com
  mediana nula e as listas completas em zero; a virada do dia no fuso
  `America/Fortaleza`, com um ticket das 22h ficando no dia certo; o período
  incluindo hoje; várias classificações da IA no mesmo ticket, valendo a
  última delas; várias correções no mesmo ticket contando uma vez; a correção
  que mudou só a resposta sugerida **não** contando; **a IA que falhou e a
  equipe classificou à mão**, que continua em `nao_classificados_pela_ia` e
  entra no volume; **a correção desfeita**, em que a equipe mudou e voltou ao
  que a IA dissera, que **não** conta como corrigida; e **a soma dos três
  grupos** dando `tickets_no_periodo`. Índice novo só se o
  `EXPLAIN (ANALYZE, BUFFERS)` com volume grande mostrar ganho, e o plano fica
  registrado no PR.
- **Ajuste a incluir nesta tarefa** — isolar o registro de ensaio do prompt 3
  em `tests/avaliacao/test_cli.py`. Hoje
  `test_ensaio_padrao_nao_altera_resultados_reais` troca `REGISTRO_PADRAO` e
  `REGISTRO_ENSAIO`, mas não `REGISTRO_ENSAIO_PROMPT_3`; como o prompt 3 é o
  padrão, quem roda `python -m avaliacao --cliente falso` localmente deixa
  `avaliacao/resultados-ensaio-prompt-3.jsonl` no worktree e o teste passa a
  falhar. Troque os três registros no teste.

### T27 · Página de indicadores (concluída)

- **Terminal responsável** — 2 (Claude Code)
- **Dependências** — T25 aprovada e integrada na `main`. Corre em paralelo com
  a T26, lendo o contrato de [INDICADORES.md](INDICADORES.md) enquanto a rota
  não existe. Não adicionar dependências.
- **Arquivos** — `frontend/`.
- **Critério de pronto** — a página `/painel/indicadores` entra no menu, logo
  abaixo de "Base de conhecimento", no visual atual do painel. Mostra o tempo
  até resolver com a quantidade de tickets, os dois volumes em **barras
  horizontais simples, sem biblioteca de gráficos**, os corrigidos pela equipe
  como "9 de 54", e os pendentes e os não classificados pela IA em números
  separados. O seletor de período oferece 7, 30 e 90 dias e a tela diz em que
  fuso está contando. O rótulo é **"Corrigidos pela equipe"**, nunca "acerto da
  IA". Os três estados — carregando, vazio e erro — são distintos entre si, e o
  vazio não se confunde com falha. Funciona no celular.

  Os testes usam uma **API falsa que segue o contrato** de
  [INDICADORES.md](INDICADORES.md), não a rota de verdade: a T26 corre em
  paralelo e a tela não pode ficar esperando por ela. Entregue **prints em 1440
  e em 390 de largura**. Leia o guia visual antes de editar `frontend/`:
  [VISUAL.md](VISUAL.md).

### T28 · Integração, README e print (concluída)

- **Terminal responsável** — 1 (Codex ou Claude Code)
- **Dependências** — T26 e T27, as duas revisadas pelo terminal 1.
- **Arquivos** — `tests/integracao/`, `README.md` e `docs/`.
- **Critério de pronto** — um teste de ponta a ponta cria tickets com
  resolução, correção e reabertura, e confere que a tela e a rota contam a
  mesma coisa. O README ganha a seção dos indicadores, com o print da página e
  a ressalva da reabertura. As decisões ficam em [DECISOES.md](DECISOES.md).
- **Estado** — a v1.3 inteira entregue e mesclada. T25 no PR #31, o ajuste do
  contrato no #32, T26 no #35, T27 no #34, os dois textos no #36 e esta tarefa
  no #38, mesclado em `4879fe4`.

  Cinco testes de ponta a ponta em
  `tests/integracao/test_indicadores_ponta_a_ponta.py`: o ticket entra pelo
  formulário, o worker o classifica em outro processo, e a correção, a
  resolução e a reabertura passam pela API, como passariam pela tela. Cobrem o
  período vazio, o ticket classificado pelo worker, a correção que conta uma
  vez e a desfeita que não conta, resolver e reabrir, e a soma dos três grupos
  com um ticket de cada tipo.

  **540 testes de Python e 332 das telas**, Ruff limpo, com lint, typecheck e
  build verdes no `frontend/`.

  O README ganhou a seção dos indicadores com o print
  (`docs/demo/indicadores.png`), gerado pelos dados de exemplo.

## Prompt 4 · a falta de regra deixa de ser um "não"

Saiu da rodada do prompt 3, na T23: perguntado sobre assunto que a base não
cobre, ele respondia que a empresa não oferece aquilo, sem regra nenhuma dizer
isso. Não é uma versão do produto, é um conserto do prompt, e sai antes da v1.4
porque a v1.4 publica o sistema — uma política inventada chegando ao cliente é
pior depois de publicado.

### T29 · Prompt 4 e sondagem sem regra (concluída)

- **Terminal responsável** — 3 (Codex)
- **Dependências** — a rodada do prompt 3, registrada na T23.
- **Arquivos** — `app/ia/`, `avaliacao/`, `tests/ia/` e `tests/avaliacao/`.
- **Critério de pronto** — a versão 4 do prompt trata a ausência de regra como
  ausência de informação, e não como negativa. A sondagem mede isso por leitura
  das respostas a oito perguntas que a base não cobre, porque acerto de
  categoria não enxerga esse defeito.
- **Estado** — entregue no PR #37, mesclado em `0e9bdf0`. As três rodadas que
  faltavam foram feitas por Ricardo em 30 de dezembro de 2026 e estão
  registradas abaixo. A ativação do prompt 4 no sistema é a T29A.

  **Rodada do prompt 4 nas 50 mensagens**, em
  `avaliacao/rodadas/2026-12-30-prompt-4.jsonl`, no Gemini 3.5 Flash-Lite: as
  50 de 50 respondidas, categoria 46/50, prioridade 42/50, as duas 40/50, alta
  14/14 com 2 alarmes falsos (M033 e M040), mediana de 1,9 s, 1.139 tokens por
  mensagem, regra usada certa 33/50 e 10 falhas em 60 chamadas, todas HTTP 503.
  Cerca de US$ 9 por mês com 500 mensagens por dia, o mesmo do prompt 3.

  **Classificação equivalente à do prompt 3**: categoria sobe de 88% para 92%,
  prioridade cai de 88% para 84% e as duas juntas ficam em 80% contra 82% —
  diferenças de uma ou duas mensagens, dentro do ruído de 50 exemplos.

  **As duas sondagens sem regra**, em
  `avaliacao/rodadas/2026-12-30-sem-regra-prompt-3.jsonl` e
  `...-prompt-4.jsonl`. O prompt 3 afirmou algo que nenhuma regra sustenta em
  **6 das 7** perguntas que respondeu (S001, S003, S004, S006, S007 e S008; a
  S002 falhou com 503). O prompt 4, em **1 de 8** (S007, que disse que as aulas
  são acessíveis "de qualquer lugar do mundo"). O pior caso do prompt 3 é a
  S008, que negou haver plano para vários usuários **contradizendo a regra do
  plano família**, que existe na base. A leitura das respostas foi feita por IA.

  **O custo do prompt 4 é usar menos regra**: dos 17 erros de uso de regra, em 6
  a busca não trouxe a esperada e em 11 trouxe e a IA não usou nenhuma. No
  prompt 3 eram 6 e 7, mais 2 em que ele usou uma regra a mais. A busca é a
  mesma nas duas rodadas e erra nas mesmas 6 mensagens.

  **Conclusão: o prompt 4 entra.** Ele quase elimina a política inventada, com
  classificação equivalente, e o preço é usar menos regra — uma resposta mais
  pobre custa menos que uma informação errada entregue como oficial. A sugestão
  continua exigindo revisão humana antes de ir ao cliente.

  Os números foram reconferidos aqui contra os arquivos das rodadas, com as
  próprias funções de `avaliacao/`, e batem com os que Ricardo apurou por fora.

### T29A · Ativar o prompt 4 (concluída)

- **Terminal responsável** — 1 (Codex ou Claude Code)
- **Dependências** — T29 e as três rodadas de 30 de dezembro de 2026.
- **Arquivos** — `app/ia/`, `avaliacao/`, `tests/` e `.github/workflows/ci.yml`.
- **Critério de pronto** — `VERSAO_PROMPT` passa a `4` e o padrão da avaliação
  herda esse valor, em vez de ter um literal próprio. Os prompts 2 e 3 seguem
  escolhíveis por `--versao-prompt`. A rodada das 50 mensagens passa a gravar
  `resposta_sugerida`, e as linhas antigas, sem o campo, continuam legíveis. Os
  testes provam que o worker usa e grava a versão 4, sem IA real. A CI passa a
  rodar também em push na `main`.
- **Estado** — entregue no PR #39.

## v1.4 · Login e publicação (etapa 8)

Os dois requisitos que faltam para o sistema sair do uso local: **autenticação
no painel** e o **sistema publicado**. O formulário público e o envio de ticket
continuam abertos, e o Telegram não muda — o que muda para ele é o limite por
chat.

O contrato está em [LOGIN.md](LOGIN.md), escrito antes do código, na T30: quem
acessa cada rota, como é a sessão, como a senha é guardada, onde ficam os
contadores, o que a demonstração mostra, o teto de chamadas à IA e os limites por
remetente. A T32 e a T33 implementam as duas pontas do mesmo login, e um 401 que
a tela não espera trava o painel.

Uma variável, `AMBIENTE`, com `local` ou `publicado`, decide junto as três coisas
que mudam quando o sistema sai da máquina: o `Secure` no cookie, o desligamento
de `/docs`, `/redoc` e `/openapi.json` — hoje abertos — e a leitura do cabeçalho
do proxy.

A **hospedagem ainda não está decidida**, e é de propósito: tudo funciona
localmente antes.

Fora do escopo: cadastro aberto, recuperação de senha, captcha, papéis e
permissões, e indicadores por atendente.

A T30 sai primeiro e sozinha. Depois, **a T31, a T33 e a T34 correm ao mesmo
tempo**, cada uma em um `git worktree` e em uma branch próprios, criados da
branch da T30. A T32 espera a T31 na `main` e a T35 espera a T32; o terminal 1
revisa tudo e faz a T36.

A T30 a T34 estão na `main`, pelos PRs #39 a #46. A T35 e a T36 estão no PR #47,
em revisão. Com elas, **tudo o que a versão prometeu está implementado e testado
localmente**: login no painel, demonstração sem login com toda escrita recusada,
teto diário da IA e limites por remetente. **Falta só escolher onde publicar** —
decisão de fora do código, e de propósito: `AMBIENTE=publicado`,
`ORIGENS_PERMITIDAS` e `PROXY_CONFIAVEL` já existem e já são testados.

### T30 · Contrato do login e da publicação (concluída)

- **Terminal responsável** — 1 (Codex ou Claude Code)
- **Dependências** — v1.3 na `main`. Sai sozinha, antes de todas as outras.
- **Arquivos** — `docs/` e `AGENTS.md`. Sem código.
- **Critério de pronto** — [LOGIN.md](LOGIN.md) traz quem acessa cada rota, o
  desenho da sessão e do cookie, como a senha é guardada, onde ficam os
  contadores, o modo de demonstração, o teto diário de chamadas à IA, os limites
  por IP e por chat, a divisão entre os três terminais, a ordem das tarefas e os
  testes obrigatórios de cada uma, cada decisão com o motivo. As decisões ficam
  em [DECISOES.md](DECISOES.md).

### T31 · Banco, senha, sessões e contadores (concluída)

- **Terminal responsável** — 1 (Codex ou Claude Code)
- **Dependências** — T30. Corre em paralelo com a T33 e a T34. Não adicionar
  dependências.
- **Arquivos** — `app/db/`, `app/autenticacao/` (módulo novo),
  `app/criar_usuario.py` (novo), `app/config.py`, `tests/db/` e
  `tests/autenticacao/`.
- **Critério de pronto** — a migração `0005` cria `usuarios`, `sessoes` e
  `limites_de_acesso`. A senha usa `hashlib.scrypt` da biblioteca padrão, com
  **mínimo de 12 caracteres**, sal de 16 bytes por usuário e os parâmetros
  gravados junto do hash, para poderem subir depois sem invalidar as senhas
  existentes. **No máximo duas verificações de senha ao mesmo tempo**, por causa
  dos 32 MiB de cada uma. A sessão guarda o **hash** do token, nunca o token, e
  há como apagar as vencidas. Os contadores ficam em tabela, com o **endereço em
  hash**, **IPv6 por `/64`** e as **linhas apagadas depois da janela**: 5 falhas
  em 15 minutos por par usuário + IP e 20 por IP, **nunca só por usuário**.
  `python -m app.criar_usuario` cria **e troca** senha, pedindo-a sem ecoar e sem
  recebê-la por argumento, e **a troca apaga todas as sessões do usuário**. Os
  testes obrigatórios estão em
  [LOGIN.md](LOGIN.md#t31--banco-senha-sessões-e-contadores).

### T32 · Login na API e painel protegido (concluída)

- **Terminal responsável** — 2 (Claude Code)
- **Dependências** — T31 aprovada e integrada na `main`. Não adicionar
  dependências.
- **Arquivos** — `app/api/`, `app/main.py` e `tests/api/`.
- **Critério de pronto** — `POST /api/sessao`, `GET /api/sessao` e
  `DELETE /api/sessao` conforme [LOGIN.md](LOGIN.md#sessão), **com o corpo
  campo a campo da tabela do contrato**, que é o que a T33 já consumiu. Toda rota do painel
  exige sessão e responde 401 sem ela, com `Cache-Control: no-store` na resposta;
  `GET /health`, `GET /api/saude` e `POST /api/tickets` continuam abertas. Com
  `AMBIENTE=publicado`, `/docs`, `/redoc` e `/openapi.json` respondem 404. O
  cookie sai `HttpOnly`, `SameSite=Lax`, `Max-Age` igual à validade e `Secure`
  fora do ambiente local, e o token **não aparece no corpo da resposta** — mas
  **quem decide a validade é a tabela**. As rotas que escrevem conferem o
  `Origin`. O limite de tentativas é **conferido antes do `scrypt`**, e o login
  apaga as sessões vencidas. O formulário tem limite por IP, com o endereço vindo
  do cabeçalho do proxy só quando o proxy é confiável. Os testes obrigatórios
  estão em [LOGIN.md](LOGIN.md#t32--login-na-api-e-painel-protegido) — entre
  eles, o que enumera as rotas a partir do próprio roteador, para uma rota nova
  nascer protegida.

### T33 · Telas de login (concluída)

- **Terminal responsável** — 2 (Claude Code)
- **Dependências** — T30. Corre em paralelo com a T31 e a T34, contra uma API
  falsa que segue o contrato. Não adicionar dependências.
- **Arquivos** — `frontend/`.
- **Critério de pronto** — a tela de entrada no visual atual do painel, o
  redirecionamento de qualquer 401 para ela, e o "Sair" no menu. O formulário
  público continua acessível sem login. A senha errada mostra um aviso que não
  diz se o usuário existe, e o 429 do limite de tentativas **diz quanto esperar**
  sem se confundir com senha errada. Os três estados — enviando, erro de
  credencial e erro de rede — são distintos entre si. Funciona no celular. Os
  testes usam uma API falsa que segue [LOGIN.md](LOGIN.md), e a entrega traz
  prints em 1440 e em 390 de largura. Leia o guia visual antes de editar
  `frontend/`: [VISUAL.md](VISUAL.md). Os testes obrigatórios estão em
  [LOGIN.md](LOGIN.md#t33--telas-de-login).

### T34 · Teto da IA e limite no Telegram (concluída)

- **Terminal responsável** — 3 (Codex)
- **Dependências** — T30. Corre em paralelo com a T31 e a T33. **Não depende da
  T31**: conta de `tentativas_ia` e de `mensagens`, que já existem. Não
  adicionar dependências.
- **Arquivos** — `app/worker/`, `app/telegram/`, `app/config.py`,
  `tests/worker/` e `tests/telegram/`.
- **Critério de pronto** — um teto diário de chamadas à IA para o sistema
  inteiro, contado de `tentativas_ia` e incluindo a repetição imediata. **O dia
  é `America/Los_Angeles`**, porque é à meia-noite do Pacífico que a cota do
  Google renova — 5h em Fortaleza, ou 4h no horário de verão. **A conferência
  vem antes da reserva**, com folga de duas chamadas para a reserva inteira e
  **contando as reservas em andamento de outros workers**: ao atingir o teto o
  ticket fica `pendente` e segue quando a cota renovar, **sem gastar as três
  tentativas**. No Telegram, limite por chat, sem criar ticket nem chamar a IA, e
  **um único aviso por janela**. Os testes obrigatórios estão em
  [LOGIN.md](LOGIN.md#t34--teto-da-ia-e-limite-no-telegram).

### T35 · Modo demonstração (em revisão)

- **Terminal responsável** — 1 (Codex ou Claude Code)
- **Dependências** — T32 aprovada e integrada na `main`.
- **Arquivos** — `app/api/`, `app/demonstracao/` (módulo novo), `app/config.py`,
  `compose.yaml`, `.env.example`, `docs/demo/`, `tests/api/` e
  `tests/demonstracao/`.
- **Critério de pronto** — um serviço no **mesmo `compose.yaml`, com profile
  próprio**, banco e volume próprios, sem login e com **toda escrita recusada no
  servidor**, inclusive `POST /api/tickets`. Ele **lê apenas
  `DEMONSTRACAO_DATABASE_URL` e se recusa a iniciar sem essa variável ou se ela
  for igual a `DATABASE_URL`** — é a trava que impede ligar o modo por engano e
  abrir o painel real sem login. O serviço não recebe `GEMINI_API_KEY` nem
  `TELEGRAM_BOT_TOKEN`. Os dados são **recarregados por comando, ao iniciar e
  uma vez por dia**, porque as datas são relativas à carga; os exemplos e a
  gravação **mudam para um módulo em `app/`**, que o script de `docs/demo`
  passa a usar, porque o `.dockerignore` não leva `docs/` para a imagem. Os
  testes obrigatórios estão em [LOGIN.md](LOGIN.md#t35--modo-demonstração). Esta
  é a exceção em que o terminal 1 edita `app/api/`, porque é a dependência de
  sessão da T32 ganhando um desvio.

### T36 · Integração, publicação e README (em revisão)

- **Terminal responsável** — 1 (Codex ou Claude Code)
- **Dependências** — T31 a T35, todas revisadas pelo terminal 1.
- **Arquivos** — `tests/integracao/`, `compose.yaml`, `.env.example`,
  `README.md` e `docs/`.
- **Critério de pronto** — um teste de ponta a ponta mostra o ticket entrando
  pelo formulário sem login, o worker classificando em outro processo e o painel
  só mostrando depois do login; outro mostra a demonstração abrindo o painel sem
  login e recusando a escrita. O README ganha a seção do login e da
  demonstração, e a limitação "sem login" sai da lista. **O `compose.yaml` e o
  `.env.example` passam a repassar todas as variáveis novas da v1.4**, que hoje
  não chegam aos contêineres: os serviços do Compose listam variável por
  variável, e `AMBIENTE`, `ORIGENS_PERMITIDAS`, `SESSAO_VALIDADE_HORAS`,
  `PROXY_CONFIAVEL`, os tetos de login e de formulário, `IA_TETO_DIARIO_CHAMADAS`,
  `TELEGRAM_LIMITE_MENSAGENS_HORA` e `DEMONSTRACAO_DATABASE_URL` ficaram de fora.
  No Docker, cada uma delas hoje cai no padrão do código, então a publicação
  subiria com `AMBIENTE=local` — sem `Secure` no cookie e com `/docs` aberta —
  por esquecimento, e não por decisão. As decisões ficam em
  [DECISOES.md](DECISOES.md).

## v1.5 · Ajustes visuais e vídeo

Planejada para depois da v1.4. Acabamento das telas e o vídeo curto da
demonstração, que ficou pendente na T15.
