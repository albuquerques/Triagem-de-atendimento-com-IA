import { Link } from "react-router"

import { Topo } from "@/componentes/topo"

export function NaoEncontrada() {
  return (
    <>
      <Topo />
      <main className="mx-auto w-full max-w-[560px] px-4 py-12">
        <h1 className="text-2xl font-semibold">Página não encontrada</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Confira o endereço ou volte ao{" "}
          <Link className="text-primary underline" to="/painel">
            painel de tickets
          </Link>
          .
        </p>
      </main>
    </>
  )
}
