/** Status do ticket: selo com ícone, texto e fundo suave.
 *
 * Resolução e status de triagem são campos separados no banco, mas na tela um
 * ticket resolvido mostra Resolvido: é a informação que importa para quem
 * trabalha na fila. O status de triagem volta a aparecer se o ticket for
 * reaberto.
 */

import { Check, CircleCheck, Clock, UserRoundPen } from "lucide-react"

import { ROTULOS_DE_STATUS, type StatusTicket } from "@/api/painel"

/** O que o selo mostra, que é o status de triagem mais o caso resolvido. */
export type EstadoDoTicket = StatusTicket | "resolvido"

export const ROTULOS_DE_ESTADO: Record<EstadoDoTicket, string> = {
  ...ROTULOS_DE_STATUS,
  resolvido: "Resolvido",
}

const APARENCIA: Record<
  EstadoDoTicket,
  { Icone: typeof Clock; cores: string }
> = {
  pendente: { Icone: Clock, cores: "bg-muted text-muted-foreground" },
  classificado: { Icone: Check, cores: "bg-success-soft text-success" },
  revisao_manual: {
    Icone: UserRoundPen,
    cores: "bg-primary-soft text-primary-strong",
  },
  resolvido: { Icone: CircleCheck, cores: "bg-success-soft text-success" },
}

/** O estado que a tela mostra para um ticket. */
export function estadoDoTicket(ticket: {
  status: StatusTicket
  resolvido_em: string | null
}): EstadoDoTicket {
  return ticket.resolvido_em === null ? ticket.status : "resolvido"
}

export function SeloDeStatus({
  estado,
  className = "",
}: {
  estado: EstadoDoTicket
  className?: string
}) {
  const { Icone, cores } = APARENCIA[estado]

  return (
    <span
      className={`inline-flex h-6 items-center gap-1.5 rounded-[7px] pr-2.5 pl-[7px] text-xs font-[550] ${cores} ${className}`}
    >
      <Icone aria-hidden="true" className="size-[13px]" />
      {ROTULOS_DE_ESTADO[estado]}
    </span>
  )
}

/** Mesma informação sem o fundo, para a lista estreita do detalhe e os blocos
 * do celular, onde o selo disputaria espaço com a prioridade. */
export function TextoDeStatus({ estado }: { estado: EstadoDoTicket }) {
  const { Icone } = APARENCIA[estado]

  return (
    <span className="inline-flex items-center gap-1.5 text-xs font-[550] text-muted-foreground">
      <Icone aria-hidden="true" className="size-3.5" />
      {ROTULOS_DE_ESTADO[estado]}
    </span>
  )
}
