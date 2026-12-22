# Telas da triagem

React, TypeScript, Vite, Tailwind e shadcn/ui, criados com o preset do
[guia visual](../docs/VISUAL.md). O estilo, a base de cor, o tema, a fonte e os
ícones vêm do preset e não devem ser trocados.

## Comandos

```bash
npm install
npm run dev        # servidor de desenvolvimento, com proxy de /api
npm run lint
npm run typecheck
npm test
npm run build      # gera dist/, servido pela API no Docker
```

## Portas

`FRONTEND_PORT` define a porta do servidor de desenvolvimento e `API_PORT` o
destino do proxy de `/api`. Os dois são lidos do `.env` do backend, na raiz do
projeto, e o ambiente do processo tem precedência. Sem nenhum dos dois, valem os
padrões 5173 e 8000. Em worktrees paralelos, use portas livres para cada um.

Só essas duas chaves são aproveitadas do `.env`: a chave da IA e as credenciais
do banco ficam no backend e nunca entram na configuração ou no build do Vite.

## Componentes

Adicione apenas os componentes do shadcn/ui que forem usados:

```bash
npx shadcn@latest add button
```
