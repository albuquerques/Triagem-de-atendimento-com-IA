/** Selos de prioridade e status, conforme o guia visual.
 *
 * Prioridade é selo preenchido; status é ícone com texto, sem fundo. Nenhum dos
 * dois depende só da cor: os dois sempre trazem o texto.
 */

import { Check, Clock, UserRoundPen } from "lucide-react"

import {
  ROTULOS_DE_CATEGORIA,
  ROTULOS_DE_PRIORIDADE,
  ROTULOS_DE_STATUS,
  type Categoria,
  type Prioridade,
  type StatusTicket,
} from "@/api/painel"

const CORES_DE_PRIORIDADE: Record<Prioridade, string> = {
  alta: "bg-red-100 text-red-800",
  media: "bg-amber-100 text-amber-800",
  baixa: "bg-zinc-100 text-zinc-700",
}

const ICONES_DE_STATUS: Record<
  StatusTicket,
  { Icone: typeof Clock; cor: string }
> = {
  pendente: { Icone: Clock, cor: "text-zinc-500" },
  classificado: { Icone: Check, cor: "text-green-600" },
  revisao_manual: { Icone: UserRoundPen, cor: "text-primary" },
}

/** Traço quando ainda não há classificação, para a coluna não ficar em branco. */
export const SEM_VALOR = "—"

export function SeloDePrioridade({
  prioridade,
}: {
  prioridade: Prioridade | null
}) {
  if (prioridade === null) {
    return <span className="text-sm text-muted-foreground">{SEM_VALOR}</span>
  }

  return (
    <span
      className={`inline-flex h-6 items-center rounded-md px-2 text-xs font-medium ${CORES_DE_PRIORIDADE[prioridade]}`}
    >
      {ROTULOS_DE_PRIORIDADE[prioridade]}
    </span>
  )
}

export function SeloDeStatus({ status }: { status: StatusTicket }) {
  const { Icone, cor } = ICONES_DE_STATUS[status]

  return (
    <span className="inline-flex items-center gap-1.5 text-sm">
      <Icone aria-hidden="true" className={`size-4 ${cor}`} />
      {ROTULOS_DE_STATUS[status]}
    </span>
  )
}

export function TextoDeCategoria({
  categoria,
}: {
  categoria: Categoria | null
}) {
  if (categoria === null) {
    return <span className="text-sm text-muted-foreground">{SEM_VALOR}</span>
  }

  return <span className="text-sm">{ROTULOS_DE_CATEGORIA[categoria]}</span>
}
