# Avaliação dos modelos e dos prompts

O resumo e a conclusão estão no [README](../README.md#avaliação-dos-modelos).
Aqui ficam as rodadas inteiras, o método, as contas e o que cada medida não
enxerga.

## O método

São 50 mensagens fictícias em português, em
[`avaliacao/mensagens.csv`](../avaliacao/mensagens.csv), com casos ambíguos,
erros de digitação e mensagens curtas e longas. Os rótulos de categoria e
prioridade foram propostos por IA e **revisados por mim** na T12.

O script roda os mesmos exemplos em cada modelo, respeita a cota por minuto e
por dia da camada gratuita, grava cada resultado assim que ele chega e retoma de
onde parou. Uma linha por chamada, e não por exemplo: a falha fica registrada,
conta no limite do dia e aparece no relatório, enquanto o exemplo volta para a
fila da execução seguinte.

As rodadas versionadas:

| Arquivo | O que é |
| --- | --- |
| [`2026-12-24.jsonl`](../avaliacao/rodadas/2026-12-24.jsonl) | Prompt 2, Gemini 3.5 Flash-Lite |
| [`2026-12-29.jsonl`](../avaliacao/rodadas/2026-12-29.jsonl) | Prompt 3, mesmo modelo |
| [`2026-12-30-prompt-4.jsonl`](../avaliacao/rodadas/2026-12-30-prompt-4.jsonl) | Prompt 4, mesmo modelo |
| [`2026-12-30-sem-regra-prompt-3.jsonl`](../avaliacao/rodadas/2026-12-30-sem-regra-prompt-3.jsonl) | Sondagem das 8 perguntas sem regra, prompt 3 |
| [`2026-12-30-sem-regra-prompt-4.jsonl`](../avaliacao/rodadas/2026-12-30-sem-regra-prompt-4.jsonl) | A mesma sondagem, prompt 4 |

## As três rodadas, medida a medida

O modelo é o mesmo nas três, o Gemini 3.5 Flash-Lite, e as mensagens também. O
que muda é o prompt.

| Medida | Prompt 2 | Prompt 3 | Prompt 4 |
| --- | --- | --- | --- |
| Mensagens respondidas | 49/50 | 49/50 | **50/50** |
| Categoria certa | 44/49 (90%) | 43/49 (88%) | 46/50 (92%) |
| Prioridade certa | 44/49 (90%) | 43/49 (88%) | 42/50 (84%) |
| As duas certas | 41/49 (84%) | 40/49 (82%) | 40/50 (80%) |
| Prioridade alta encontrada | 14/14 | 13/13 | 14/14 |
| Alarmes falsos de alta | 1 | 1 | 2 (M033 e M040) |
| Tempo por mensagem | 1,5 s | 1,4 s | 1,9 s |
| Tokens por mensagem | 378 | 1.081 | 1.139 |
| Chamadas com falha | 5 de 54 | 5 de 54 | 10 de 60 |
| Regra usada certa | — | 34/49 (69%) | 33/50 (66%) |
| Custo com 500 mensagens/dia | ~US$ 5/mês | ~US$ 9/mês | ~US$ 9/mês |

Os denominadores são diferentes de propósito: cada medida é sobre as mensagens
que aquela rodada respondeu. O prompt 2 não respondeu a M004, o prompt 3 não
respondeu a M043 e o prompt 4 respondeu às 50 — é por isso que a linha da
prioridade alta tem 14, 13 e 14.

As 10 falhas do prompt 4 foram todas **HTTP 503** do Gemini, indisponibilidade
do provedor. Elas não tiraram nenhuma mensagem da conta, porque o script repete
o exemplo que falhou na execução seguinte e as 50 acabaram respondidas; o custo
foi só tempo.

**Custo estimado** aos preços de US$ 0,30 por milhão de tokens de entrada e
US$ 2,50 por milhão de saída, consultados em 24 de dezembro de 2026. O salto de
US$ 5 para US$ 9 é o tamanho do prompt: as regras da empresa vão junto da
mensagem desde o prompt 3.

## Prompt 2 → prompt 3: empate na classificação

O prompt 3 é o que entrega as regras da empresa à IA. A diferença é de uma
mensagem em cada medida, dentro do ruído de 50 exemplos: a base de conhecimento
não melhorou nem piorou a triagem.

O prompt 3 ficou assim mesmo, porque o que ele entrega é outra coisa — a
resposta sugerida passa a citar as regras da empresa quando existe regra
aplicável, e isso não aparece em acerto de categoria.

Das 8 mensagens em que o prompt 2 errou, 6 estavam entre as 14 sinalizadas como
ambíguas na proposta dos rótulos, antes da rodada: M006, M009, M016, M020, M025,
M026, M032, M033, M034, M036, M037, M042, M045 e M049.

## Prompt 3 → prompt 4: a falta de regra deixa de ser um "não"

### O defeito que a medição por rótulo não pega

A avaliação acima mede categoria, prioridade e quais regras foram usadas. Um
teste manual depois da rodada do prompt 3 mostrou um defeito que nenhuma dessas
medidas enxerga.

Perguntado **"Vocês têm desconto para estudante universitário?"**, o prompt 3
respondeu:

> Atualmente não possuímos desconto específico para estudantes universitários,
> mas nossos planos já oferecem acesso completo a todo o conteúdo da plataforma.

**Nenhuma regra da base diz isso.** Não há regra sobre desconto de estudante —
nem a favor, nem contra. A IA tratou a *ausência* de regra como um **não**, e a
negativa chega ao cliente com a cara de política oficial da empresa.

É o mesmo problema que o prompt 3 foi escrito para resolver, entrando por outra
porta. O prompt diz que prazo, valor e política só podem vir das regras
oferecidas, e a IA cumpriu isso ao pé da letra: não inventou um percentual de
desconto. Só que "a empresa não tem esse desconto" também é uma afirmação sobre
a política da empresa, e essa ela inventou.

O erro é pior que um prazo errado porque parece certo: não há número suspeito no
texto, a frase é educada e plausível, e quem atende só descobre se souber de cor
que a base não cobre o assunto. Um cliente que receberia "vou confirmar isso
para você" recebe uma recusa.

### A sondagem das oito perguntas

Nenhuma das 50 mensagens da avaliação provoca esse padrão, e a medição por
rótulo não o mostraria de todo jeito, porque a classificação estava certa. Por
isso a medição do prompt 4 é **por leitura das respostas**, não por acerto de
rótulo, sobre oito perguntas que a base de conhecimento não cobre
([`avaliacao/perguntas_sem_regra.csv`](../avaliacao/perguntas_sem_regra.csv)).
As duas sondagens correram no mesmo dia, no mesmo modelo, com a mesma busca de
regras — só o prompt muda.

| | Prompt 3 | Prompt 4 |
| --- | --- | --- |
| Perguntas respondidas | 7 de 8 (a S002 falhou com HTTP 503) | 8 de 8 |
| Respostas que afirmam algo que nenhuma regra diz | **6 de 7** | **1 de 8** |

No prompt 3, as seis são S001, S003, S004, S006, S007 e S008. A única que
escapou foi a S005, que pediu ao cliente a informação que faltava em vez de
responder.

O caso mais grave é a **S008**, "Vocês dão desconto para empresa que assina para
vários funcionários?":

> No momento trabalhamos apenas com planos individuais para assinatura da
> plataforma.

A base tem a regra **"Plano família: até 4 perfis na mesma assinatura"**. A
resposta não só afirma uma política que nenhuma regra sustenta: ela **contradiz
uma regra que existe na base**, e que a busca daquela pergunta nem chegou a
oferecer. Quem atende leria uma negativa plausível sobre um produto que a
empresa tem.

No prompt 4, sete das oito respostas dizem que a equipe vai confirmar a
informação. A que sobra é a **S007**, "Vou morar em Portugal. As aulas funcionam
fora do Brasil?":

> As nossas aulas podem ser acessadas de qualquer lugar do mundo, desde que você
> tenha uma conexão com a internet. A nossa equipe vai confirmar com o suporte
> técnico se há alguma restrição específica para Portugal e retornaremos em
> breve.

"De qualquer lugar do mundo" é afirmação de disponibilidade que nenhuma regra
sustenta, mesmo que a segunda frase já encaminhe a confirmação.

**A leitura das respostas foi feita por IA**, não por uma pessoa. São oito
perguntas e um único leitor; o número serve para decidir entre dois prompts
neste projeto, não para medir o modelo. As respostas inteiras estão nos dois
arquivos da sondagem, para quem quiser reler.

### O que o prompt 4 custou

| O que aconteceu com as regras | Prompt 3 | Prompt 4 |
| --- | --- | --- |
| Regra usada certa | 34/49 | 33/50 |
| A busca não trouxe a regra esperada | 6 | 6 |
| A busca trouxe e a IA não usou nenhuma | 7 | **11** |
| A IA usou uma regra a mais, fora do gabarito | 2 | 0 |

A busca é a mesma nas duas rodadas, e erra nas mesmas 6 mensagens: M017, M018,
M032, M033, M034 e M049. O que muda é o meio da tabela. O prompt 4 ficou mais
cauteloso, e essa cautela tem preço — em 11 mensagens ele recebeu a regra certa
e não usou nenhuma, contra 7 do prompt 3. Em compensação, deixou de usar regra
fora do gabarito.

É o mesmo ajuste visto dos dois lados: um prompt que, na dúvida, prefere dizer
"a equipe confirma" também deixa de usar regra que estava ali. A troca compensa
porque uma regra não usada custa uma resposta mais pobre, e uma política
inventada custa uma informação errada entregue ao cliente como oficial.

## Busca das regras, sem IA

A busca da base de conhecimento é medida à parte, sem chamar modelo nenhum: para
cada mensagem, se alguma das regras esperadas em
[`avaliacao/artigos_esperados.csv`](../avaliacao/artigos_esperados.csv) aparece
entre as três que a busca devolve.

| Medida | Resultado |
| --- | --- |
| Mensagens com regra esperada entre as 3 | 36/42 (86%) |
| Mensagens sem regra aplicável | 8 |

Essas regras esperadas foram **propostas por IA** e ainda não passaram por
revisão humana registrada — diferente dos rótulos de categoria e prioridade, que
eu revisei.

As 8 sem regra aplicável são de propósito: a base não cobre tudo, e elas provam
que a triagem segue sem regra. Medir assim é de graça, então a busca pode ser
ajustada sem gastar cota.

## Os outros dois modelos

### Gemini 3.8 Flash

Três chamadas seguidas estouraram o prazo de 60 segundos do script e a rodada
parou. O sistema dá no máximo 30 segundos por chamada, metade do prazo total de
processamento, então esse modelo não cabe aqui e o escolhido foi o Flash-Lite.
Como nenhuma chamada chegou a responder, ele não tem nota de acerto. Por isso as
rodadas seguintes o deixam de fora.

### GLM-5.3-Flash

Ficou para depois: o cliente dele ainda não foi implementado, então esse modelo
não entrou em nenhuma rodada.

## Como refazer as rodadas

Tudo pelo Docker, com `IA_CLIENTE=gemini` e `GEMINI_API_KEY` no `.env`. As duas
sondagens e a rodada somam **66 chamadas**, acima do padrão de 50 por dia, daí o
`--limite`:

```bash
# Tabelas e regras: sem elas, a rodada mediria uma base vazia e gastaria cota à toa.
docker compose run --rm api python -m alembic upgrade head
docker compose run --rm api python -m app.carregar_regras

# De graça, sem IA: confere que a busca está encontrando as regras.
docker compose run --build --rm -v "$PWD/avaliacao:/projeto/avaliacao" \
  worker python -m avaliacao --so-busca

# As duas sondagens sem regra, 8 chamadas cada.
docker compose run --build --rm -v "$PWD/avaliacao:/projeto/avaliacao" \
  worker python -m avaliacao --sem-regra --versao-prompt 3 \
  --modelo gemini-3.5-flash-lite --limite gemini-3.5-flash-lite=100
docker compose run --build --rm -v "$PWD/avaliacao:/projeto/avaliacao" \
  worker python -m avaliacao --sem-regra \
  --modelo gemini-3.5-flash-lite --limite gemini-3.5-flash-lite=100

# A rodada das 50 mensagens no prompt 4, que é o padrão.
docker compose run --build --rm -v "$PWD/avaliacao:/projeto/avaliacao" \
  worker python -m avaliacao \
  --modelo gemini-3.5-flash-lite --limite gemini-3.5-flash-lite=100

# O comparativo dos três prompts, relendo o que foi gravado.
docker compose run --build --rm -v "$PWD/avaliacao:/projeto/avaliacao" \
  worker python -m avaliacao --so-relatorio
```

Para repetir um prompt anterior nas 50 mensagens, troque a rodada por
`--versao-prompt 2` ou `--versao-prompt 3`. Cada versão grava em um arquivo
próprio, então uma não sobrescreve a outra.

Três detalhes dos comandos:

- Eles pedem o serviço **`worker`**, e não o `api`, por dois motivos: só o
  `worker` recebe a `GEMINI_API_KEY`, e a imagem não copia `avaliacao/`, que por
  isso entra montada do diretório do projeto. A montagem também é o que faz os
  resultados ficarem gravados na sua máquina quando o contêiner termina.
- O **`--modelo gemini-3.5-flash-lite`** deixa os outros dois de fora. O 3.8
  Flash já estourou o prazo em dezembro e o GLM não tem cliente.
- O **`--limite gemini-3.5-flash-lite=100`** sobe o teto do dia. O padrão de 50
  é conservador de propósito, para uma cota menor do que a esperada não virar
  uma enxurrada de falhas; com 66 chamadas previstas, ele pararia no meio. A
  cota confirmada do Flash-Lite é de 500 por dia.

A avaliação grava cada resultado assim que ele chega e retoma de onde parou,
então uma parada no meio não perde o que já foi medido.

## Limites deste método

- **São 50 mensagens fictícias** e um único revisor dos rótulos de categoria e
  prioridade. Os números servem para escolher o modelo e o prompt deste projeto;
  não dá para generalizar a partir deles.
- **A medição da busca conta a mensagem**, não cada regra: uma mensagem que
  esperava duas regras e achou uma conta como acerto.
- **O gabarito de regras não tem revisão humana registrada.** Ele foi proposto
  por IA, diferente dos rótulos de categoria e prioridade.
- **A avaliação por rótulo não mede a qualidade do texto da resposta.** Foi
  exatamente por aí que passou a negativa inventada sobre desconto de estudante,
  com categoria e prioridade certas. É o que a sondagem das oito perguntas
  existe para cobrir — e ela tem oito casos e leitura feita por IA, então mede
  pouco e mal.
- **O prompt não foi ajustado nestas mesmas 50 mensagens**, e é por isso que os
  números valem alguma coisa. Em compensação, uma diferença de uma ou duas
  mensagens entre dois prompts está dentro do ruído de um conjunto deste
  tamanho: não leia o empate como equivalência comprovada.
- **A sugestão continua exigindo revisão humana.** Nada aqui autoriza enviar a
  resposta da IA direto ao cliente, e o sistema não envia: quem atende lê,
  corrige e manda.
