# Indicadores (v1.3)

Contrato da rota `GET /api/indicadores` e as definições que ela implementa.
Escrito antes do código, na T25, porque a T26 e a T27 dependem das mesmas
definições: se a conta e o rótulo da tela discordarem, o número vira enfeite.

A v1.3 responde três perguntas sobre o atendimento: quanto tempo leva para
resolver, de que assunto são os tickets e com que frequência a equipe muda o
que a IA propôs.

## O que não entra

- **Nada por atendente.** Não existe coluna de usuário no banco e o login só
  chega na v1.4. Atribuir uma correção a alguém seria inventar.
- **Sem exportação** e **sem comparação entre períodos**. Ficam para depois de
  a tela existir e ser usada.
- **Sem tabela de resoluções.** O histórico de reaberturas não é gravado, e
  criá-lo agora custaria uma migração para um ganho que ninguém pediu. A
  consequência está dita em [Tempo até resolver](#tempo-até-resolver).

## Definições

### Período

Três opções: **7, 30 ou 90 dias**, contadas no fuso **`America/Fortaleza`**.

O fuso é explícito porque as datas são gravadas em `timestamptz`: sem fixá-lo,
o corte do dia sairia em UTC e a tela mostraria um dia enquanto o indicador
contaria outro. Um ticket que chegou às 22h de Fortaleza é de hoje para quem
atende, e precisa ser de hoje para o indicador.

Cada indicador é recortado pela data que faz sentido para ele:

| Indicador | Data que recorta |
| --- | --- |
| Volume por categoria e prioridade | criação do ticket |
| Corrigidos pela equipe | criação do ticket |
| Tempo até resolver | **resolução** do ticket |

O tempo usa a resolução, e não a criação, porque a pergunta é "quanto tempo
levaram os tickets que terminaram neste período". Recortar pela criação
deixaria de fora justamente os tickets antigos que demoraram muito, que são os
que interessam.

### Classificação vigente

É a classificação de **maior `id`** do ticket, que é como a API e o painel já
leem. A correção manual entra depois da proposta da IA, não no lugar dela.

### Tempo até resolver

Da criação do ticket até a **última** resolução: `resolvido_em - criado_em`.

Entram só os tickets com `resolvido_em` preenchido dentro do período. Um ticket
reaberto não conta enquanto não for resolvido de novo, e, quando for, conta uma
vez só, da criação original até a última resolução.

**O que isso esconde:** a reabertura apaga `resolvido_em` e nada guarda a
resolução anterior. Um ticket resolvido, reaberto dias depois e resolvido outra
vez aparece como um único atendimento longo, incluindo o tempo em que estava
fechado. É uma escolha consciente de não acrescentar tabela nesta versão, e a
tela não deve prometer precisão que o dado não tem.

A rota devolve a **mediana**, não a média: um único ticket esquecido por três
semanas desloca a média e não diz nada sobre o atendimento comum. Vem
acompanhada da **quantidade de tickets** que entraram na conta, porque uma
mediana de 4 tickets e uma de 400 não se leem do mesmo jeito.

Com nenhum ticket resolvido no período, a mediana é `null` e a quantidade é
`0` — não é zero minuto, é ausência de dado, e a tela precisa distinguir.

### Corrigidos pela equipe

Um ticket conta como corrigido quando a equipe mudou **categoria ou
prioridade** em relação à classificação da **IA imediatamente anterior**.

- **Conta uma vez por ticket**, mesmo que tenha havido várias correções.
- **Mudar só a resposta sugerida não é correção.** Reescrever o texto é trabalho
  normal de quem atende; o que mede a triagem é a categoria e a prioridade.
- **O total são os tickets que a IA classificou** no período, não todos os
  tickets.
- Uma classificação manual **sem nenhuma IA antes** não é correção: nesse caso a
  IA não propôs nada para ser corrigido.

#### Por que não se chama "acerto da IA"

Na tela o rótulo é **"Corrigidos pela equipe"**, nunca "acerto" ou "erro da IA".

Um ticket sem correção pode simplesmente não ter sido conferido por ninguém. O
número mede o que a equipe mudou, que é um fato observável; tratá-lo como
acerto da IA afirmaria uma coisa que o dado não sustenta, e quanto menos a
equipe revisar, melhor a IA pareceria.

### Não classificados pela IA

Número separado: tickets do período em `revisao_manual`, ou ainda pendentes
depois das tentativas. Fica fora da taxa de correção de propósito — a IA não
errar a categoria e a IA não conseguir responder são problemas diferentes, e
somá-los esconderia os dois.

### Volume por categoria e por prioridade

Contagem dos tickets criados no período, agrupados pela categoria e pela
prioridade da classificação vigente. Tickets ainda sem classificação nenhuma
ficam fora das duas contagens e aparecem em
[Não classificados pela IA](#não-classificados-pela-ia).

Todas as categorias e todas as prioridades aparecem na resposta, inclusive as
que ficaram em zero: uma categoria ausente da lista seria lida como falha de
carregamento, e o zero é informação.

## A rota

```
GET /api/indicadores?periodo=7|30|90
```

`periodo` é opcional e o padrão é `30`. Um valor fora dos três responde **422**,
como as outras rotas que validam parâmetro.

### Resposta

```json
{
  "periodo_dias": 30,
  "fuso": "America/Fortaleza",
  "inicio": "2026-11-30T00:00:00-03:00",
  "fim": "2026-12-30T00:00:00-03:00",
  "tempo_ate_resolver": {
    "mediana_segundos": 7380,
    "tickets": 48
  },
  "volume_por_categoria": [
    { "categoria": "financeiro", "tickets": 31 },
    { "categoria": "acesso_conta", "tickets": 12 },
    { "categoria": "cancelamento", "tickets": 7 },
    { "categoria": "problema_tecnico", "tickets": 4 },
    { "categoria": "outros", "tickets": 0 }
  ],
  "volume_por_prioridade": [
    { "prioridade": "alta", "tickets": 18 },
    { "prioridade": "media", "tickets": 24 },
    { "prioridade": "baixa", "tickets": 12 }
  ],
  "corrigidos_pela_equipe": {
    "tickets": 9,
    "classificados_pela_ia": 54
  },
  "nao_classificados_pela_ia": 6
}
```

### Campo a campo

| Campo | Tipo | O que é |
| --- | --- | --- |
| `periodo_dias` | `7 \| 30 \| 90` | o período aplicado, ecoado |
| `fuso` | `str` | sempre `America/Fortaleza`; a tela mostra, para o número ser auditável |
| `inicio`, `fim` | `datetime` | o intervalo exato usado, com deslocamento; `fim` é exclusivo |
| `tempo_ate_resolver.mediana_segundos` | `int \| null` | `null` quando nenhum ticket foi resolvido no período |
| `tempo_ate_resolver.tickets` | `int` | quantos entraram na mediana |
| `volume_por_categoria[]` | lista | as cinco categorias, sempre todas, da maior para a menor |
| `volume_por_prioridade[]` | lista | as três prioridades, sempre todas, em `alta`, `media`, `baixa` |
| `corrigidos_pela_equipe.tickets` | `int` | tickets em que a equipe mudou categoria ou prioridade |
| `corrigidos_pela_equipe.classificados_pela_ia` | `int` | o total contra o qual o anterior se lê; `0` significa sem base de comparação |
| `nao_classificados_pela_ia` | `int` | em revisão manual ou ainda pendentes |

A rota **não devolve percentual**. A divisão é da tela, que sabe mostrar "9 de
54" e sabe o que fazer quando o total é zero; um percentual calculado no
servidor viraria `null` ou `0` e perderia os dois números.

### Período vazio

Um período sem ticket nenhum responde **200**, não 404: a ausência de tickets é
uma resposta legítima. A mediana vem `null`, as listas vêm completas com zeros
e as contagens vêm `0`. A tela distingue isso de uma falha de leitura.

## Desempenho

**Nenhum índice novo é criado por antecipação.** A T26 roda `EXPLAIN (ANALYZE,
BUFFERS)` das consultas com volume grande e só acrescenta índice se o plano
mostrar ganho; o que o `EXPLAIN` mostrou fica registrado no PR.

Os candidatos, se o ganho aparecer: `tickets(criado_em)`, `tickets(resolvido_em)`
e `classificacoes(ticket_id, id DESC)` — hoje existe `ix_classificacoes_ticket_id`
só em `(ticket_id)`, e a classificação vigente ordena por `id` dentro do ticket.

## O que cada tarefa entrega

- **T25** (terminal 1) — este documento e as decisões em
  [DECISOES.md](DECISOES.md). Sem código.
- **T26** (terminal 3) — as consultas, a rota e os testes.
- **T27** (terminal 2) — a página `/painel/indicadores`.
- **T28** (terminal 1) — integração, README e print.
