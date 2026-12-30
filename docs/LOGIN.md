# Login e publicação (v1.4)

Contrato da v1.4, escrito antes do código, na T30. São cinco assuntos que se
tocam — quem entra no painel, o que a demonstração mostra, quanto a IA pode
gastar e quantas mensagens cabem por remetente — e cada um deles muda o que as
outras tarefas podem supor.

A v1.4 fecha os dois requisitos que faltam para o sistema sair do uso local:
**autenticação no painel** e o **sistema publicado**. A hospedagem em si ainda
não está decidida, e isso é de propósito: tudo tem de funcionar localmente
antes.

## O ambiente

Uma variável, `AMBIENTE`, com `local` (padrão) ou `publicado`. Ela decide três
coisas que mudam juntas quando o sistema sai da máquina: o `Secure` no cookie, o
desligamento de `/docs`, `/redoc` e `/openapi.json`, e a leitura do cabeçalho do
proxy. São três trincos da mesma porta, e separá-los em três variáveis deixaria
publicar o sistema com um deles esquecido.

## O que não entra

- **Sem cadastro aberto.** Não há tela de "criar conta". Usuário se cria por
  comando, no servidor.
- **Sem recuperação de senha.** Ela exigiria enviar e-mail de verdade, que está
  fora da v1 desde o briefing. Quem perde a senha pede outra pelo comando, que
  também troca senha.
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
| `GET /health` | Sonda de infraestrutura, viva desde a v0.1. Devolve `{"status": "ok"}` e nada de ninguém. O Compose e qualquer balanceador dependem dela antes de haver sessão. |
| `GET /api/saude` | A sonda da API. Mesmo motivo. |
| `POST /api/tickets` | É o formulário público. Pedir login aqui acabaria com o canal. **Com limite por IP.** |
| `POST /api/sessao` | Entrar. **Com limite de tentativas.** |
| O build do React e os arquivos estáticos | A tela do formulário e a de login precisam carregar antes de haver sessão. |

### Desligadas fora do ambiente local

`GET /docs`, `GET /redoc` e `GET /openapi.json` **estão abertas hoje** e
publicam o desenho inteiro da API: cada rota, cada campo e cada formato. Com
`AMBIENTE=publicado`, o FastAPI sobe com `docs_url`, `redoc_url` e `openapi_url`
em `None`, e as três passam a responder **404**.

Em `local` elas continuam ligadas, porque é com elas que se lê a API enquanto se
trabalha. Desligar é melhor que proteger com sessão: uma rota que não existe não
tem como ter falha de autorização.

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

### O corpo das três rotas da sessão

A T32 e a T33 são as duas pontas da mesma conversa, e correm em paralelo: se o
corpo não estiver escrito aqui, cada uma inventa o seu e a junção quebra.

| Rota | Entra | Sai |
| --- | --- | --- |
| `POST /api/sessao` | `{"usuario": "<nome>", "senha": "<senha>"}` | **200** `{"usuario": "<nome>"}` |
| `GET /api/sessao` | — | **200** `{"usuario": "<nome>"}` |
| `DELETE /api/sessao` | — | **204**, sem corpo |

**O corpo do login nunca traz o token.** Ele vai só no cookie `Set-Cookie`. O que
o 200 afirma é que existe sessão; o nome vem junto porque o painel mostra quem
está logado, e buscá-lo em uma segunda chamada seria uma ida a mais para um dado
que o servidor já tem na mão.

As recusas de `POST /api/sessao`:

| Situação | Resposta |
| --- | --- |
| Usuário inexistente **ou** senha errada | **401**, mesmo corpo nos dois casos |
| Limite de tentativas estourado | **429** com `Retry-After` em segundos |
| Semáforo de senha cheio | **503** com `Retry-After` em segundos |

O 401 de credencial é o **mesmo corpo** nos dois casos — é o ponto da seção da
senha, e um corpo que os distinguisse desfaria tudo. O 429 e o 503 são esperas
por motivos diferentes: um é o limite de tentativas, o outro é memória, e a tela
diz coisas diferentes para cada um.

**Toda resposta de rota do painel sai com `Cache-Control: no-store`.** Elas
trazem dados de cliente, e sem isso ficariam no cache do navegador depois de
alguém sair — a tela seguinte abriria a fila de quem saiu. O formulário público,
o `/health` e os arquivos estáticos não precisam.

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
| `Secure` | com `AMBIENTE=publicado` | Em `http://localhost` o navegador recusaria o cookie com `Secure`, e o desenvolvimento pararia. Fora dali, sem ele o token viaja em claro. |
| `Path=/` | sempre | A API e as telas saem do mesmo endereço. |
| `Max-Age` | igual à validade da linha | Sem ele o cookie é de sessão do navegador: some ao fechar a janela, ou sobrevive para sempre se o navegador restaurar a aba. Com ele, o navegador descarta sozinho um token que o servidor já não aceitaria. |

**Quem decide continua sendo a tabela.** O `Max-Age` é uma cortesia ao
navegador, não a regra: a API confere `expira_em` da linha em toda requisição e
responde 401 quando passou, mesmo que o cookie tenha chegado. Um cookie é dado
do cliente, e dado do cliente não decide validade.

A validade fica em `expira_em`. Proponho **7 dias**, sem renovação deslizante,
configurável por `SESSAO_VALIDADE_HORAS`.

**Sair apaga a linha.** `DELETE /api/sessao` remove o registro, não marca como
expirado: o que não existe não volta a valer por engano.

**As sessões vencidas são apagadas a cada login.** É a hora certa: já há uma
escrita na tabela, o custo entra em uma rota que não é quente, e nenhuma tarefa
agendada precisa existir só para isso. Sem a limpeza, a tabela só cresce e um
dump antigo carrega hash de sessão de meses atrás.

**As rotas que escrevem conferem o `Origin`.** Toda `POST`, `PUT` e `DELETE`
precisa de um `Origin` da lista permitida; sem ele ou com outro, **403**, mesmo
com sessão válida. O `SameSite=Lax` já cobre o caso comum, e esta é a segunda
tranca: ela não depende de o navegador implementar `SameSite` do jeito que se
espera, e vale também quando a API e a tela saem do mesmo endereço, que é
exatamente quando o `SameSite` não ajuda.

**A lista precisa caber no desenvolvimento.** O Vite encaminha `/api` ao FastAPI
com `changeOrigin: false`, então o `Origin` que chega não é o da API: é o do
servidor do Vite, `http://localhost:<FRONTEND_PORT>`. Uma lista que só conhecesse
o endereço da API responderia **403 em todo login local**, e isso pareceria
defeito da tela. A lista sai de `ORIGENS_PERMITIDAS`, separada por vírgula; em
`AMBIENTE=local`, quando ela não vem preenchida, o padrão aceita `localhost` e
`127.0.0.1` em qualquer porta. Em `AMBIENTE=publicado` ela é obrigatória, e o
processo não sobe sem ela — um padrão permissivo que sobrevivesse à publicação
seria pior que nenhuma conferência, porque pareceria que há uma.

## Senha

**`hashlib.scrypt`, da biblioteca padrão.** Sem dependência nova: `bcrypt` e
`argon2` entrariam só para isso, e o `scrypt` do Python resolve com a mesma
ideia de custo de memória.

- **Mínimo de 12 caracteres.** O comando recusa menos que isso. Com `scrypt` e
  limite de tentativas, o que ainda derruba um login é senha curta, e 12 é o
  piso que vale a pena cobrar de quem digita a senha uma vez por semana.
- **Sal por usuário**, 16 bytes aleatórios.
- **Parâmetros guardados junto do hash**, não no código. Proponho
  `n=2**15, r=8, p=1, dklen=32`, cerca de 32 MiB por verificação. Guardados na
  linha, eles podem subir depois sem invalidar as senhas de quem já existe: a
  verificação usa os parâmetros daquela linha, e a próxima troca de senha grava
  os novos.
- **Comparação com `hmac.compare_digest`**, para o tempo da comparação não
  contar quantos bytes bateram.

**No máximo duas verificações de senha ao mesmo tempo.** Cada `scrypt` pede
cerca de 32 MiB, então dez logins simultâneos pediriam 320 MiB de uma vez e
derrubariam o processo — um jeito barato de tirar o painel do ar sem acertar
nenhuma senha. Um semáforo de duas vagas segura as demais; quem espera mais do
que alguns segundos recebe **503 com `Retry-After`**, em vez de ficar pendurado.

**O limite de tentativas é conferido antes do `scrypt`.** Primeiro o contador,
depois o semáforo, só então o hash. Ao contrário, a tentativa barrada ainda
pagaria os 32 MiB, e o limite deixaria de ser defesa para virar o próprio
ataque.

**Usuário errado e senha errada respondem igual** — mesmo código, mesmo corpo e
mesmo custo de tempo. Quando o usuário não existe, o servidor calcula um
`scrypt` descartável antes de recusar; sem isso, a diferença de tempo entre as
duas respostas diria quais nomes existem. Esse cálculo também passa pelo
semáforo, senão ele seria a porta aberta que o semáforo fechou.

### O comando

`python -m app.criar_usuario` **cria e também troca a senha**. Ele pede a senha
sem ecoar e nunca a recebe por argumento — o que vai na linha de comando fica no
histórico do shell e na lista de processos.

**A troca de senha apaga todas as sessões daquele usuário.** Quem troca a senha
está, na maior parte das vezes, tirando alguém de dentro; uma sessão que
sobrevivesse à troca manteria aberta exatamente a porta que a troca queria
fechar.

### O limite de tentativas

Dois contadores, nunca um só:

| Contador | Limite | Por quê |
| --- | --- | --- |
| Por par **usuário + IP** | 5 falhas em 15 minutos | Segura quem tenta adivinhar a senha de um nome. |
| Por **IP** | 20 falhas em 15 minutos | Segura quem varre vários nomes do mesmo lugar, inclusive nomes que não existem. |

**Nunca só por usuário.** Um contador por nome deixaria qualquer pessoa, de
qualquer lugar, travar o acesso do dono do sistema só errando a senha dele cinco
vezes. O par usuário + IP tranca o atacante sem trancar quem está em outro
endereço, e o limite por IP é o que ainda alcança a varredura de nomes.

Ao passar de um dos dois, **429 com `Retry-After`**.

## Onde ficam os contadores

**Uma tabela no PostgreSQL, `limites_de_acesso`, criada na migração da T31.** Não
é memória do processo: a API pode subir em mais de um processo, e um contador por
processo multiplicaria o limite pelo número deles. O PostgreSQL já é a fila do
projeto; ser também o contador não acrescenta peça nenhuma.

Uma linha por evento — uma tentativa de login que falhou, um ticket enviado pelo
formulário — com o tipo, o **hash do endereço**, o usuário quando houver e o
instante. Contar é contar as linhas da janela; **as linhas são apagadas depois da
janela**, na mesma escrita que acrescenta a nova. Sem a limpeza a tabela só
cresce, e o que ela guarda é justamente o que não se quer guardando.

**O endereço vai em hash**, `hashlib.sha256` sobre a forma normalizada. Isso tira
o endereço em claro da tabela e dos backups. **Não é segredo contra quem tem o
banco**: o espaço do IPv4 é pequeno o bastante para ser varrido inteiro. O que
limita a exposição é a linha viver minutos, não o hash.

**IPv6 conta por `/64`.** O hash é do prefixo, não do endereço inteiro. Um
provedor entrega um `/64` ou maior a cada cliente, então contar por endereço
daria a um visitante bilhões de baldes e o limite não existiria. IPv4 conta pelo
endereço inteiro.

## Demonstração para recrutadores

**A mesma imagem, em um serviço do mesmo `compose.yaml`, com profile próprio,
banco e volume próprios, só com dados fictícios, sem login e com toda escrita
recusada no servidor.**

O motivo é o formulário público. Ele fica aberto, como tem de ficar, e **quem
escreve nele pode digitar dado real** — o nome e o e-mail de verdade de quem
testou o sistema. Um visitante que abre o painel da demonstração não pode ver
isso. Banco separado é o que garante que a fila da demonstração e a fila do
Ricardo nunca se encostem.

| Decisão | Como |
| --- | --- |
| Serviço próprio | No mesmo `compose.yaml`, com **profile próprio**, para `docker compose up` sem profile nunca subir a demonstração. |
| Banco e volume próprios | Serviço de banco próprio, volume próprio, nome de projeto próprio. |
| Sem login | `MODO_DEMONSTRACAO=1` faz a dependência de sessão devolver um usuário fictício fixo em vez de 401. |
| Escrita recusada | A mesma variável faz toda `POST`, `PUT` e `DELETE` responder **403**, inclusive `POST /api/tickets`. |
| Sem chave nem token | O serviço não recebe `GEMINI_API_KEY` nem `TELEGRAM_BOT_TOKEN`. |

### A trava que impede o acidente

**A demonstração lê apenas `DEMONSTRACAO_DATABASE_URL`, e se recusa a iniciar
sem essa variável ou se ela for igual a `DATABASE_URL`.** O processo não sobe:
termina com mensagem clara.

É a parte que importa do desenho. Sem ela, `MODO_DEMONSTRACAO=1` ligado por
engano no serviço de sempre abriria **o painel real, com dados reais, sem
login** — e não haveria nada entre o engano e o estrago. Com ela, o engano vira
um processo que não inicia. A variável separada, em vez de reaproveitar
`DATABASE_URL`, é o que torna a conferência possível: duas variáveis podem ser
comparadas, uma só não.

### Os dados

Os exemplos têm datas **relativas ao momento da carga** — cada ticket nasce com
`criado_em` a tantas horas atrás. Uma carga única envelheceria: em uma semana a
página de indicadores mostraria sete dias vazios e o painel, uma fila parada.

**Os dados são recarregados por comando: ao iniciar e uma vez por dia.** A
recarga apaga o conteúdo do banco da demonstração e insere tudo de novo, com as
datas recontadas. Ela só roda sob a trava acima — é exatamente por isso que a
trava existe antes dela.

O script de hoje, `docs/demo/dados_de_exemplo.py`, **não vai para a imagem**:
o `.dockerignore` só copia `pyproject.toml`, `alembic.ini`, `app/`, `tests/` e
`frontend/`. Então os dados e a gravação **mudam para um módulo em `app/`**, e o
script passa a ser uma casca que chama esse módulo. Um só lugar define os
exemplos, e o que gera os prints e o que roda na demonstração é o mesmo código.

O módulo **grava direto na sessão do banco**, sem passar pela API. Hoje o script
cria os tickets por `POST /api/tickets` e o resto por sessão; na demonstração
esse caminho não existe, porque toda escrita é recusada. Um caminho só é mais
simples, e o `POST /api/tickets` continua coberto pela suíte de integração, que
é onde ele deve ser exercitado.

### O que a demonstração não tem

**Nem worker, nem processo do Telegram**, e é coerente: sem escrita, nenhum
ticket novo aparece para classificar, e sem chave não haveria com que
classificar. Os tickets dos dados de exemplo já chegam classificados.

**A recusa é do servidor, não da tela.** A tela pode dizer que é uma
demonstração e que nada será gravado — e deve dizer, senão o visitante acha que
quebrou alguma coisa — mas quem recusa é a rota. Uma tela que só esconde o botão
deixa a rota no mesmo lugar.

## Teto diário de chamadas à IA

**Um teto por dia para o sistema inteiro**, contando as novas tentativas. A cota
gratuita do Gemini é por chave, não por ticket, e hoje nada no sistema impede
que uma enxurrada de tickets a consuma inteira.

- **A conta sai de `tentativas_ia`**, que já registra cada chamada, inclusive a
  repetição imediata depois de um JSON inválido. Nada de contador novo.
- **Proponho `IA_TETO_DIARIO_CHAMADAS=400`**, abaixo das 500 por dia do Gemini
  3.5 Flash-Lite, deixando folga para a avaliação usar a mesma chave.

### O dia é o do Pacífico, não o de Fortaleza

**O corte do dia é `America/Los_Angeles`**, e não `America/Fortaleza` como nos
indicadores. A cota do Google renova à **meia-noite do Pacífico**, que são 5h em
Fortaleza no horário padrão e 4h no horário de verão.

Contar em Fortaleza zeraria o contador à meia-noite daqui — cinco horas **antes**
de a cota do Google renovar. Entre 00h e 5h o sistema acharia que tem o dia
inteiro pela frente enquanto o Google ainda estaria na cota da véspera, e o teto
falharia exatamente na hora em que serve para alguma coisa. O fuso do indicador é
o de quem lê a tela; o do teto é o de quem concede a cota.

### A folga conta as reservas em andamento

Antes de reservar, o worker exige:

```
chamadas gravadas no dia
  + 2 × (tickets pendentes com tentativa marcada para o futuro)
  + 2
  ≤ IA_TETO_DIARIO_CHAMADAS
```

A folga de **2** é da reserva que está para começar: uma reserva pode fazer duas
chamadas, a inicial e a repetição depois de JSON inválido. Sem ela o teto seria
ultrapassado por uma.

As **reservas em andamento de outros workers** entram pelo termo do meio. Uma
reserva vigente de outro worker ainda vai gastar até duas chamadas que **ainda
não estão em `tentativas_ia`**; contar só o que já foi gravado deixaria dois
workers passarem do teto juntos, cada um achando que a vaga era sua.

O termo do meio conta os tickets `pendente` com `proxima_tentativa_em` no futuro
e `tentativas < 3`. **Isso inclui, além das reservas vivas, os tickets
reagendados depois de uma falha** — nada no esquema marca quando a reserva
começou, e um reagendamento de 300 s é indistinguível de uma reserva de 300 s.
Contar os dois é o lado seguro: só segura chamada, nunca deixa passar do teto. E
não chega a ser erro, porque um ticket esperando para repetir **vai mesmo**
gastar até duas chamadas.

O preço é que uma fila grande de reagendamentos deixa o worker conservador,
mesmo com orçamento sobrando. Para um sistema local, com teto de 400, é
aceitável; a alternativa seria uma coluna nova em `tickets`, fora do escopo da
T34. O `tentativas < 3` é o que tira da conta o ticket que já gastou as três e
vai para revisão manual sem chamar mais nada.

### Ao atingir o teto

**O ticket fica pendente e segue quando a cota renovar, sem gastar as três
tentativas.** É a parte que decide o desenho: desde a v0.3, a reserva de um
ticket **consome uma tentativa**, mesmo que o worker caia antes de chamar a IA.
Se o teto fosse conferido depois de reservar, bater no teto queimaria as três
tentativas de um ticket que a IA nunca viu, e ele iria para `revisao_manual` por
um limite de cota — que não é defeito nenhum da mensagem.

Então **a conferência vem antes da reserva**, na mesma transação, e sem reserva
não há tentativa consumida.

## Limite por remetente

**No formulário, por IP.** Proponho **5 tickets por hora**, com **429 e
`Retry-After`**. O contador é a tabela `limites_de_acesso`, com o endereço em
hash e o IPv6 por `/64`, como no login.

**No Telegram, por chat.** Proponho **20 mensagens por hora**, e ao passar disso
o bot não cria ticket nem chama a IA. O limite é por chat porque é o que o
Telegram dá: não há IP do outro lado. A contagem sai da tabela `mensagens`, que
já guarda cada fala com o seu instante.

**Um único aviso por janela.** Passado o limite, o cliente recebe uma mensagem
dizendo que há muitas mensagens e que a equipe vai responder — e **só uma**, por
mais que ele continue escrevendo. Avisar a cada mensagem viraria uma conversa do
bot consigo mesmo, gastaria a fila de envio e, do lado do cliente, pareceria o
sistema pior do que ele está. O aviso volta a sair na janela seguinte.

**O IP só vem do cabeçalho do proxy quando o proxy é confiável.** Sem
`PROXY_CONFIAVEL` configurado, o servidor usa o endereço da conexão e **ignora
`X-Forwarded-For` por completo**. Qualquer um pode mandar esse cabeçalho;
aceitar sempre daria a cada requisição um balde novo, e o limite viraria enfeite.

## Hospedagem

**Ainda não decidida.** O que esta versão garante é que a decisão possa ser
tomada depois sem mexer no código: `AMBIENTE=publicado` liga o `Secure` no
cookie e desliga `/docs`, `/redoc` e `/openapi.json`, `PROXY_CONFIAVEL` resolve o
endereço real, e a demonstração é um serviço separado com banco próprio. São as
coisas que qualquer hospedagem vai exigir, e as quatro são implementadas e
testadas localmente.

## A divisão entre os terminais

| Tarefa | Terminal | Caminhos |
| --- | --- | --- |
| T30 · Contrato | 1 | `docs/` e `AGENTS.md`, sem código |
| T31 · Banco, senha, sessões e contadores | 1 | `app/db/`, `app/autenticacao/`, `app/criar_usuario.py`, `app/config.py`, `tests/db/`, `tests/autenticacao/` |
| T32 · Login na API e painel protegido | 2 | `app/api/`, `app/main.py`, `tests/api/` |
| T33 · Telas de login | 2 | `frontend/` |
| T34 · Teto da IA e limite no Telegram | 3 | `app/worker/`, `app/telegram/`, `app/config.py`, `tests/worker/`, `tests/telegram/` |
| T35 · Modo demonstração | 1 | `app/api/`, `app/demonstracao/`, `app/config.py`, `compose.yaml`, `.env.example`, `docs/demo/`, `tests/api/`, `tests/demonstracao/` |
| T36 · Integração, publicação e README | 1 | `tests/integracao/`, `compose.yaml`, `.env.example`, `README.md`, `docs/` |

Mudança em `app/db/` passa pelo terminal 1, como nas versões anteriores. A T35
mexe em `app/api/`, que é do terminal 2, porque é a mesma dependência de sessão
da T32 ganhando um desvio; ela só começa depois de a T32 estar na `main`. A T31
e a T34 tocam as duas `app/config.py`, em campos diferentes: quem chegar depois
rebaseia.

## A ordem

1. **T30** sai primeiro e sozinha. É este documento: a T32 e a T33 implementam
   as duas pontas do mesmo login, e um 401 que a tela não espera trava o painel.
2. **T31, T33 e T34 correm ao mesmo tempo**, cada uma em um `git worktree` e em
   uma branch próprios, criados da branch da T30. A T33 lê este contrato contra
   uma API falsa, como a T27 fez com os indicadores, e a T34 não depende da T31:
   ela conta de `tentativas_ia` e de `mensagens`, que já existem.
3. **T32** espera a T31 na `main`: ela consulta as tabelas que a T31 cria.
4. **T35** depois da T32, porque é a dependência de sessão dela que ganha o
   desvio da demonstração.
5. **T36** por último, com tudo revisado pelo terminal 1.

Nenhum merge na `main` sem aprovação do Ricardo, por PR e commit.

## Os testes obrigatórios

### T31 · Banco, senha, sessões e contadores

- A mesma senha com sais diferentes produz hashes diferentes.
- A verificação aceita a senha certa e recusa a errada.
- Os parâmetros ficam gravados junto do hash, e um hash gravado com parâmetros
  antigos continua válido depois de os padrões subirem.
- **Senha com menos de 12 caracteres é recusada**, e uma com 12 é aceita.
- A tabela de sessões guarda o hash do token, e o token não aparece em nenhuma
  coluna.
- **Apagar as sessões vencidas** tira as vencidas e deixa as vigentes.
- O comando cria usuário, recusa nome repetido e não ecoa nem registra a senha.
- **O comando troca a senha de um usuário que já existe, e a troca apaga todas as
  sessões dele** — inclusive as que ainda não venceram.
- **No máximo duas verificações de senha ao mesmo tempo**: com o semáforo cheio,
  a terceira espera, e o teste conta quantas rodaram juntas.
- Os contadores: **o par usuário + IP recusa na sexta falha em 15 minutos**, e o
  **IP sozinho recusa na vigésima**.
- **Não existe contador só por usuário**: cinco falhas de um IP não barram o
  mesmo usuário vindo de outro endereço.
- **As linhas da tabela de contadores são apagadas depois da janela**, e a
  contagem volta a zero.
- **O endereço é gravado em hash**: o endereço em claro não aparece em nenhuma
  coluna.
- **IPv6 conta por `/64`**: dois endereços do mesmo `/64` somam no mesmo balde, e
  um `/64` diferente tem balde próprio.
- A migração sobe e desce sem perder as tabelas que já existiam.

### T32 · Login na API e painel protegido

- **Toda rota do painel responde 401 sem sessão.** O teste enumera as rotas a
  partir do próprio roteador, e não de uma lista escrita à mão, para uma rota
  nova nascer protegida em vez de nascer esquecida.
- `GET /health`, `GET /api/saude` e `POST /api/tickets` continuam respondendo
  sem sessão.
- **`/docs`, `/redoc` e `/openapi.json` respondem 200 com `AMBIENTE=local` e 404
  com `AMBIENTE=publicado`.**
- **O corpo das três rotas é o da tabela do contrato**, campo a campo: o que
  `POST /api/sessao` aceita, o que os 200 devolvem e o 204 sem corpo do
  `DELETE`. É o que a T33 consumiu enquanto a rota não existia.
- **O 401 de credencial, o 429 do limite e o 503 do semáforo são distintos**, e
  o 429 e o 503 trazem `Retry-After` em segundos.
- O login certo devolve o cookie com `HttpOnly` e `SameSite=Lax`, e **o corpo da
  resposta nunca traz o token**.
- `Secure` presente com `AMBIENTE=publicado` e ausente em `local`.
- **O cookie sai com `Max-Age` igual à validade da linha**, e **uma sessão
  vencida responde 401 mesmo com o cookie chegando** — quem decide é a tabela.
- **Toda resposta de rota do painel traz `Cache-Control: no-store`**, e o
  formulário público não precisa trazer.
- **Usuário inexistente e senha errada dão a mesma resposta.**
- **O limite é conferido antes do `scrypt`**: a tentativa barrada não chega a
  verificar senha — o teste conta as verificações.
- O limite de tentativas responde 429 com `Retry-After` e volta a aceitar depois
  da janela.
- **O login apaga as sessões vencidas**, inclusive as de outros usuários.
- `DELETE /api/sessao` apaga a linha: o mesmo cookie para de funcionar.
- Uma rota que escreve, com sessão válida e `Origin` ausente ou estranho,
  responde 403.
- **O `Origin` do servidor do Vite é aceito em `AMBIENTE=local`**, porque é ele
  que chega quando o proxy encaminha `/api`; sem isso o login local daria 403.
  Em `AMBIENTE=publicado`, `ORIGENS_PERMITIDAS` é obrigatória e o processo não
  sobe sem ela.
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
- **O 429 do limite de tentativas mostra quanto esperar**, e não se confunde com
  senha errada.
- Os três estados — enviando, erro de credencial e erro de rede — são distintos
  entre si.
- Os testes usam uma API falsa que segue este contrato, não a rota de verdade.
- Prints em 1440 e em 390 de largura, e o guia visual lido antes:
  [VISUAL.md](VISUAL.md).

### T34 · Teto da IA e limite no Telegram

- Ao atingir o teto, **o worker não reserva**: o ticket fica `pendente` e
  `tickets.tentativas` **não aumenta**.
- Quando a cota renova, o mesmo ticket é processado e **ainda tem as três
  tentativas**.
- O teto conta a repetição imediata depois de um JSON inválido.
- **A folga é de duas chamadas**: com uma só sobrando, o worker não reserva.
- **A folga conta as reservas em andamento**: com um ticket pendente marcado
  para o futuro, o worker exige duas chamadas a mais e não reserva quando elas
  não cabem; um ticket com as três tentativas gastas não entra nessa conta.
- **O corte do dia é `America/Los_Angeles`**: uma chamada feita às 2h de
  Fortaleza conta no dia anterior do Pacífico, e o teto não zera à meia-noite
  daqui.
- No Telegram, passar do limite naquele chat **não cria ticket e não chama a
  IA**; **outro chat não é afetado**.
- **O aviso sai uma única vez por janela**: a segunda e a terceira mensagem
  acima do limite não geram aviso novo, e na janela seguinte o aviso volta a
  sair.

### T35 · Modo demonstração

- Em modo demonstração, toda `POST`, `PUT` e `DELETE` responde 403, inclusive
  `POST /api/tickets`.
- Em modo demonstração, as rotas do painel respondem 200 sem sessão.
- Fora do modo demonstração, nada muda: o painel volta a exigir sessão e as
  escritas voltam a funcionar.
- **Sem `DEMONSTRACAO_DATABASE_URL`, o processo não inicia**, com mensagem clara.
- **Com `DEMONSTRACAO_DATABASE_URL` igual a `DATABASE_URL`, o processo não
  inicia.** É o teste que impede o acidente de abrir o painel real sem login.
- **A demonstração lê apenas `DEMONSTRACAO_DATABASE_URL`**: ela não abre conexão
  com a `DATABASE_URL`.
- **A recarga apaga e insere de novo**, e as datas saem relativas ao momento da
  carga: rodar duas vezes não duplica nem envelhece.
- **A recarga se recusa a rodar sob a `DATABASE_URL`**, pela mesma trava.
- O serviço da demonstração no Compose não recebe `GEMINI_API_KEY` nem
  `TELEGRAM_BOT_TOKEN`, **está sob profile próprio** e usa banco e volume
  próprios.
- **O módulo de dados em `app/` é o mesmo que o script de `docs/demo` usa**: o
  script não tem cópia dos exemplos.

### T36 · Integração, publicação e README

- De ponta a ponta: um ticket entra pelo formulário **sem login**, o worker o
  classifica em outro processo, e o painel só o mostra **depois do login**.
- De ponta a ponta na demonstração: o painel abre sem login e a escrita é
  recusada.
- O README ganha a seção do login e da demonstração, e a limitação "sem login"
  sai da lista — trocada pelas que sobrarem.
