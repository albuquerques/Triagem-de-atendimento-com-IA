# Briefing: triagem de atendimento com IA (v1)

## Objetivo
Receber mensagens de clientes, classificá-las com IA e não perder nenhuma, mesmo quando a IA falhar.
Projeto de portfólio: pequeno, testado, documentado e fácil de executar. O Ricardo precisa entender e saber explicar cada parte.

## Funcionalidades
1. **Formulário público:** nome, e-mail e mensagem. O ticket é salvo antes de qualquer chamada à IA.
2. **Classificação:** a IA devolve JSON com categoria, prioridade, assunto e resposta sugerida.
3. **Painel:** lista de tickets com filtros por status, categoria e prioridade.
4. **Detalhe do ticket:** mensagem, classificação e resposta sugerida. Permite classificar ou corrigir manualmente.
5. **Avaliação:** script que compara a IA com 50 mensagens fictícias classificadas à mão e mostra a taxa de acerto por categoria e prioridade.

- Categorias: `financeiro`, `acesso_conta`, `cancelamento`, `problema_tecnico`, `outros`
- Prioridades: `baixa`, `media`, `alta`
- Status: `pendente`, `classificado`, `revisao_manual`

## Regras de falha
- JSON inválido: tentar mais uma vez na hora. Se falhar de novo, `revisao_manual`.
- API da IA fora do ar ou timeout: o ticket continua `pendente` e é reagendado. Após 3 tentativas, `revisao_manual`.
- Toda chamada à IA fica registrada, com sucesso ou erro.
- O worker reserva o ticket em uma transação curta, com `FOR UPDATE SKIP LOCKED`, adiando `proxima_tentativa_em` em 5 minutos. A chamada à IA acontece fora da transação. Se o worker cair, o ticket volta a ficar disponível depois desse prazo.
- O worker nunca sobrescreve uma classificação manual.

## Arquitetura
Monólito modular em um repositório, com dois processos: API e worker.

- Python, FastAPI, Jinja, PostgreSQL, SQLAlchemy, Alembic, Pydantic, Pytest, Ruff, Docker Compose
- O PostgreSQL também é a fila. Não usar Redis, RabbitMQ ou microsserviços.
- Cliente de IA atrás de uma interface única, com uma versão falsa para testes e desenvolvimento.

```
app/api/        rotas
app/web/        templates e estilos
app/worker/     processamento dos pendentes
app/ia/         interface, cliente real, cliente falso, prompt
app/db/         modelos e migrations
avaliacao/      50 mensagens e script
tests/
docs/
```

## Banco de dados
- **tickets:** id, nome, email, mensagem, status, tentativas, proxima_tentativa_em, criado_em
- **classificacoes:** id, ticket_id, origem (`ia` ou `manual`), categoria, prioridade, assunto, resposta_sugerida, modelo, versao_prompt, criado_em
- **tentativas_ia:** id, ticket_id, resultado, erro, criado_em

## Testes obrigatórios
- Ticket salvo mesmo com a IA fora do ar
- JSON inválido duas vezes leva a `revisao_manual`
- Três falhas da API levam a `revisao_manual`
- Dois workers não processam o mesmo ticket
- Ticket reservado por um worker que caiu volta a ser processado
- Correção manual não é sobrescrita

Os testes usam sempre o cliente falso.

## Fora da v1
Login, envio real de e-mail, WhatsApp, anexos, relatórios e deploy. Registrar a falta de login no README como limitação conhecida: a v1 é para uso local, com dados fictícios.

## Equipe
| Terminal | IA | Papel | Pastas |
|---|---|---|---|
| 1 | Codex | Maestro: planeja, cria a base, delega e integra | raiz, `docs/`, `app/db/` |
| 2 | Claude Code | API e telas | `app/api/`, `app/web/` |
| 3 | Codex | Worker, IA e avaliação | `app/worker/`, `app/ia/`, `avaliacao/` |

Cada terminal escreve testes para o que constrói. O terminal 2 revisa o 3, e o 3 revisa o 2.

## Regras de trabalho
- Cada terminal usa a própria branch e a própria pasta (`git worktree`). Só mexe nas pastas dele.
- Mudança em modelos do banco ou formatos compartilhados passa pelo maestro.
- Tarefas pequenas, uma branch e um PR por tarefa.
- Mensagens entre terminais: número da tarefa, arquivos e critério de pronto. Não colar código nem histórico.
- Se um terminal falhar duas vezes na mesma tarefa, parar e chamar o Ricardo.
- Ninguém faz merge na `main`, apaga dados ou adiciona dependência fora desta lista sem aprovação do Ricardo.
- Chaves reais ficam só no `.env`, que não entra no Git. Usar `.env.example` como modelo.
- Cada PR explica em poucas linhas o que mudou e por quê.

## Pronto significa
Testes e Ruff passando, critério da tarefa atendido, revisão da outra IA feita e aprovação do Ricardo.

## Etapas
1. **Planejamento (terminal 1):** `AGENTS.md`, `CLAUDE.md` contendo só `@AGENTS.md`, e `docs/TAREFAS.md`. Parar para aprovação.
2. **Base (terminal 1):** estrutura, Docker Compose, banco, migrations, formatos compartilhados, interface da IA com cliente falso e testes no GitHub Actions. Parar para aprovação.
3. **Paralelo (terminais 2 e 3):** API e telas; worker, integração com a IA e avaliação.
4. **Fechamento (terminal 1):** integração, testes de falha de ponta a ponta e README com limitações conhecidas.
