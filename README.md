# Encaminha

Encaminha é um sistema de triagem de atendimento: o cliente escreve por um
formulário ou pelo Telegram, e cada mensagem vira um ticket classificado por IA
em categoria e prioridade, com um assunto e uma resposta sugerida. O atendente
abre o painel já com a fila organizada, corrige o que a IA errou e responde —
pelo próprio painel, quando a conversa veio do Telegram.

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
  C -->|Telegram| T[Processo do Telegram]
  T -->|grava a mensagem| DB[("PostgreSQL<br/>banco e fila")]
  API -->|salva como pendente| DB
  DB -->|reserva o próximo| W[Worker]
  W <-->|classifica| IA[Modelo de IA]
  W -->|classificado, ou revisão manual| DB
  DB --> P[Painel do atendente]
  P -->|correção manual| DB
  P -->|resposta na fila de envio| DB
  DB -->|entrega a pendente| T
  T -->|resposta| C
```

A API responde ao cliente assim que grava o ticket. A classificação acontece
depois, no worker, e nada do que acontece com a IA muda a confirmação que o
cliente já recebeu.

No Telegram o caminho é o mesmo, com um processo a mais nas duas pontas: ele
recebe as mensagens por long polling e entrega as respostas que o atendente
deixou na fila. A API nunca fala com o Telegram.

## A base de conhecimento

A IA sozinha sabe escrever bem, mas não sabe o prazo de reembolso desta
empresa. Sem isso, a sugestão inventa um número plausível, que chega ao cliente
com a cara de política oficial e só é descoberto depois de enviado.

As regras da empresa ficam na tabela `artigos`. Antes de chamar a IA, o worker
procura na mensagem do cliente as regras que combinam e as entrega em um bloco
separado do texto dele. O prompt diz que prazo, valor e política só podem vir
desses textos: sem regra aplicável, a sugestão pede ao cliente o que falta em
vez de inventar. A separação dos blocos também é o que impede uma instrução
escrita dentro da mensagem do cliente de passar por regra da empresa.

A busca é a busca textual do próprio PostgreSQL, na configuração `portuguese`,
com peso maior no título, no máximo três regras por mensagem e só entre as
ativas. Sem extensão e sem dependência nova. Uma mensagem que a base não cobre
é classificada do mesmo jeito: a triagem é o trabalho principal e não para por
falta de regra.

Cada classificação guarda uma cópia do título e do texto das regras que usou. A
resposta nasceu daquela redação, então mostrar o texto de hoje ao lado de uma
sugestão de ontem contaria uma história falsa de por que a IA respondeu aquilo.
A cópia também sobrevive à desativação da regra.

### Carregar as regras iniciais

O sistema sobe com a base vazia. As regras de exemplo — treze, de uma
plataforma fictícia de cursos — ficam em
[`app/conhecimento/regras_iniciais.json`](app/conhecimento/regras_iniciais.json)
e entram com um comando:

```bash
docker compose run --rm api python -m app.carregar_regras
```

O comando só insere a chave que ainda não existe. Rodar de novo não duplica
nada e não desfaz o que foi editado pelo painel, que é quem manda depois da
primeira carga.

### Manter as regras pelo painel

Em **Base de conhecimento**, no menu do painel, dá para criar, editar, ativar e
desativar regras. Não existe apagar: desativar tira a regra de circulação sem
quebrar as classificações que a usaram, e a redação de hoje pode ser útil de
novo amanhã. Sair do formulário com texto não salvo pede confirmação, porque a
regra escrita ali não fica em rascunho em lugar nenhum.

Editar uma regra muda o que a IA recebe **da próxima vez**. As classificações
já feitas continuam mostrando o texto da época.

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

**Conversa do Telegram** — quando o ticket veio do bot, o detalhe mostra a
conversa inteira: o cliente à esquerda, o atendimento à direita e os avisos
automáticos no meio. Cada resposta enviada traz a hora e o estado da entrega, e
a que falhou tem o botão de reenviar.

![Conversa de um ticket vindo do Telegram](docs/demo/conversa-telegram.png)

**Base de conhecimento** — as regras da empresa que a IA pode usar. A lista
mostra categoria, estado e quando cada regra mudou, com busca e filtros. Uma
regra sai de circulação sendo desativada, nunca apagada: o texto continua ali e
as classificações que a usaram continuam apontando para ele.

![Base de conhecimento com as regras da empresa](docs/demo/base-de-conhecimento.png)

**As regras por trás de uma sugestão** — no detalhe, "Baseada em" lista as
regras que sustentaram a resposta. Cada uma abre com o texto que estava
valendo na hora da classificação, não o de hoje, e leva à regra atual na base.
Um ticket classificado sem regra nenhuma diz isso com todas as letras.

![Detalhe mostrando as regras que sustentaram a sugestão](docs/demo/detalhe-regras.png)

**Indicadores** — três perguntas sobre o atendimento: quanto tempo leva para
resolver, de que assunto são os tickets e com que frequência a equipe muda o
que a IA propôs. O período é de 7, 30 ou 90 dias, sempre no horário de
Fortaleza, e a tela diz qual usou.

![Indicadores do atendimento no período](docs/demo/indicadores.png)

O número das correções se chama **"Corrigidos pela equipe"**, e não "acerto da
IA", de propósito: um ticket sem correção pode simplesmente não ter sido
conferido por ninguém. O que o sistema sabe é o que a equipe mudou; tratar isso
como acerto faria a IA parecer melhor quanto menos gente revisasse.

Os tickets que a IA não classificou aparecem à parte, separados dos que ainda
estão na fila — a IA errar a categoria e a IA não dar conta são problemas
diferentes. O ticket que ela não classificou continua contando como falha dela
mesmo depois que alguém o classifica à mão, senão a falha sumiria do indicador
justamente quando é consertada.

O tempo até resolver vai da criação até a última resolução. Um ticket reaberto e
resolvido de novo conta uma vez só, com o período fechado incluído, e a tela diz
isso: o sistema não guarda o histórico de reaberturas, e o número não promete
precisão que o dado não tem. As definições completas estão em
[docs/INDICADORES.md](docs/INDICADORES.md).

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

**O Telegram é um terceiro processo.** Só ele conhece `TELEGRAM_BOT_TOKEN` e só
ele fala com a API do bot, por long polling curto — nada do sistema fica exposto
à internet. A API grava a resposta do atendente como pendente de envio e nunca
chama o Telegram: a tela recebe a confirmação na hora, e uma indisponibilidade
do bot não faz a resposta se perder.

**Na dúvida, não repetir.** O recebimento só é confirmado ao Telegram depois do
commit, então uma queda no meio faz a mensagem chegar de novo em vez de sumir, e
o par de chat e id da mensagem barra a duplicata. No sentido inverso vale o
contrário: se o pedido saiu e a resposta se perdeu, a mensagem pode ter sido
entregue, então ela fica como falha e quem decide reenviar é o atendente. Entre
perder e repetir uma resposta para o cliente, o sistema escolhe o erro que uma
pessoa consegue corrigir.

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

São 540 testes de Python e 332 das telas, com um cliente de IA falso e
determinístico e um servidor local no lugar da API do Telegram: a suíte roda sem
chave, sem rede e sem custo.

Os testes de ponta a ponta sobem a API, os workers e o processo do Telegram como
processos separados do sistema operacional, no mesmo PostgreSQL, e conversam com
a API por HTTP. O processo do Telegram fala com um servidor local que imita a
API do bot, então nem ele precisa de rede ou de token. Cada caso abaixo é um
teste:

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

No canal Telegram:

- a mensagem recebida vira um ticket com o canal de origem, sem e-mail e com o
  nome que o cliente usa no Telegram;
- a resposta escrita no painel chega ao cliente, e com o processo do Telegram
  fora do ar ela fica na fila em vez de se perder — é a prova de que a API não
  fala com o bot;
- um envio sem resposta do Telegram fica registrado como falha que pode ter
  sido entregue, e o atendente pode reenviá-lo;
- esse mesmo envio não é repetido sozinho: voltas depois, o servidor continua
  tendo recebido a resposta uma única vez;
- duas mensagens seguidas do cliente entram no mesmo ticket e geram uma
  classificação só;
- derrubado com `SIGKILL` antes de confirmar o recebimento, o processo
  reencontra a mesma mensagem ao voltar e não a grava duas vezes;
- o mesmo chat não abre dois tickets ao mesmo tempo.

Na base de conhecimento, cada teste confere os dois lados da mesma entrega: o
que o worker **levou à IA** e o que a API mostra depois. Sem o primeiro, a
suíte não distinguiria a regra que chegou ao modelo da que só aparece na tela.

- a mensagem que casa com uma regra chega à IA com ela, e a regra aparece no
  detalhe;
- a mensagem sem regra aplicável é classificada do mesmo jeito, e o detalhe diz
  que nenhuma regra foi usada;
- a regra desativada não é oferecida à IA e continua na base, com as
  classificações antigas intactas;
- reativada, ela volta a ser oferecida;
- a regra editada depois da classificação não muda o ticket antigo: o detalhe
  continua mostrando o texto da época, e a classificação seguinte já recebe o
  texto novo;
- a correção manual que conserva a resposta palavra por palavra herda as regras
  da sugestão;
- o ticket que entra pelo Telegram passa pelo mesmo caminho e mostra as regras
  no detalhe.

Nos indicadores, os testes de ponta a ponta leem os números **depois** de mexer
no ticket pelo mesmo caminho que a tela usa — o formulário cria, o worker
classifica em outro processo, e a correção, a resolução e a reabertura passam
pela API. Uma conta que lesse os dados por outro caminho passaria no teste de
unidade e continuaria errada aqui.

- o período sem ticket nenhum responde vazio, com mediana nula e as listas
  completas em zero, em vez de falhar;
- o ticket que o worker classificou entra no grupo da IA e no volume, e antes
  disso conta como pendente;
- a correção feita pela API conta uma vez, mesmo repetida, e a que volta ao que
  a IA dissera não conta;
- resolver alimenta o tempo, reabrir o tira da conta e resolver de novo o traz
  de volta;
- com um ticket classificado, um que a IA não deu conta e um ainda na fila, os
  três grupos somam o total — e o que a IA não classificou continua contando
  como falha dela depois que a equipe o classifica à mão.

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

### Gemini 3.5 Flash-Lite, prompt 3

A rodada de 29 de dezembro de 2026, em
[`avaliacao/rodadas/2026-12-29.jsonl`](avaliacao/rodadas/2026-12-29.jsonl).
Mesmas 50 mensagens, mesmo modelo; o que muda é o prompt, que agora recebe as
regras da empresa. Respondeu 49 das 50.

| Medida | Resultado | Prompt 2 |
| --- | --- | --- |
| Categoria certa | 43/49 (88%) | 44/49 (90%) |
| Prioridade certa | 43/49 (88%) | 44/49 (90%) |
| As duas certas | 40/49 (82%) | 41/49 (84%) |
| Prioridade alta encontrada | 13/13, com 1 alarme falso | 14/14, com 1 alarme falso |
| Tempo por mensagem | 1,4 s de mediana | 1,5 s |
| Tokens por mensagem | 1.081 | 378 |
| Chamadas com falha | 5 de 54 | 5 de 54 |
| Regra usada certa | 34/49 (69%) | — |

As duas rodadas deixaram uma mensagem sem resposta, mas não a mesma: o prompt 2
não respondeu a M004, de prioridade média, e o prompt 3 não respondeu a M043,
de prioridade alta. Por isso a linha da prioridade alta tem denominador
diferente nas duas colunas.

**Entre as mensagens respondidas**, nenhuma das duas rodadas deixou passar uma
urgência real. Mas no prompt 3 a mensagem que ficou sem resposta, a M043, era
justamente de prioridade alta: ela não entra na conta de 13/13 porque não houve
classificação nenhuma, e na prática seria uma urgência sem triagem até alguém
olhar o ticket. Uma falha de chamada em mensagem urgente custa o mesmo que um
erro de prioridade.

**Empate na classificação.** A diferença é de uma mensagem em cada medida, o
que está dentro do ruído de 50 exemplos: a base de conhecimento não melhorou
nem piorou a triagem. **O prompt 3 fica assim mesmo**, porque o que ele entrega
é outra coisa — a resposta sugerida passa a citar as regras da empresa quando
existe regra aplicável, e isso não aparece em acerto de categoria. Mas ele
**não resolveu o problema da política inventada**, pelo motivo que a próxima
seção mostra.

O preço é o tamanho do prompt: 1.081 tokens por mensagem contra 378, quase o
triplo, porque as regras vão junto.

**Custo estimado:** cerca de US$ 9 por mês para 500 mensagens por dia, contra
US$ 5 do prompt 2, aos mesmos preços de US$ 0,30 por milhão de tokens de
entrada e US$ 2,50 por milhão de saída.

#### O que a medição não pegou: a falta de regra virando "não"

A avaliação acima mede categoria, prioridade e quais regras foram usadas. Um
teste manual depois da rodada mostrou um defeito que nenhuma dessas medidas
enxerga.

Perguntado **"Vocês têm desconto para estudante universitário?"**, o prompt 3
respondeu:

> Atualmente não oferecemos desconto específico para estudantes universitários.

**Nenhuma regra da base diz isso.** Não há regra sobre desconto de estudante —
nem a favor, nem contra. A IA tratou a *ausência* de regra como um **não**, e a
negativa chega ao cliente com a cara de política oficial da empresa.

É o mesmo problema que o prompt 3 foi escrito para resolver, entrando por outra
porta. O prompt diz que prazo, valor e política só podem vir das regras
oferecidas, e a IA cumpriu isso ao pé da letra: não inventou um percentual de
desconto. Só que "a empresa não tem esse desconto" também é uma afirmação sobre
a política da empresa, e essa ela inventou.

O erro é pior que um prazo errado, porque parece certo: não há número suspeito
no texto, a frase é educada e plausível, e quem atende só descobre se souber de
cor que a base não cobre o assunto. Um cliente que receberia "vou confirmar
isso para você" recebe uma recusa.

Nenhuma das 50 mensagens da avaliação pergunta algo que a base não cobre de
forma a provocar esse padrão, e a medição por categoria e prioridade não teria
como mostrá-lo de todo jeito: a classificação estava certa. **A versão 4 do
prompt trata disso**, e a medição dela é por leitura humana das respostas, não
por acerto de rótulo.

#### Os 15 erros de regra

De 49 mensagens respondidas, 34 usaram exatamente as regras esperadas. Os 15
erros se dividem assim:

| O que aconteceu | Quantas |
| --- | --- |
| A busca não trouxe a regra esperada | 6 |
| A busca trouxe e a IA não usou nenhuma | 7 |
| A IA usou uma regra a mais, fora do gabarito | 2 |

São dois problemas diferentes, e a divisão diz onde mexer. Os 6 primeiros são
da busca textual; os 7 do meio são do prompt, que ofereceu a regra certa e não
foi seguido. Mexer no prompt não resolveria os 6, e ajustar a busca não
resolveria os 7.

### Gemini 3.8 Flash

Três chamadas seguidas estouraram o prazo de 60 segundos do script e a rodada
parou. O sistema dá no máximo 30 segundos por chamada, metade do prazo total de
processamento, então esse modelo não cabe aqui e o escolhido foi o Flash-Lite.
Como nenhuma chamada chegou a responder, ele não tem nota de acerto.

### GLM-5.3-Flash

Ficou para depois: o cliente dele ainda não foi implementado, então esse modelo
não entrou nesta rodada.

### Busca das regras, sem IA

A busca da base de conhecimento é medida à parte, sem chamar modelo nenhum:
para cada mensagem, se alguma das regras esperadas em
`avaliacao/artigos_esperados.csv` aparece entre as três que a busca devolve.
Essas regras esperadas foram **propostas por IA** e ainda não passaram por
revisão humana registrada — diferente dos rótulos de categoria e prioridade,
que eu revisei.

| Medida | Resultado |
| --- | --- |
| Mensagens com regra esperada entre as 3 | 36/42 (86%) |
| Mensagens sem regra aplicável | 8 |

As 8 sem regra aplicável são de propósito: a base não cobre tudo, e elas
provam que a triagem segue sem regra. Medir assim é de graça, então a busca
pode ser ajustada sem gastar cota.

### Prompt 3 contra o prompt 2

As duas rodadas estão nas tabelas acima: o prompt 2 em 24 de dezembro de 2026,
o prompt 3 em 29 de dezembro. **Empate na classificação**, com diferença de uma
mensagem em cada medida. O prompt 3 fica porque responde com as regras da
empresa, não porque classifica melhor.

Para refazer a comparação, com o sistema no Docker:

```bash
# Tabelas e regras: sem as regras carregadas, a rodada mediria uma base vazia.
docker compose run --rm api python -m alembic upgrade head
docker compose run --rm api python -m app.carregar_regras

# De graça, sem IA: confere que a busca está encontrando as regras.
docker compose run --build --rm -v "$PWD/avaliacao:/projeto/avaliacao" \
  worker python -m avaliacao --so-busca

# A rodada. O 3.8 Flash fica de fora: ele já estourou o prazo em dezembro.
docker compose run --build --rm -v "$PWD/avaliacao:/projeto/avaliacao" \
  worker python -m avaliacao --versao-prompt 3 --limite gemini-3.8-flash=0

# O comparativo, relendo o que foi gravado.
docker compose run --build --rm -v "$PWD/avaliacao:/projeto/avaliacao" \
  worker python -m avaliacao --so-relatorio
```

Os três comandos da avaliação pedem o `worker`, e não o `api`, por dois
motivos: só o `worker` recebe a `GEMINI_API_KEY`, e a imagem não copia
`avaliacao/`, que por isso entra montada do diretório do projeto. A montagem
também é o que faz os resultados ficarem gravados na sua máquina quando o
contêiner termina. A rodada ainda precisa de `IA_CLIENTE=gemini` e da
`GEMINI_API_KEY` no `.env`.

A avaliação grava cada resultado assim que ele chega e retoma de onde parou,
então uma parada no meio não perde o que já foi medido.

### Limites deste método

São 50 mensagens fictícias e um único revisor dos rótulos de categoria e
prioridade. Os números servem para escolher o modelo deste projeto; não dá para
generalizar a partir deles.

A medição da busca conta a mensagem que encontrou ao menos uma regra esperada,
não cada regra: uma mensagem que esperava duas e achou uma conta como acerto.

**A avaliação não mede a qualidade do texto da resposta.** Ela compara
categoria, prioridade e quais regras foram usadas — nada disso diz se a
sugestão que chega ao cliente está bem escrita, é útil ou é verdadeira. Esse
limite não é teórico: foi exatamente por ali que passou a resposta que
[inventou uma negativa](#o-que-a-medição-não-pegou-a-falta-de-regra-virando-não)
sobre desconto de estudante, com categoria e prioridade certas. Como é
justamente no texto que o prompt 3 deveria ganhar do 2, o empate nas tabelas
acima não é a história toda, e também não é prova de que o prompt 3 cumpre o
que promete.

**O prompt não foi ajustado nestas mesmas 50 mensagens**, e é por isso que os
números valem alguma coisa. Em compensação, uma diferença de uma mensagem entre
dois prompts está dentro do ruído de um conjunto deste tamanho: não leia o
empate como equivalência comprovada.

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

# Carrega as regras iniciais da base de conhecimento.
docker compose run --rm api python -m app.carregar_regras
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

### Ligar o canal Telegram

O canal é opcional: sem ele, o sistema roda só com o formulário. Para ligar,
crie um bot e suba o terceiro processo.

1. No Telegram, converse com o [@BotFather](https://t.me/BotFather), mande
   `/newbot` e escolha um nome e um usuário terminado em `bot`. Ele devolve um
   token parecido com `1234567890:AAE...`.
2. Escreva o token no `.env` local:

   ```bash
   TELEGRAM_BOT_TOKEN=1234567890:AAE...
   ```

3. Suba o processo, que tem um profile próprio:

   ```bash
   docker compose --profile telegram up -d telegram
   ```

O token vai só para esse processo: ele é o único que fala com a API do bot, e a
API do Encaminha nunca a chama. Sem token, o processo encerra dizendo o que
falta; com um token recusado, encerra avisando que ele é inválido.

Para acompanhar uma conversa de ponta a ponta: procure o seu bot no Telegram e
mande `/start`, que responde com as boas-vindas sem abrir ticket. Mande em
seguida uma mensagem de verdade — ela vira um ticket com o canal Telegram, o
cliente recebe a confirmação de recebimento e, em alguns segundos, o worker
classifica. Abra o ticket em <http://localhost:8000/painel>, escreva no campo de
resposta e clique em **Enviar pelo Telegram**: a resposta sai da fila e chega à
conversa. Se o envio falhar, a mensagem mostra o motivo e o botão de reenviar.

A integração usa long polling: nada precisa estar publicado na internet, e não
há webhook para configurar.

Para parar tudo: `docker compose --profile worker --profile telegram down`.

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
python -m avaliacao --so-relatorio    # só relê o que já foi gravado
python -m avaliacao --so-busca        # mede a busca das regras, sem IA
```

Nenhum dos três gasta cota. A rodada real, que gasta, está em
[Prompt 3 contra o prompt 2](#prompt-3-contra-o-prompt-2), com os comandos pelo
Docker.

`--so-busca` não chama modelo nenhum: compara o que a busca devolve com as
regras esperadas em `avaliacao/artigos_esperados.csv`, propostas por IA.
É o que permite ajustar a busca sem queimar cota. Ele precisa do banco com as
regras carregadas:

```bash
DATABASE_URL="$DATABASE_TEST_URL" python -m app.carregar_regras
DATABASE_URL="$DATABASE_TEST_URL" python -m avaliacao --so-busca
```

## Limitações

- **Sem login.** O painel não tem autenticação: qualquer pessoa com o endereço
  abre a fila. Por isso o sistema é para uso local.
- **Uso local.** Ele roda na sua máquina com Docker Compose, não está publicado
  e não foi preparado para a internet.
- **Dados fictícios.** As mensagens, as pessoas e os endereços deste repositório
  são inventados. Nada aqui é dado real de cliente.
- **Um processo do Telegram por vez.** Uma trava no PostgreSQL garante que só
  uma instância receba as mensagens, então o canal não escala para vários
  processos ao mesmo tempo. Para o uso local, é o que se quer.
- **Só texto no Telegram.** Foto, áudio e arquivo não são lidos: a legenda vale
  como texto e, sem legenda, o bot pede que o cliente escreva.

## Próximas versões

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
