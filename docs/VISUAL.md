# Visual do Encaminha

A referência é `docs/referencias/previa.html`: abra no navegador e use como modelo de layout, medidas, cores e comportamento. Os dados dela são fictícios. Se este texto e a prévia divergirem, vale a prévia. Regra de negócio continua valendo a do código atual.

A prévia é HTML puro. Recrie em React com os componentes que o projeto já tem; não copie o script dela.

## Princípios

- Fundo cinza muito claro, conteúdo em cartão branco, cor forte só onde há ação ou urgência.
- Densidade de ferramenta de trabalho: muitos tickets visíveis e fáceis de comparar.
- Só mostrar o que o sistema faz. Nada de SLA, responsável, base de conhecimento ou gráficos.
- Só tema claro. O bloco `.dark` do CSS fica como está.

## Tema (`frontend/src/index.css`)

Trocar no `:root`. O que não está aqui não muda.

```css
--background: oklch(0.968 0.004 264);
--foreground: oklch(0.2 0.015 264);
--card: oklch(1 0 0);
--card-foreground: oklch(0.2 0.015 264);
--popover-foreground: oklch(0.2 0.015 264);
--muted: oklch(0.967 0.004 264);
--muted-foreground: oklch(0.5 0.018 264);
--border: oklch(0.92 0.006 264);
--input: oklch(0.87 0.01 264);
```

Criar também, expostas ao Tailwind em `@theme inline`:

| Token | Valor | Uso |
|---|---|---|
| `--primary-strong` | `oklch(0.42 0.21 264.4)` | texto azul e hover do botão principal |
| `--primary-soft` | `oklch(0.955 0.024 264)` | item selecionado, faixa da sugestão, revisão manual |
| `--line` | `oklch(0.95 0.005 264)` | divisória entre linhas |
| `--high` | `oklch(0.51 0.19 27)` | prioridade alta |
| `--medium` | `oklch(0.5 0.12 60)` | prioridade média |
| `--success` | `oklch(0.47 0.12 152)` | texto de classificado e resolvido |
| `--success-soft` | `oklch(0.955 0.035 155)` | fundo de classificado e resolvido |

Cores sempre por token, nunca escritas dentro do componente. O contraste desses pares já foi medido e passa de 4,5.

## Peças

Um arquivo por peça em `frontend/src/componentes/`, porque o Ricardo vai trocar componentes depois.

- **Marca:** símbolo da prévia (caminho que se divide em dois) em SVG, com o nome. Usar também como favicon.
- **Menu lateral:** 236px, sobre o fundo cinza. Abertos, Revisão manual e Resolvidos, com contagem. "Formulário público" no rodapé, abrindo em nova aba. Abaixo de 820px vira uma barra no topo com rolagem horizontal. Componente próprio, sem instalar o `sidebar` do shadcn/ui.
- **Avatar:** iniciais do primeiro e do último nome, com cor calculada a partir do nome. Decorativo (`aria-hidden`).
- **Prioridade:** ícone e texto, sem fundo. Alta `ArrowUp`, Média `Equal`, Baixa `ArrowDown`.
- **Status:** selo com ícone, texto e fundo suave. Pendente `Clock`, Classificado `Check`, Revisão manual `UserRoundPen`, Resolvido `CircleCheck`. Ticket resolvido mostra Resolvido.

Cantos: 16px no cartão, 9px em botões e campos, 7px em selos. Inter em tudo, com título de página em 22px e peso 650.

## Telas

### Painel (`/painel`)
- Três visões no menu, guardadas na URL: Abertos (padrão), Revisão manual (abertos nesse status) e Resolvidos.
- Título da visão e, abaixo, o total e quantos têm prioridade alta.
- Busca por assunto, mensagem resumida ou cliente, feita sobre a lista já carregada e guardada na URL. Filtros de prioridade e categoria, com "Limpar" quando houver algum.
- Colunas: prioridade, assunto, cliente, categoria, status e chegada. Cabeçalho fixo ao rolar.
- Faixa vermelha de 3px na borda esquerda dos tickets de prioridade alta.
- Chegada: hora se for hoje, dia e mês se não for, com a data completa em `title`.
- A linha inteira abre o ticket, e o assunto é um link de verdade.
- Abaixo de 820px, a tabela vira a lista de blocos da prévia.

### Detalhe (`/painel/:id`)
- Três colunas: lista da visão atual (292px), conversa e dados (308px). Abaixo de 1240px a lista some. No celular, uma coluna.
- Mensagem do cliente em balão. Caixa de resposta embaixo, já com a sugestão da IA, editável.
- O texto editado vale para "Copiar" e "Responder por e-mail", mas não é salvo. Deixar isso claro no código, sem aviso na tela.
- Sem sugestão: caixa vazia com "Escreva a resposta" e sem a faixa da IA. Sugestão manual usa o título "Sugestão de resposta".
- "Corrigir" (ou "Classificar") abre os campos na própria coluna, incluindo a sugestão de resposta, que hoje já pode ser editada. Salvar e Cancelar fecham.
- Ações "Marcar como resolvido" e "Reabrir" com as regras atuais.
- Atualização automática nunca apaga texto que a pessoa está digitando.

### Formulário público (`/`)
- Duas metades: azul com marca, frase e símbolo ampliado; branca com os campos. No celular, a parte azul vira um cabeçalho.
- Manter validação, limites, contador e mensagens de erro que já existem.

### Página não encontrada
- Mesmo fundo e marca, com link para o painel.

## API necessária

`GET /api/contagens` devolve `abertos`, `revisao_manual` e `resolvidos` em uma única consulta. Revisão manual conta só abertos. O menu atualiza junto com a lista. Nenhuma outra mudança no backend.

## Obrigatório

- Manter tudo que já funciona: filtros na URL, atualização a cada 10 segundos com pendentes, esqueleto, vazio, erro com "Tentar novamente" e foco visível.
- Tudo utilizável pelo teclado. Nenhuma informação só pela cor. Respeitar `prefers-reduced-motion`.
- Nenhuma dependência nova.

## Pronto significa

Conferir em 1440px, 1100px e 390px, com 0, 1 e 30 tickets, assunto e nome longos, ticket pendente, em revisão, corrigido e resolvido. Sem rolagem horizontal da página. Prints das três telas no PR.
