# Visual do Encaminha

Painel de trabalho: claro, direto e fácil de ler com muitos tickets. A cor indica urgência ou ação, nunca decoração.

## Criação do projeto

Na raiz do worktree, dentro da T05A:

```
npx shadcn@latest init --preset b1Ymqvgm8 --template vite --name frontend
```

- O template é `vite`, não `next`.
- Usar npm e versionar o `package-lock.json`. Não criar outro repositório Git dentro de `frontend/`.
- O preset define estilo Nova, base neutra, tema azul, fonte Inter e ícones Lucide. Não trocar.
- Adicionar só os componentes do shadcn/ui que forem usados.
- Dependências autorizadas além das que o shadcn/ui instala: `react-router`, Vitest, Testing Library e jsdom. Outras precisam da aprovação do Ricardo.

## Tema

Conferir se o CSS gerado tem estes valores no `:root` e no `.dark`. Há um ajuste intencional: `--ring` no tema claro usa o azul principal, porque o cinza original deixava o foco do teclado pouco visível.

```css
:root {
  --background: oklch(1 0 0);
  --foreground: oklch(0.145 0 0);
  --card: oklch(1 0 0);
  --card-foreground: oklch(0.145 0 0);
  --popover: oklch(1 0 0);
  --popover-foreground: oklch(0.145 0 0);
  --primary: oklch(0.488 0.243 264.376);
  --primary-foreground: oklch(0.97 0.014 254.604);
  --secondary: oklch(0.967 0.001 286.375);
  --secondary-foreground: oklch(0.21 0.006 285.885);
  --muted: oklch(0.97 0 0);
  --muted-foreground: oklch(0.556 0 0);
  --accent: oklch(0.488 0.243 264.376);
  --accent-foreground: oklch(0.97 0.014 254.604);
  --destructive: oklch(0.577 0.245 27.325);
  --border: oklch(0.922 0 0);
  --input: oklch(0.922 0 0);
  --ring: oklch(0.488 0.243 264.376);
  --chart-1: oklch(0.809 0.105 251.813);
  --chart-2: oklch(0.623 0.214 259.815);
  --chart-3: oklch(0.546 0.245 262.881);
  --chart-4: oklch(0.488 0.243 264.376);
  --chart-5: oklch(0.424 0.199 265.638);
  --radius: 0.625rem;
  --sidebar: oklch(0.985 0 0);
  --sidebar-foreground: oklch(0.145 0 0);
  --sidebar-primary: oklch(0.546 0.245 262.881);
  --sidebar-primary-foreground: oklch(0.97 0.014 254.604);
  --sidebar-accent: oklch(0.97 0 0);
  --sidebar-accent-foreground: oklch(0.205 0 0);
  --sidebar-border: oklch(0.922 0 0);
  --sidebar-ring: oklch(0.708 0 0);
}

.dark {
  --background: oklch(0.145 0 0);
  --foreground: oklch(0.985 0 0);
  --card: oklch(0.205 0 0);
  --card-foreground: oklch(0.985 0 0);
  --popover: oklch(0.205 0 0);
  --popover-foreground: oklch(0.985 0 0);
  --primary: oklch(0.424 0.199 265.638);
  --primary-foreground: oklch(0.97 0.014 254.604);
  --secondary: oklch(0.274 0.006 286.033);
  --secondary-foreground: oklch(0.985 0 0);
  --muted: oklch(0.269 0 0);
  --muted-foreground: oklch(0.708 0 0);
  --accent: oklch(0.424 0.199 265.638);
  --accent-foreground: oklch(0.97 0.014 254.604);
  --destructive: oklch(0.704 0.191 22.216);
  --border: oklch(1 0 0 / 10%);
  --input: oklch(1 0 0 / 15%);
  --ring: oklch(0.556 0 0);
  --chart-1: oklch(0.809 0.105 251.813);
  --chart-2: oklch(0.623 0.214 259.815);
  --chart-3: oklch(0.546 0.245 262.881);
  --chart-4: oklch(0.488 0.243 264.376);
  --chart-5: oklch(0.424 0.199 265.638);
  --sidebar: oklch(0.205 0 0);
  --sidebar-foreground: oklch(0.985 0 0);
  --sidebar-primary: oklch(0.623 0.214 259.815);
  --sidebar-primary-foreground: oklch(0.97 0.014 254.604);
  --sidebar-accent: oklch(0.269 0 0);
  --sidebar-accent-foreground: oklch(0.985 0 0);
  --sidebar-border: oklch(1 0 0 / 10%);
  --sidebar-ring: oklch(0.556 0 0);
}
```

A v1 usa só o tema claro, sem botão de alternância. O bloco `.dark` fica guardado para depois.

## Uso das cores

- **Azul (`primary`):** botão principal, links, foco e item ativo. Um botão azul por área da tela.
- **`accent` é azul forte neste tema:** deixar para itens de menu e seleção. O hover das linhas da tabela usa `muted`.
- **Texto secundário (`muted-foreground`):** só sobre fundo branco. Sobre `muted`, usar `foreground`.
- Nenhuma informação depende só da cor: todo selo tem texto.

### Prioridade: selo preenchido

| Valor | Texto | Classes |
|---|---|---|
| `alta` | Alta | `bg-red-100 text-red-800` |
| `media` | Média | `bg-amber-100 text-amber-800` |
| `baixa` | Baixa | `bg-zinc-100 text-zinc-700` |

### Status: ícone e texto, sem fundo

| Valor | Texto | Ícone Lucide | Cor do ícone |
|---|---|---|---|
| `pendente` | Pendente | `Clock` | cinza |
| `classificado` | Classificado | `Check` | verde |
| `revisao_manual` | Revisão manual | `UserRoundPen` | azul principal |

### Categoria: texto simples, sem cor

Financeiro, Acesso à conta, Cancelamento, Problema técnico, Outros.

## Tipografia e espaço

- Inter em tudo. Título da página 24px, título de seção 16px, texto 14px. Mínimo de 12px.
- Pesos 400, 500 e 600.
- Espaços múltiplos de 4px. Linhas da tabela com cerca de 48px.
- Bordas finas para separar áreas. Sombra só em menus e modais.

## Telas

Use Encaminha no topo de todas as telas e no título da página.

### 1. Formulário público (`/`)
- Fundo cinza claro e conteúdo em cartão branco, em uma coluna centralizada de até 560px, sem o menu do painel.
- Retirar a expressão “para acompanhar o pedido”.
- Nome, e-mail e mensagem, com rótulo visível acima do campo.
- Erro logo abaixo do campo, dizendo como corrigir. A API devolve HTTP 422 para caractere nulo.
- Ao enviar, o botão mostra "Enviando..." e fica desativado. Se falhar, o texto digitado permanece.
- Sucesso: confirmação com o número do ticket e opção de enviar outra mensagem.

### 2. Painel (`/painel`)
- Barra superior simples com o nome do sistema. Sem menu lateral, porque só existe uma seção.
- Filtro de resolução com Abertos (padrão), Resolvidos e Todos. Manter os atalhos Revisão manual e Prioridade alta.
- Filtros de status, categoria e prioridade em uma linha, com "Limpar filtros". Os filtros ficam na URL.
- Tabela: prioridade, assunto, cliente, categoria, status e data de chegada. Mais recentes primeiro.
- Sem assunto ainda: mostrar o começo da mensagem em uma linha, com reticências.
- O assunto é um link para o detalhe.
- Enquanto houver ticket pendente na tela, atualizar a cada 10 segundos, sem piscar nem perder filtros.
- No celular, cada ticket vira um bloco com prioridade, assunto, cliente e status.

### 3. Detalhe (`/painel/:id`)
- Link de volta que preserva os filtros.
- Duas colunas no computador: mensagem do cliente à esquerda, com mais espaço; classificação à direita. Uma coluna no celular.
- Indicar a origem: "Classificado pela IA" ou "Classificado manualmente".
- A resposta aparece como "Sugestão da IA", separada da mensagem, com botão de copiar. Não existe botão de enviar.
- Sem resposta sugerida: "Sem sugestão da IA para este ticket."
- Classificar ou corrigir na própria coluna direita, sem abrir outra página.
- Exibir “Marcar como resolvido” para ticket classificado em aberto e “Reabrir” para ticket resolvido.

## Estados obrigatórios

Carregando (esqueleto), vazio (o que fazer em seguida), erro (o que houve e "Tentar novamente") e sucesso.

## Acessibilidade

- Tudo funciona pelo teclado, com foco visível.
- Rótulos ligados aos campos e erros anunciados por leitor de tela.
- Respeitar `prefers-reduced-motion`.

## Não usar

Gradientes, brilho, 3D, fundo animado, emoji como ícone, ilustração de robô, cartões de métricas e gráficos. Relatórios estão fora da v1.

## Pronto significa

Além do critério da tarefa: conferir em 1440px e 390px, com 0, 1 e 30 tickets, nome e assunto longos e um ticket sem classificação. Anexar os prints ao PR.
