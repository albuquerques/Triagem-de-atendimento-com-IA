# Encaminha

Encaminha é um sistema de triagem de atendimento: o cliente escreve por um
formulário e cada mensagem vira um ticket classificado por IA em categoria e
prioridade, com um assunto e uma resposta sugerida. O atendente abre o painel
já com a fila organizada, corrige o que a IA errou e responde.

![Painel do Encaminha com a fila de tickets abertos](docs/demo/painel.png)

## O problema e o caminho de um ticket

Em um atendimento pequeno, as mensagens chegam todas no mesmo lugar e sem
ordem: uma cobrança em duplicidade fica atrás de uma dúvida sobre boleto, e
quem atende perde tempo lendo tudo para decidir o que é urgente. A triagem é um
trabalho repetitivo e é a parte que a IA faz bem.

O ticket segue sempre o mesmo caminho:

```mermaid
flowchart LR
  C[Cliente] -->|formulário| API[API]
  API -->|salva como pendente| DB[("PostgreSQL<br/>banco e fila")]
  DB -->|reserva o próximo| W[Worker]
  W <-->|classifica| IA[Modelo de IA]
  W -->|classificado, ou revisão manual| DB
  DB --> P[Painel do atendente]
  P -->|correção manual| DB
```

A API responde ao cliente assim que grava o ticket. A classificação acontece
depois, no worker, e nada do que acontece com a IA muda a confirmação que o
cliente já recebeu.

## As telas

**Formulário público** — nome, e-mail e mensagem. É tudo o que o cliente vê.

![Formulário público do Encaminha](docs/demo/formulario.png)

**Painel** — é o print do começo: a fila com prioridade, assunto, cliente,
categoria, status e chegada, com busca e filtros. O menu separa Abertos,
Revisão manual e Resolvidos. Um ticket ainda sem classificação aparece com o
começo da mensagem no lugar do assunto.

**Detalhe** — a mensagem inteira, a classificação vigente e a resposta sugerida
pela IA, que o atendente copia, corrige ou envia por e-mail.

![Detalhe de um ticket com a sugestão da IA](docs/demo/detalhe.png)

Os prints usam dados fictícios criados por
[`docs/demo/dados_de_exemplo.py`](docs/demo/dados_de_exemplo.py). As
classificações e as respostas sugeridas que aparecem neles são exemplos
escritos para a demonstração, não a saída de uma chamada real à IA.

## Decisões técnicas

**O ticket é salvo antes de qualquer chamada à IA.** A rota de criação grava o
ticket como pendente e responde. Se a IA estiver fora do ar, lenta ou sem cota,
o cliente continua recebendo a confirmação e nenhuma mensagem se perde: a fila
só fica maior.

**O PostgreSQL é o banco e também a fila.** Um ticket pendente com a data da
próxima tentativa vencida é um item da fila, e a reserva é um
`SELECT … FOR UPDATE SKIP LOCKED` seguido do incremento da tentativa, na mesma
transação. Para um sistema deste tamanho, isso evita somar Redis ou Celery à
stack e mantém o estado do ticket e o estado da fila no mesmo lugar.

**Dois processos, API e worker.** A API precisa responder rápido; a
classificação pode levar segundos e esperar o limite por minuto da camada
gratuita. Separados, uma chamada lenta à IA nunca segura uma requisição do
cliente, e dá para derrubar ou reiniciar o worker sem derrubar o site.

**Revisão manual em vez de insistir.** Duas respostas fora do formato na mesma
reserva, ou uma falha da API na terceira tentativa, encerram a triagem
automática e mandam o ticket para revisão manual. É melhor um humano decidir do
que gastar cota repetindo uma chamada que já falhou — e o atendente vê, no
painel, exatamente o que ficou parado.

**A primeira nova tentativa vem logo.** Depois da primeira falha da IA o ticket
volta à fila em 30 segundos; da segunda em diante, em 5 minutos. A maior parte
das falhas passa em segundos, e no Telegram há alguém do outro lado esperando
uma resposta. Os dois intervalos ficam em
`WORKER_PRIMEIRO_REAGENDAMENTO_SEGUNDOS` e `WORKER_REAGENDAMENTO_SEGUNDOS`.

**A correção humana não é sobrescrita.** O worker só grava a classificação se a
reserva ainda estiver vigente e o ticket continuar pendente. Se o atendente
classificou à mão enquanto a chamada acontecia, a resposta da IA que chega
depois é descartada. Quem corrigiu não vê o próprio trabalho desaparecer.

## O que os testes provam

São 306 testes de Python e 171 das telas, todos com um cliente de IA falso e
determinístico: a suíte roda sem chave, sem rede e sem custo.

Os testes de ponta a ponta sobem a API e os workers como processos separados do
sistema operacional, no mesmo PostgreSQL, e conversam com a API por HTTP. Cada
caso abaixo é um teste:

- o ticket enviado pelo formulário é salvo, classificado pelo worker e aparece
  no painel e no detalhe;
- com a IA fora do ar o envio continua sendo confirmado, e o ticket fica
  pendente com uma tentativa gasta;
- duas respostas fora do formato na mesma reserva levam à revisão manual;
- uma falha da API na terceira tentativa leva à revisão manual;
- a terceira reserva vencida leva à revisão manual sem uma quarta reserva e sem
  nova chamada à IA;
- com dois workers disputando a fila, só um reserva e classifica o ticket;
- derrubado com `SIGKILL` no meio de uma classificação, o worker não deixa
  rastro pela metade: o ticket volta à fila quando a reserva vence e outro
  worker conclui;
- a correção manual gravada durante a chamada é preservada quando a IA
  responde depois.

## Avaliação dos modelos

O método está versionado em [`avaliacao/`](avaliacao): 50 mensagens fictícias
em português, com casos ambíguos, erros de digitação e mensagens curtas e
longas. Os rótulos de categoria e prioridade foram propostos por IA e revisados
por mim. O script roda os mesmos exemplos em cada modelo, respeita a cota por
minuto e por dia da camada gratuita, grava cada resultado assim que ele chega e
retoma de onde parou. A rodada de 24 de dezembro de 2026 está em
[`avaliacao/rodadas/2026-12-24.jsonl`](avaliacao/rodadas/2026-12-24.jsonl), com
uma linha por chamada.

### Gemini 3.5 Flash-Lite, prompt 2

Respondeu 49 das 50 mensagens.

| Medida | Resultado |
| --- | --- |
| Categoria certa | 44/49 (90%) |
| Prioridade certa | 44/49 (90%) |
| As duas certas | 41/49 (84%) |
| Prioridade alta encontrada | 14/14, com 1 alarme falso |
| Tempo por mensagem | 1,5 s de mediana |
| Tokens por mensagem | 378 |
| Chamadas com falha | 5 de 54 |

O alarme falso é uma mensagem marcada como alta sem ser. Nenhuma urgência real
passou despercebida, que é o erro que mais custa em uma fila de atendimento.

Das 8 mensagens em que ele errou, 6 estavam entre as 14 sinalizadas como
ambíguas na proposta dos rótulos, antes da rodada: M006, M009, M016, M020,
M025, M026, M032, M033, M034, M036, M037, M042, M045 e M049.

**Custo estimado:** cerca de US$ 5 por mês para 500 mensagens por dia, aos
preços de US$ 0,30 por milhão de tokens de entrada e US$ 2,50 por milhão de
tokens de saída, consultados em 24 de dezembro de 2026.

### Gemini 3.8 Flash

Três chamadas seguidas estouraram o prazo de 60 segundos do script e a rodada
parou. O sistema dá no máximo 30 segundos por chamada, metade do prazo total de
processamento, então esse modelo não cabe aqui e o escolhido foi o Flash-Lite.
Como nenhuma chamada chegou a responder, ele não tem nota de acerto.

### GLM-5.3-Flash

Ficou para depois: o cliente dele ainda não foi implementado, então esse modelo
não entrou nesta rodada.

### Limites deste método

São 50 mensagens fictícias e um único revisor dos rótulos. Os números servem
para escolher o modelo deste projeto; não dá para generalizar a partir deles.

## Como rodar

Você precisa de Docker e Git. Do clone ao primeiro ticket:

```bash
git clone https://github.com/albuquerques/Triagem-de-atendimento-com-IA.git
cd Triagem-de-atendimento-com-IA
cp .env.example .env

# Sobe o PostgreSQL, a API com as telas e o worker.
docker compose --profile worker up -d --build

# Cria as tabelas.
docker compose run --rm api python -m alembic upgrade head
```

Abra <http://localhost:8000>, envie uma mensagem pelo formulário e veja o
ticket em <http://localhost:8000/painel>. Em alguns segundos o worker o
classifica.

O padrão é o cliente de IA falso: ele responde sempre a mesma classificação,
sem rede e sem chave, e serve para ver o sistema funcionando de ponta a ponta.

Para usar o Gemini de verdade, pegue uma chave gratuita no
[Google AI Studio](https://aistudio.google.com/), escreva no `.env`:

```bash
IA_CLIENTE=gemini
GEMINI_API_KEY=sua-chave
```

e recrie o worker, que é o único processo que usa a chave:

```bash
docker compose --profile worker up -d worker
```

A chave fica só no `.env` do backend: ela não entra no build do React, nos logs
nem na API. O `.env.example` tem todas as variáveis, inclusive as portas, que
podem ser trocadas quando 8000 ou 5432 já estiverem ocupadas.

Para parar tudo: `docker compose --profile worker down`.

## Testes, Ruff e avaliação

Para mexer no código, use Python 3.12 com `pip install -e '.[dev]'` e suba só o
banco de teste. `DATABASE_TEST_URL` vem do `.env`:

```bash
docker compose --profile teste up -d db-teste
DATABASE_URL="$DATABASE_TEST_URL" python -m alembic upgrade head
python -m pytest
python -m ruff check .
```

As telas têm as próprias verificações, dentro de `frontend/`:

```bash
npm ci && npm run lint && npm run typecheck && npm test && npm run build
```

A avaliação dos modelos é um comando à parte. O ensaio com o cliente falso
percorre o fluxo inteiro sem rede e sem chave:

```bash
python -m avaliacao --cliente falso   # ensaio, sem chamar modelo nenhum
python -m avaliacao                   # rodada real, dentro das cotas do dia
python -m avaliacao --so-relatorio    # só relê o que já foi gravado
```

## Limitações

- **Sem login.** O painel não tem autenticação: qualquer pessoa com o endereço
  abre a fila. Por isso o sistema é para uso local.
- **Uso local.** Ele roda na sua máquina com Docker Compose, não está publicado
  e não foi preparado para a internet.
- **Dados fictícios.** As mensagens, as pessoas e os endereços deste repositório
  são inventados. Nada aqui é dado real de cliente.

## Próximas versões

- **v1.1 — Telegram.** O cliente escreve ao bot e o ticket nasce com o canal de
  origem. O atendente lê a conversa no detalhe, revisa a resposta e envia pelo
  painel, com registro do envio e nova tentativa quando falha. Um terceiro
  processo cuida do canal por long polling e é o único a conhecer a chave do
  bot; a API nunca chama o Telegram.
- **v1.2 — base de conhecimento.** Textos de apoio que a IA consulta para
  sugerir a resposta, em vez de escrever só a partir da mensagem do cliente.
- **v1.3 — indicadores.** Volume por categoria e prioridade, tempo até a
  resolução e acerto da IA, dentro do painel.
- **v1.4 — login e publicação.** Autenticação no painel e o sistema publicado,
  que são os dois requisitos que faltam para sair do uso local.
- **v1.5 — ajustes visuais e vídeo.** Acabamento das telas e o vídeo curto da
  demonstração, que ainda falta.

## Como este projeto foi construído

Programei com agentes de IA, em terminais paralelos com escopos separados:
planejamento e base, API e telas, worker e avaliação. O trabalho foi dividido em
tarefas pequenas, uma branch e um pull request por tarefa.

Cada PR passou por revisão — minha e de outra IA — e só entrou na `main` com os
testes e o Ruff verdes no GitHub Actions. O plano, as decisões técnicas e o
histórico das tarefas estão em [`docs/`](docs).

## Stack

FastAPI · Uvicorn · SQLAlchemy 2 · Psycopg 3 · Alembic · PostgreSQL 17 ·
React · TypeScript · Vite · Tailwind · shadcn/ui · Pytest · Vitest · Ruff ·
Docker Compose · GitHub Actions
