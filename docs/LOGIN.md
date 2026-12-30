# Login e publicação (v1.4)

Contrato da v1.4, escrito antes do código, na T30. São cinco assuntos que se
tocam — quem entra no painel, o que a demonstração mostra, quanto a IA pode
gastar e quantas mensagens cabem por remetente — e cada um deles muda o que as
outras tarefas podem supor.

A v1.4 fecha os dois requisitos que faltam para o sistema sair do uso local:
**autenticação no painel** e o **sistema publicado**. A hospedagem em si ainda
não está decidida, e isso é de propósito: tudo tem de funcionar localmente
antes.

## O que não entra

- **Sem cadastro aberto.** Não há tela de "criar conta". Usuário se cria por
  comando, no servidor.
- **Sem recuperação de senha.** Ela exigiria enviar e-mail de verdade, que está
  fora da v1 desde o briefing. Quem perde a senha pede outra pelo comando.
- **Sem captcha.** Ele defende um cadastro aberto, que não existe aqui; o que
  defende o login é o limite de tentativas.
- **Sem papéis nem permissões.** Todo usuário que entra vê o painel inteiro.
  Nada no banco distingue um atendente de outro, e inventar níveis sem ninguém
  ter pedido só acrescentaria caminho para testar.
- **Nada por atendente nos indicadores.** O login passa a existir, mas os
  tickets não ganham coluna de usuário nesta versão. Os indicadores continuam
  como estão.
- **Sem sessão no Telegram.** O processo do Telegram fala com o banco direto,
  não pela API, e não muda nesta versão a não ser pelo limite por chat.

## Quem acessa cada rota

Três grupos. O que decide é o servidor, nunca a tela: esconder um botão não
protege a rota que está atrás dele.

### Abertas, sem sessão

| Rota | Por quê |
| --- | --- |
| `GET /api/saude` | Sonda de disponibilidade; não devolve dado de ninguém. |
| `POST /api/tickets` | É o formulário público. Pedir login aqui acabaria com o canal. **Com limite por IP.** |
| `POST /api/sessao` | Entrar. **Com limite de tentativas.** |
| O build do React e os arquivos estáticos | A tela do formulário e a de login precisam carregar antes de haver sessão. |

### Exigem sessão

Todo o resto da API. Sem sessão válida, **401**.

| Rota | O que é |
| --- | --- |
| `GET /api/sessao` | Quem está na sessão. É o que a tela consulta ao abrir. |
| `DELETE /api/sessao` | Sair. |
| `GET /api/tickets` | A fila do painel. |
| `GET /api/tickets/{id}` | O detalhe. |
| `GET /api/contagens` | Os números do menu. |
| `GET /api/indicadores` | A página de indicadores. |
| `POST /api/tickets/{id}/classificacao` | Classificar ou corrigir à mão. |
| `POST /api/tickets/{id}/resolucao` | Marcar como resolvido. |
| `DELETE /api/tickets/{id}/resolucao` | Reabrir. |
| `POST /api/tickets/{id}/mensagens` | Responder pelo Telegram. |
| `POST /api/tickets/{id}/mensagens/{id}/reenvio` | Repetir um envio que falhou. |
| `GET /api/artigos` · `POST /api/artigos` | Listar e criar regra. |
| `GET /api/artigos/{id}` · `PUT /api/artigos/{id}` | Ler e editar regra. |
| `POST /api/artigos/{id}/ativacao` · `DELETE /api/artigos/{id}/ativacao` | Ativar e desativar regra. |

`GET /api/sessao` responde **401 quando não há sessão**, e não 200 com um corpo
vazio. A tela já precisa tratar 401 por causa de todas as outras rotas do
painel; dar a esta um comportamento próprio seria um segundo caminho para a
mesma pergunta.

### Nem uma coisa nem outra

O **worker** e o **processo do Telegram** não passam pela API: eles falam com o
PostgreSQL direto. Login não os alcança, e não deve alcançar — eles não são
alguém entrando no sistema. O que muda para eles nesta versão é o teto de
chamadas à IA e o limite por chat.

## Sessão

**O token é aleatório**, 32 bytes de `secrets.token_urlsafe`. Não é um JWT nem
carrega informação: ele é só uma chave de linha.

**O banco guarda o hash, nunca o token.** `hashlib.sha256` basta aqui, e
`scrypt` seria desperdício: o token já tem 256 bits de aleatoriedade, então não
há o que adivinhar por força bruta, e um hash caro custaria tempo em toda
requisição do painel. Senha é outro caso, e tem outro tratamento.

**O cookie:**

| Atributo | Valor | Por quê |
| --- | --- | --- |
| `HttpOnly` | sempre | JavaScript não lê o token, então um XSS não o leva embora. |
| `SameSite=Lax` | sempre | O cookie não acompanha requisição cross-site que não seja navegação de topo por GET, o que já barra o POST forjado de outro site. |
| `Secure` | fora do ambiente local | Em `http://localhost` o navegador recusaria o cookie com `Secure`, e o desenvolvimento pararia. Fora dali, sem ele o token viaja em claro. |
| `Path=/` | sempre | A API e as telas saem do mesmo endereço. |

**A validade fica na tabela**, em `expira_em`, e não no cookie: um cookie com
validade é uma sugestão ao navegador, enquanto a linha é o que o servidor
confere. Proponho **7 dias**, sem renovação deslizante, configurável por
`SESSAO_VALIDADE_HORAS`.

**Sair apaga a linha.** `DELETE /api/sessao` remove o registro, não marca como
expirado: o que não existe não volta a valer por engano, e o painel é
sessão-por-cookie, sem nada que precise do histórico.

**As rotas que escrevem conferem o `Origin`.** Toda `POST`, `PUT` e `DELETE`
precisa de um `Origin` da lista permitida; sem ele ou com outro, **403**, mesmo
com sessão válida. O `SameSite=Lax` já cobre o caso comum, e esta é a segunda
tranca: ela não depende de o navegador implementar `SameSite` do jeito que se
espera, e vale também quando a API e a tela saem do mesmo endereço, que é
exatamente quando o `SameSite` não ajuda.

## Senha

**`hashlib.scrypt`, da biblioteca padrão.** Sem dependência nova: `bcrypt` e
`argon2` entrariam só para isso, e o `scrypt` do Python resolve com a mesma
ideia de custo de memória.

- **Sal por usuário**, 16 bytes aleatórios.
- **Parâmetros guardados junto do hash**, não no código. Proponho
  `n=2**15, r=8, p=1, dklen=32`, cerca de 32 MiB por verificação. Guardados na
  linha, eles podem subir depois sem invalidar as senhas de quem já existe: a
  verificação usa os parâmetros daquela linha, e a próxima troca de senha grava
  os novos.
- **Comparação com `hmac.compare_digest`**, para o tempo da comparação não
  contar quantos bytes bateram.

**Usuário errado e senha errada respondem igual** — mesmo código, mesmo corpo e
mesmo custo de tempo. Quando o usuário não existe, o servidor calcula um
`scrypt` descartável antes de recusar; sem isso, a diferença de tempo entre as
duas respostas diria quais nomes existem.

**Limite de tentativas**, por usuário e por IP. Proponho **5 falhas em 15
minutos** e depois **429 com `Retry-After`**. Os dois contadores existem porque
cada um cobre o buraco do outro: por usuário não alcança quem varre nomes
inexistentes, e por IP não alcança quem ataca um nome só de vários endereços.

**Usuários se criam por comando**, `python -m app.criar_usuario`, que pede a
senha sem ecoar e nunca a recebe por argumento — o que vai na linha de comando
fica no histórico do shell e na lista de processos.

## Demonstração para recrutadores

**A mesma imagem, em um processo separado, com banco separado, só com dados
fictícios, sem login e com toda escrita recusada no servidor.**

O motivo é o formulário público. Ele fica aberto, como tem de ficar, e **quem
escreve nele pode digitar dado real** — o nome e o e-mail de verdade de quem
testou o sistema. Um visitante que abre o painel da demonstração não pode ver
isso. Banco separado é o que garante que a fila da demonstração e a fila do
Ricardo nunca se encostem.

| Decisão | Como |
| --- | --- |
| Sem login | `MODO_DEMONSTRACAO=1` faz a dependência de sessão devolver um usuário fictício fixo em vez de 401. |
| Escrita recusada | A mesma variável faz toda `POST`, `PUT` e `DELETE` responder **403**, inclusive `POST /api/tickets`. |
| Banco separado | Serviço próprio no Compose, com volume próprio e nome de projeto próprio. |
| Sem chave nem token | O serviço da demonstração não recebe `GEMINI_API_KEY` nem `TELEGRAM_BOT_TOKEN`. |
| Dados fictícios | Carregados pelo script de dados de exemplo que já existe. |

**A recusa é do servidor, não da tela.** A tela pode dizer que é uma
demonstração e que nada será gravado — e deve dizer, senão o visitante acha que
quebrou alguma coisa — mas quem recusa é a rota. Uma tela que só esconde o botão
deixa a rota no mesmo lugar.

A demonstração **não tem worker nem processo do Telegram**, e é coerente: sem
escrita, nenhum ticket novo aparece para classificar, e sem chave não haveria com
que classificar. Os tickets dos dados de exemplo já chegam classificados.

## Teto diário de chamadas à IA

**Um teto por dia para o sistema inteiro**, contando as novas tentativas. A cota
gratuita do Gemini é por chave, não por ticket, e hoje nada no sistema impede
que uma enxurrada de tickets a consuma inteira.

- **A conta sai de `tentativas_ia`**, que já registra cada chamada, inclusive a
  repetição imediata depois de um JSON inválido. Nada de contador novo.
- **O dia é em `America/Fortaleza`**, o mesmo fuso dos indicadores. As datas são
  `timestamptz`, e sem fixar o fuso o corte do dia sairia em UTC.
- **Proponho `IA_TETO_DIARIO_CHAMADAS=400`**, abaixo das 500 por dia do Gemini
  3.5 Flash-Lite, deixando folga para a avaliação usar a mesma chave.

**Ao atingir o teto, o ticket fica pendente e segue quando a cota renovar, sem
gastar as três tentativas.** É a parte que decide o desenho: desde a v0.3, a
reserva de um ticket **consome uma tentativa**, mesmo que o worker caia antes de
chamar a IA. Se o teto fosse conferido depois de reservar, bater no teto
queimaria as três tentativas de um ticket que a IA nunca viu, e ele iria para
`revisao_manual` por um limite de cota — que não é defeito nenhum da mensagem.

Então **a conferência vem antes da reserva**, e a reserva só acontece com espaço
para a reserva inteira: como uma reserva pode fazer duas chamadas — a inicial e a
repetição depois de JSON inválido — o worker só reserva com **duas chamadas de
folga**. Assim o teto não é ultrapassado nem por uma.

## Limite por remetente

**No formulário, por IP.** Proponho **5 tickets por hora**, com **429 e
`Retry-After`**.

**No Telegram, por chat.** Proponho **20 mensagens por hora**, e ao passar disso
o bot avisa e não cria ticket nem chama a IA. O limite é por chat porque é o que
o Telegram dá: não há IP do outro lado.

**O IP só vem do cabeçalho do proxy quando o proxy é confiável.** Sem
`PROXY_CONFIAVEL` configurado, o servidor usa o endereço da conexão e **ignora
`X-Forwarded-For` por completo**. Qualquer um pode mandar esse cabeçalho; aceitar
sempre daria a cada requisição um balde novo, e o limite viraria enfeite.

## Hospedagem

**Ainda não decidida.** O que esta versão garante é que a decisão possa ser
tomada depois sem mexer no código: o `Secure` no cookie fora do ambiente local, a
configuração de proxy confiável e a demonstração como processo separado são as
três coisas que qualquer hospedagem vai exigir, e as três são implementadas e
testadas localmente.

## A divisão entre os terminais

| Tarefa | Terminal | Caminhos |
| --- | --- | --- |
| T30 · Contrato | 1 | `docs/` e `AGENTS.md`, sem código |
| T31 · Banco, senha e usuários | 1 | `app/db/`, `app/autenticacao/`, `app/criar_usuario.py`, `app/config.py`, `tests/db/`, `tests/autenticacao/` |
| T32 · Login na API e painel protegido | 2 | `app/api/`, `app/main.py`, `tests/api/` |
| T33 · Telas de login | 2 | `frontend/` |
| T34 · Teto da IA e limite no Telegram | 3 | `app/worker/`, `app/telegram/`, `tests/worker/`, `tests/telegram/` |
| T35 · Modo demonstração | 1 | `app/api/`, `app/config.py`, `compose.yaml`, `.env.example`, `tests/api/` |
| T36 · Integração, publicação e README | 1 | `tests/integracao/`, `compose.yaml`, `.env.example`, `README.md`, `docs/` |

Mudança em `app/db/` passa pelo terminal 1, como nas versões anteriores. A T35
mexe em `app/api/`, que é do terminal 2, porque é a mesma dependência de sessão
da T32 ganhando um desvio; ela só começa depois de a T32 estar na `main`.

## A ordem

1. **T30** sai primeiro e sozinha. É este documento: a T32 e a T33 implementam
   as duas pontas do mesmo login, e um 401 que a tela não espera trava o painel.
2. **T31** vem em seguida, também sozinha. Ela cria as tabelas e o jeito de
   guardar senha; sem isso, não há o que a API consulte.
3. **T32 e T34 correm ao mesmo tempo**, cada uma em um `git worktree` e em uma
   branch próprios, criados da `main` já com a T31. Uma mexe na API, a outra no
   worker e no Telegram: não se encostam.
4. **T33** vem depois da T32, no mesmo terminal 2. Ela pode começar antes, lendo
   este contrato contra uma API falsa, como a T27 fez com os indicadores.
5. **T35** depois da T32, porque é a dependência de sessão dela que ganha o
   desvio da demonstração.
6. **T36** por último, com tudo revisado pelo terminal 1.

Nenhum merge na `main` sem aprovação do Ricardo, por PR e commit.

## Os testes obrigatórios

### T31 · Banco, senha e usuários

- A mesma senha com sais diferentes produz hashes diferentes.
- A verificação aceita a senha certa e recusa a errada.
- Os parâmetros ficam gravados junto do hash, e um hash gravado com parâmetros
  antigos continua válido depois de os padrões subirem.
- A tabela de sessões guarda o hash do token, e o token não aparece em nenhuma
  coluna.
- O comando recusa nome de usuário repetido e não ecoa nem registra a senha.
- A migração sobe e desce sem perder as tabelas que já existiam.

### T32 · Login na API e painel protegido

- **Toda rota do painel responde 401 sem sessão.** O teste enumera as rotas a
  partir do próprio roteador, e não de uma lista escrita à mão, para uma rota
  nova nascer protegida em vez de nascer esquecida.
- `GET /api/saude` e `POST /api/tickets` continuam respondendo sem sessão.
- O login certo devolve o cookie com `HttpOnly` e `SameSite=Lax`, e **o corpo da
  resposta nunca traz o token**.
- `Secure` presente fora do ambiente local e ausente nele.
- **Usuário inexistente e senha errada dão a mesma resposta.**
- O limite de tentativas responde 429 e volta a aceitar depois da janela.
- `DELETE /api/sessao` apaga a linha: o mesmo cookie para de funcionar.
- Sessão vencida responde 401.
- Uma rota que escreve, com sessão válida e `Origin` ausente ou estranho,
  responde 403.
- O limite por IP no formulário responde 429 depois do teto, e o IP sai da
  conexão quando não há proxy confiável e do cabeçalho quando há.
- **O ticket continua sendo salvo antes de qualquer chamada à IA.** É a garantia
  da v1, e nenhuma trava nova pode comê-la.

### T33 · Telas de login

- A tela de entrada envia o formulário e vai para o painel.
- Um 401 de qualquer rota do painel leva à tela de entrada.
- "Sair" chama `DELETE /api/sessao` e volta para a entrada.
- O formulário público continua funcionando sem login.
- A senha errada mostra um aviso que **não diz se o usuário existe**.
- Os testes usam uma API falsa que segue este contrato, não a rota de verdade.
- Prints em 1440 e em 390 de largura, e o guia visual lido antes:
  [VISUAL.md](VISUAL.md).

### T34 · Teto da IA e limite no Telegram

- Ao atingir o teto, **o worker não reserva**: o ticket fica `pendente` e
  `tickets.tentativas` **não aumenta**.
- Quando a cota renova, o mesmo ticket é processado e **ainda tem as três
  tentativas**.
- O teto conta a repetição imediata depois de um JSON inválido.
- A reserva só começa com folga para a reserva inteira: com uma chamada
  sobrando, o worker não reserva.
- O corte do dia é em `America/Fortaleza`: uma chamada às 22h conta no dia certo.
- No Telegram, passar do limite naquele chat gera aviso, sem criar ticket e sem
  chamar a IA; **outro chat não é afetado**.

### T35 · Modo demonstração

- Em modo demonstração, toda `POST`, `PUT` e `DELETE` responde 403, inclusive
  `POST /api/tickets`.
- Em modo demonstração, as rotas do painel respondem 200 sem sessão.
- Fora do modo demonstração, nada muda: o painel volta a exigir sessão e as
  escritas voltam a funcionar.
- O serviço da demonstração no Compose não recebe `GEMINI_API_KEY` nem
  `TELEGRAM_BOT_TOKEN`.

### T36 · Integração, publicação e README

- De ponta a ponta: um ticket entra pelo formulário **sem login**, o worker o
  classifica em outro processo, e o painel só o mostra **depois do login**.
- De ponta a ponta na demonstração: o painel abre sem login e a escrita é
  recusada.
- O README ganha a seção do login e da demonstração, e a limitação "sem login"
  sai da lista — trocada pelas que sobrarem.
