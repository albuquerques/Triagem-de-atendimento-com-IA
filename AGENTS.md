# Instruções do projeto

Leia [docs/BRIEFING.md](docs/BRIEFING.md) e [docs/TAREFAS.md](docs/TAREFAS.md) antes de começar. Use a etapa e o número da tarefa autorizados por Ricardo para delimitar o trabalho.

O projeto é um monólito modular com dois processos, API e worker. A API salva o ticket antes de qualquer chamada à IA. O PostgreSQL armazena os dados e serve de fila. Use a stack do briefing e o cliente falso de IA em todos os testes. A v1 é local e usa dados fictícios.

## Responsabilidades

| Terminal | Agente | Escopo |
| --- | --- | --- |
| 1 | Codex | Planejamento, base e integração na raiz, em `docs/` e em `app/db/`. Na etapa 2, também cria a interface e o cliente falso em `app/ia/` e prepara a integração contínua. |
| 2 | Claude Code | Rotas, formulários e painel em `app/api/` e `app/web/`. |
| 3 | Codex | Worker, integração com IA e avaliação em `app/worker/`, `app/ia/` e `avaliacao/`. |

Cada terminal escreve os testes da sua entrega em `tests/`, nos arquivos previstos na tarefa. Mudanças em modelos do banco ou formatos compartilhados passam pelo terminal 1.

## Fluxo de trabalho

- Trabalhe em uma branch e em um `git worktree` próprios. Use uma branch e um PR por tarefa de implementação. Restrinja as edições aos arquivos da tarefa e ao escopo do terminal.
- Nas mensagens entre terminais, inclua o número da tarefa, os arquivos e o critério de pronto. Envie apenas essas informações.
- O terminal 2 revisa as entregas do terminal 3 e o terminal 3 revisa as do terminal 2. Descreva em poucas linhas, em cada PR, o que mudou e por quê.
- Se falhar duas vezes na mesma tarefa, pare e chame Ricardo.
- Peça aprovação de Ricardo antes de fazer merge na `main`, apagar dados ou adicionar dependências fora da lista do briefing.
- Guarde chaves reais apenas no `.env` local. Use `.env.example` como modelo, com valores fictícios ou vazios.
- Nas tarefas de implementação, valide os testes, o Ruff e o critério de pronto. Registre a revisão de outra IA e a aprovação de Ricardo antes de considerar a tarefa concluída.
- Pare para aprovação de Ricardo ao fim das etapas 1 e 2. Na etapa 1, prepare somente o primeiro commit local autorizado e aguarde aprovação para seguir.
