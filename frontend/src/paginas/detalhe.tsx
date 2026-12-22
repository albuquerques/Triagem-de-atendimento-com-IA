import { useParams } from "react-router"

import { Topo } from "@/componentes/topo"

/** Tela 3 do guia visual. A classificação manual entra na T08. */
export function Detalhe() {
  const { id } = useParams()

  return (
    <>
      <Topo />
      <main className="mx-auto w-full max-w-6xl px-4 py-8">
        <h1 className="text-2xl font-semibold">Ticket {id}</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          O detalhe e a classificação manual entram na T08.
        </p>
      </main>
    </>
  )
}
