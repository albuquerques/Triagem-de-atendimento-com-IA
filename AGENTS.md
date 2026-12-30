# Instruções do projeto

Leia só a seção da sua tarefa em [docs/TAREFAS.md](docs/TAREFAS.md) e consulte os outros documentos se precisar. Use a etapa e o número da tarefa autorizados por Ricardo para delimitar o trabalho.

O projeto é um monólito modular com dois processos, API e worker. A API salva o ticket antes de qualquer chamada à IA. O PostgreSQL armazena os dados e serve de fila. Use a stack do briefing e o cliente falso de IA em todos os testes. A v1 é local e usa dados fictícios.

Na v0.2, as telas serão implementadas em `frontend/` com React, TypeScript, Vite, Tailwind e shadcn/ui. Next.js e Redux ficam fora do escopo. O FastAPI expõe a API JSON em `/api` e serve o build do React no mesmo endereço no Docker. No desenvolvimento, o Vite encaminha `/api` ao FastAPI por proxy e usa uma porta configurável por worktree.

A v1.1 acrescenta o canal Telegram e um terceiro processo, `app.iniciar_telegram`, que é o único a conhecer `TELEGRAM_BOT_TOKEN` e a falar com a API do bot. A API nunca chama o Telegram: ela grava a mensagem como pendente de envio. A conversa fica na tabela `mensagens` e `tickets.mensagem` continua sendo o texto que a IA classifica. Use o cliente falso do Telegram em todos os testes e não acrescente dependências.

A v1.2 acrescenta a base de conhecimento: as regras da empresa ficam na tabela `artigos`, o worker busca as que combinam com a mensagem e as entrega à IA em um bloco separado do texto do cliente. Não existe exclusão de artigo, só desativação, e cada classificação guarda uma cópia do título e do texto das regras que usou. A busca usa a busca textual do PostgreSQL, sem extensão e sem dependência nova.

A v1.4 acrescenta login no painel e prepara a publicação. O painel e as rotas dele passam a exigir sessão; o formulário público, o envio de ticket e `/health` continuam abertos, e o Telegram não muda. `AMBIENTE` aceita `local` ou `publicado` e decide junto o `Secure` do cookie, o desligamento de `/docs`, `/redoc` e `/openapi.json`, e a leitura do cabeçalho do proxy. Usuários ficam em tabela e se criam por comando, que também troca senha, sem cadastro aberto, recuperação de senha ou captcha. A sessão é um token aleatório em cookie `HttpOnly`, com o hash e a validade em tabela, e a senha usa `hashlib.scrypt`, sem dependência nova. Os contadores de limite ficam em tabela no PostgreSQL, com o endereço em hash. A demonstração para recrutadores sobe a mesma imagem em um serviço com profile próprio, banco e volume próprios, sem login e com toda escrita recusada no servidor, sem receber chave do Gemini nem token do Telegram, e só inicia com `DEMONSTRACAO_DATABASE_URL` diferente de `DATABASE_URL`. Um teto diário de chamadas à IA vale para o sistema inteiro, contado no fuso do Pacífico. O contrato está em [docs/LOGIN.md](docs/LOGIN.md).

## Responsabilidades

| Terminal | Agente | Escopo |
| --- | --- | --- |
| 1 | Codex ou Claude Code | Planejamento, base e integração na raiz, em `docs/` e em `app/db/`. Na etapa 2, também cria a interface e o cliente falso em `app/ia/` e prepara a integração contínua. |
| 2 | Claude Code | API JSON e telas em `app/api/` e `frontend/`. |
| 3 | Codex | Worker, integração com IA e avaliação em `app/worker/`, `app/ia/` e `avaliacao/`. |

Na T12, o terminal 2 é responsável pelo script de avaliação e pode editar `avaliacao/`, `tests/avaliacao/` e `app/ia/` apenas nessa tarefa.

Na T08A, o terminal 2 pode editar `frontend/`, `app/api/` e `tests/api/`. No backend, a única mudança autorizada é a rota `GET /api/contagens` descrita no guia visual. Não adicione dependências.

Na v1.1, a divisão é esta: T16 com o terminal 1 em `app/formatos.py`, `app/db/`, `app/api/`, `tests/db/` e `tests/api/`; T17 com o terminal 3 em `app/telegram/`, `app/iniciar_telegram.py`, `app/config.py`, `compose.yaml`, `.env.example` e `tests/telegram/`; T18 com o terminal 2 em `frontend/`; e T19 com o terminal 1 em `tests/integracao/`, `compose.yaml`, `.env.example`, `README.md` e `docs/`.

A T16 fica só com o terminal 1. Depois que Ricardo aprovar o merge dela, o terminal 1 coordena a versão pelo Maestri: a T17 e a T18 correm ao mesmo tempo, cada uma em um `git worktree` e em uma branch próprios, criados a partir da `main` já com a T16. O terminal 1 revisa as duas entregas e faz a T19. Mudança em `app/db/` ou em `app/api/` passa pelo terminal 1, que também pode editar todos os caminhos da versão para integrar as entregas.

Na v1.2, a divisão é esta: T20 com o terminal 1 em `app/db/`, `app/conhecimento/`, `app/api/`, `app/formatos.py`, `app/main.py`, `tests/db/`, `tests/api/`, `tests/conhecimento/` e `avaliacao/artigos_esperados.csv`; T21 com o terminal 3 em `app/ia/`, `app/worker/`, `avaliacao/`, `tests/ia/`, `tests/worker/` e `tests/avaliacao/`; T22 com o terminal 2 em `frontend/`; e T23 com o terminal 1 em `tests/integracao/`, `compose.yaml`, `.env.example`, `README.md` e `docs/`.

A T20 fica só com o terminal 1. Depois que Ricardo aprovar o merge dela, o terminal 1 coordena a versão pelo Maestri: a T21 e a T22 correm ao mesmo tempo, cada uma em um `git worktree` e em uma branch próprios, criados a partir da `main` já com a T20. O terminal 1 revisa as duas entregas e faz a T23. Mudança em `app/db/` ou em `app/api/` passa pelo terminal 1, que também pode editar todos os caminhos da versão para integrar as entregas.

Na v1.3, a divisão é esta: T25 com o terminal 1 em `docs/`, sem código; T26
com o terminal 3 em `app/api/indicadores.py`, `app/api/rotas.py`,
`app/api/esquemas.py`, `tests/api/` e `tests/avaliacao/`; T27 com o terminal 2
em `frontend/`; e T28 com o terminal 1 em `tests/integracao/`, `README.md` e
`docs/`. A T26 é a exceção em que o terminal 3 edita `app/api/`, porque a rota
é só a leitura das consultas que ele escreve; mudança em `app/db/` continua
passando pelo terminal 1, e a v1.3 não tem migração.

A T25 fica só com o terminal 1 e sai primeiro, porque a T26 e a T27 implementam
as duas pontas da mesma conta. Depois que Ricardo aprovar o merge dela, a T26 e
a T27 correm ao mesmo tempo, cada uma em um `git worktree` e em uma branch
próprios. O terminal 1 revisa as duas entregas e faz a T28.

Na v1.4, a divisão é esta: T30 com o terminal 1 em `docs/` e `AGENTS.md`, sem
código; T31 com o terminal 1 em `app/db/`, `app/autenticacao/`,
`app/criar_usuario.py`, `app/config.py`, `tests/db/` e `tests/autenticacao/`;
T32 com o terminal 2 em `app/api/`, `app/main.py` e `tests/api/`; T33 com o
terminal 2 em `frontend/`; T34 com o terminal 3 em `app/worker/`,
`app/telegram/`, `app/config.py`, `tests/worker/` e `tests/telegram/`; T35 com o
terminal 1 em `app/api/`, `app/demonstracao/`, `app/config.py`, `compose.yaml`,
`.env.example`, `docs/demo/`, `tests/api/` e `tests/demonstracao/`; e T36 com o
terminal 1 em `tests/integracao/`, `compose.yaml`, `.env.example`, `README.md` e
`docs/`. A T35 é a exceção em que o terminal 1 edita `app/api/`, porque é a
dependência de sessão da T32 ganhando o desvio da demonstração. A T31 e a T34
tocam as duas `app/config.py`, em campos diferentes: quem chegar depois rebaseia.

A T30 sai primeiro e sozinha. Depois que Ricardo aprovar, a T31, a T33 e a T34
correm ao mesmo tempo, cada uma em um `git worktree` e em uma branch próprios,
criados a partir da branch da T30. A T33 trabalha contra uma API falsa que segue
o contrato, e a T34 não depende da T31: ela conta de `tentativas_ia` e de
`mensagens`, que já existem. A T32 espera a T31 na `main`, porque consulta as
tabelas que ela cria, e a T35 espera a T32. O terminal 1 revisa as entregas e faz
a T36. Mudança em `app/db/` passa pelo terminal 1, que também pode editar todos
os caminhos da versão para integrar as entregas.

Cada terminal escreve os testes da sua entrega nos caminhos da tarefa. Os testes Python ficam em `tests/` e os das telas em `frontend/`. Mudanças em modelos do banco ou formatos compartilhados passam pelo terminal 1.

Na T05A, o terminal 2 também pode editar `Dockerfile`, `.dockerignore`, `.gitignore`, `compose.yaml`, `.env.example` e `.github/workflows/ci.yml` para integrar o frontend. A autorização para esses arquivos vale apenas para a T05A.

Na etapa 3, a edição de `app/main.py` fica reservada ao terminal 2 nas tarefas T05A a T08, para registrar as rotas da API e configurar a entrega do build do React.

## Fluxo de trabalho

- Antes de editar `frontend/`, o terminal 2 deve ler o guia visual aprovado e seguir o preset, as dependências autorizadas e os critérios de pronto. [docs/VISUAL.md](docs/VISUAL.md)
- Trabalhe em uma branch e em um `git worktree` próprios. Use uma branch e um PR por tarefa de implementação. Restrinja as edições aos arquivos da tarefa e ao escopo do terminal.
- Nas mensagens entre terminais, inclua o número da tarefa, os arquivos e o critério de pronto. Envie apenas essas informações.
- A revisão cruzada entre terminais está suspensa. Ricardo revisa cada PR com apoio de outra IA antes do merge. Descreva em poucas linhas, em cada PR, o que mudou e por quê.
- Se falhar duas vezes na mesma tarefa, pare e chame Ricardo.
- Peça aprovação de Ricardo antes de fazer merge na `main`, apagar dados ou adicionar dependências fora da lista do briefing.
- Guarde chaves reais apenas no `.env` local do backend. Use `.env.example` como modelo, com valores fictícios ou vazios. Mantenha a chave da IA fora do frontend, das variáveis do Vite e do build do React. O mesmo vale para `TELEGRAM_BOT_TOKEN`, que só o processo do Telegram recebe.
- Nas tarefas de implementação, valide os testes, o Ruff e o critério de pronto. Registre a revisão de outra IA e a aprovação de Ricardo antes de considerar a tarefa concluída.
- Pare para aprovação de Ricardo ao fim das etapas 1 e 2. Na etapa 1, prepare somente o primeiro commit local autorizado e aguarde aprovação para seguir.
