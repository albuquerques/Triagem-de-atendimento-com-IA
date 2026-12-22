/** Barra superior com o nome do sistema, presente no topo de todas as telas.
 *
 * Não há menu porque o painel tem uma seção só. O nome leva ao painel, que é
 * para onde quem trabalha nos tickets volta.
 */

import { Link } from "react-router"

export const NOME_DO_SISTEMA = "Encaminha"

export function Topo({ children }: { children?: React.ReactNode }) {
  return (
    <header className="border-b border-border bg-background">
      <div className="mx-auto flex h-14 w-full max-w-6xl items-center justify-between gap-4 px-4">
        <Link
          to="/painel"
          className="rounded-sm text-base font-semibold outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          {NOME_DO_SISTEMA}
        </Link>
        {children}
      </div>
    </header>
  )
}

/** Versão sem link para as telas públicas, que não dão acesso ao painel. */
export function TopoPublico() {
  return (
    <header className="border-b border-border bg-background">
      <div className="mx-auto flex h-14 w-full max-w-[560px] items-center px-4">
        <span className="text-base font-semibold">{NOME_DO_SISTEMA}</span>
      </div>
    </header>
  )
}
