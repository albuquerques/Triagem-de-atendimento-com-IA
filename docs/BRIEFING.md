# Briefing do Encaminha (v1)

## Objetivo
Receber mensagens de clientes, classificá-las com IA e não perder nenhuma, mesmo quando a IA falhar.
Projeto de portfólio: pequeno, testado, documentado e fácil de executar. O Ricardo precisa entender e saber explicar cada parte.

A empresa fictícia é uma plataforma de cursos online por assinatura. O nome Encaminha aparece no topo das telas, no título da página e no título da API.

## Funcionalidades
1. **Formulário público:** a tela envia nome, e-mail e mensagem para a API em JSON. O ticket é salvo antes de qualquer chamada à IA. O formulário usa fundo cinza claro e cartão branco, omite “para acompanhar o pedido” e a API rejeita caracteres nulos com HTTP 422.
2. **Classificação:** a IA devolve JSON com categoria, prioridade, assunto e resposta sugerida.
3. **Painel:** lista de tickets com filtros por status de triagem, categoria, prioridade e resolução. Mostra Abertos por padrão, com as opções Resolvidos e Todos.
4. **Detalhe do ticket:** mensagem, classificação e resposta sugerida. Permite classificar ou corrigir manualmente, marcar tickets classificados como resolvidos e reabri-los.
5. **Avaliação:** script que compara Gemini 3.8 Flash, Gemini 3.5 Flash-Lite e GLM-5.3-Flash em acerto por categoria e prioridade, tempo e tokens. Usa 50 mensagens fictícias com rótulos revisados por Ricardo e respeita as cotas gratuitas. GLM-5.3-Flash usa a API de avaliação da NVIDIA.

- Categorias: `financeiro`, `acesso_conta`, `cancelamento`, `problema_tecnico`, `outros`
- Prioridades: `alta` para cobrança indevida, cliente sem acesso ou serviço parado, `media` quando atrapalha mas dá para usar, e `baixa` para dúvida, sugestão ou elogio. Um pedido de cancelamento sem problema mais urgente é `media`; só uma dúvida sobre cancelamento é `baixa`.
- Status: `pendente`, `classificado`, `revisao_manual`

## Regras de falha
- JSON inválido: tentar mais uma vez na hora, dentro da mesma reserva. Se a segunda resposta também for inválida, `revisao_manual`.
- API da IA fora do ar ou timeout, inclusive na repetição imediata: o ticket continua `pendente` e é reagendado enquanto houver tentativas disponíveis. Uma falha na terceira tentativa leva a `revisao_manual`. A primeira nova tentativa vem em 30 segundos, por `WORKER_PRIMEIRO_REAGENDAMENTO_SEGUNDOS`, e as seguintes em 5 minutos, por `WORKER_REAGENDAMENTO_SEGUNDOS`.
- Toda chamada à IA fica registrada, com sucesso ou erro, inclusive a repetição imediata. O contador de tentativas do ticket avança uma vez por reserva.
- O worker reserva o ticket em uma transação curta, com `FOR UPDATE SKIP LOCKED`, incrementando `tentativas` e adiando `proxima_tentativa_em` em 5 minutos. A chamada à IA acontece fora da transação. Se o worker cair, a tentativa conta. Ao vencer a reserva, o ticket pendente pode ser reservado novamente se tiver tentativas disponíveis. Se já consumiu as 3 tentativas, vai para `revisao_manual` sem nova chamada à IA.
- O tempo total para chamar a IA e repetir, se necessário, é configurável por `IA_TIMEOUT_TOTAL_SEGUNDOS` e tem padrão de 60 segundos. Valide que o total é menor que os 5 minutos da reserva. Limite cada chamada para que as duas caibam no prazo total.
- O worker nunca sobrescreve uma classificação manual.

Consulte [as decisões da v1](DECISOES.md) para os detalhes dessas regras.

## Arquitetura
Monólito modular em um repositório, com dois processos: API e worker.

- Backend em Python com FastAPI, Uvicorn, PostgreSQL, SQLAlchemy com Psycopg 3 em modo síncrono, Alembic e Pydantic. A validação usa Pytest, `httpx2` e Ruff. O ambiente usa Docker Compose.
- Frontend em React, TypeScript, Vite, Tailwind e shadcn/ui. Next.js e Redux ficam fora do escopo. A pasta `frontend/` será criada na v0.2.
- O FastAPI recebe e devolve JSON em `/api`. No Docker, também serve o build do React no mesmo endereço. Em desenvolvimento, o Vite encaminha `/api` para o FastAPI por proxy e usa uma porta configurável por worktree.
- O PostgreSQL também é a fila. Não usar Redis, RabbitMQ ou microsserviços.
- Cliente de IA atrás de uma interface única, com uma versão falsa para testes e desenvolvimento. A v0.1 entrega a interface e o cliente falso. Na T11, `IA_CLIENTE` aceita `falso` (padrão) ou `gemini`. A integração usa o nível gratuito do Google Gemini, apenas com dados fictícios, o SDK oficial `google-genai` com saída estruturada e o modelo `gemini-3.8-flash`, trocável por `IA_MODELO`. O worker controla as tentativas, e o cliente disponibiliza os tokens por chamada para a avaliação. Limite de uso excedido conta como API indisponível.

```
app/api/        rotas JSON
frontend/       telas em React, a partir da v0.2
app/worker/     processamento dos pendentes
app/ia/         interface, cliente real, cliente falso, prompt
app/db/         modelos e migrations
avaliacao/      50 mensagens e script
tests/
docs/
```

## Banco de dados
- **tickets:** id, nome, email, mensagem, status, tentativas, proxima_tentativa_em, criado_em, resolvido_em (data e hora com fuso, nulo enquanto aberto e preenchido somente para ticket classificado)
- **classificacoes:** id, ticket_id, origem (`ia` ou `manual`), categoria, prioridade, assunto, resposta_sugerida, modelo, versao_prompt, criado_em
- **tentativas_ia:** id, ticket_id, resultado, erro, criado_em

## Testes obrigatórios
- Ticket salvo mesmo com a IA fora do ar
- JSON inválido duas vezes leva a `revisao_manual`
- JSON inválido seguido de timeout ou indisponibilidade registra as duas chamadas e segue a regra de reagendamento
- Três tentativas com falha da API levam a `revisao_manual`
- Dois workers não processam o mesmo ticket
- Ticket reservado por um worker que caiu volta a ser processado se ainda houver tentativas
- A queda do worker na terceira reserva leva a `revisao_manual` após o vencimento da reserva, sem uma quarta tentativa
- Correção manual não é sobrescrita

As tarefas de API e telas incluem testes da API e do frontend. Os testes que exercitam a IA usam o cliente falso.

## Fora da v1
Login, envio real de e-mail, WhatsApp, anexos, relatórios e deploy. Registrar a falta de login no README como limitação conhecida: a v1 é para uso local, com dados fictícios.

## Depois da v1
A v1 fecha o fluxo do formulário. As versões seguintes partem dela, uma de cada vez, sem mudar o que já está pronto.

- **v1.1 — canal Telegram.** O cliente escreve ao bot e o ticket nasce com o canal de origem. O atendente lê a conversa no detalhe, revisa a resposta e envia pelo painel, com registro do envio e nova tentativa quando falha. Entram um terceiro processo, `app.iniciar_telegram`, único a conhecer `TELEGRAM_BOT_TOKEN` e a falar com a API do bot, e a tabela `mensagens`. A API nunca chama o Telegram: ela grava a mensagem como pendente de envio. A integração usa long polling curto, sem expor o sistema à internet, e não acrescenta dependências. Tarefas T16 a T19, detalhadas em [TAREFAS.md](TAREFAS.md).
- **v1.2 — base de conhecimento.** Textos de apoio que a IA consulta para sugerir a resposta, em vez de escrever só a partir da mensagem do cliente.
- **v1.3 — indicadores.** Volume por categoria e prioridade, tempo até a resolução e acerto da IA no painel.
- **v1.4 — login e publicação.** Autenticação no painel e o sistema publicado, os dois requisitos que faltam para sair do uso local. O painel passa a exigir sessão e o formulário público continua aberto. Entram também a demonstração para recrutadores, com banco separado e escrita recusada, um teto diário de chamadas à IA e limites por IP e por chat. Tarefas T30 a T36, com o contrato em [LOGIN.md](LOGIN.md).
- **v1.5 — ajustes visuais e vídeo.** Acabamento das telas e o vídeo curto da demonstração, pendente desde a T15.

## Equipe
| Terminal | IA | Papel | Pastas |
|---|---|---|---|
| 1 | Codex | Maestro: planeja, cria a base, delega e integra | raiz, `docs/`, `app/db/` |
| 2 | Claude Code | API e telas | `app/api/`, `frontend/` |
| 3 | Codex | Worker, IA e avaliação | `app/worker/`, `app/ia/`, `avaliacao/` |

Cada terminal escreve testes para o que constrói. O terminal 2 revisa o 3, e o 3 revisa o 2.

## Regras de trabalho
- Cada terminal usa a própria branch e a própria pasta (`git worktree`). Só mexe nas pastas dele.
- Mudança em modelos do banco ou formatos compartilhados passa pelo maestro.
- Tarefas pequenas, uma branch e um PR por tarefa.
- Mensagens entre terminais: número da tarefa, arquivos e critério de pronto. Não colar código nem histórico.
- Se um terminal falhar duas vezes na mesma tarefa, parar e chamar o Ricardo.
- Ninguém faz merge na `main`, apaga dados ou adiciona dependência fora desta lista sem aprovação do Ricardo.
- Chaves reais ficam só no `.env` do backend, excluído do Git. Use `.env.example` como modelo. Passe `GEMINI_API_KEY` apenas ao worker e mantenha a chave fora da API, dos logs e da configuração e do build do Vite.
- Cada PR explica em poucas linhas o que mudou e por quê.

## Pronto significa
Testes e Ruff passando, critério da tarefa atendido, revisão da outra IA feita e aprovação do Ricardo.

## Etapas
1. **Planejamento (terminal 1):** `AGENTS.md`, `CLAUDE.md` contendo só `@AGENTS.md`, e `docs/TAREFAS.md`. Parar para aprovação.
2. **Base (terminal 1):** estrutura, Docker Compose, banco, migrations, formatos compartilhados, interface da IA com cliente falso e testes no GitHub Actions. Parar para aprovação.
3. **Paralelo (terminais 2 e 3):** API e telas; worker, integração com a IA e avaliação.
4. **Fechamento (terminal 1):** integração, testes de falha de ponta a ponta e README com limitações conhecidas.
