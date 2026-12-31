/** Página não encontrada: o mesmo fundo e a mesma marca das demais telas, com
 * o caminho de volta ao painel. */

import { Link } from "react-router"

import { Marca } from "@/componentes/marca"

export function NaoEncontrada() {
  return (
    <div className="grid altura-minima-da-tela grid-rows-[auto_1fr] bg-background">
      <div className="p-4 menu:p-6">
        <Link
          to="/painel"
          className="inline-flex rounded-[9px] outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <Marca />
        </Link>
      </div>
      <main className="grid place-items-center px-5 pb-16 text-center">
        <div>
          <h1 className="text-[22px] font-[650] tracking-[-0.02em]">
            Página não encontrada
          </h1>
          <p className="mt-2 text-muted-foreground">
            Confira o endereço ou volte à lista de tickets.
          </p>
          <Link
            to="/painel"
            className="mt-5 inline-flex h-9 items-center justify-center rounded-[9px] border border-primary bg-primary px-3.5 font-[550] text-primary-foreground outline-none hover:bg-primary-strong focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            Ir para o painel
          </Link>
        </div>
      </main>
    </div>
  )
}
