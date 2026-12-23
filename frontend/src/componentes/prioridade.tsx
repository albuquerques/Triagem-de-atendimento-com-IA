/** Prioridade: ícone e texto, sem fundo.
 *
 * A seta dá a leitura de relance e o texto garante que a informação não dependa
 * só da cor. Sem classificação, um travessão ocupa o lugar para a coluna não
 * ficar em branco.
 */

import { ArrowDown, ArrowUp, Equal } from "lucide-react"

import { ROTULOS_DE_PRIORIDADE, type Prioridade } from "@/api/painel"

export const SEM_VALOR = "—"

const APARENCIA: Record<Prioridade, { Icone: typeof ArrowUp; cor: string }> = {
  alta: { Icone: ArrowUp, cor: "text-high" },
  media: { Icone: Equal, cor: "text-medium" },
  baixa: { Icone: ArrowDown, cor: "text-muted-foreground" },
}

export function TextoDePrioridade({
  prioridade,
  className = "",
}: {
  prioridade: Prioridade | null
  className?: string
}) {
  if (prioridade === null) {
    return <span className="text-muted-foreground">{SEM_VALOR}</span>
  }

  const { Icone, cor } = APARENCIA[prioridade]

  return (
    <span
      className={`inline-flex items-center gap-1.5 font-[550] ${cor} ${className}`}
    >
      <Icone aria-hidden="true" className="size-3.5 [stroke-width:2.6]" />
      {ROTULOS_DE_PRIORIDADE[prioridade]}
    </span>
  )
}
