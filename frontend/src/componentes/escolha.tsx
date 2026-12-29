/** Filtro de uma opção só, usado na lista de tickets e na base de conhecimento.
 *
 * É um `select` nativo, como na prévia: o nativo já traz teclado, leitor de tela
 * e o seletor do sistema no celular sem nenhum código a mais. A primeira opção é
 * o rótulo do filtro e vale por "sem recorte"; escolhida qualquer outra, o campo
 * ganha a borda azul que mostra que há recorte ativo.
 */

import { TODOS } from "@/api/painel"

const CAMPO =
  "h-9 rounded-[9px] border bg-card pr-8 pl-3 font-medium outline-none appearance-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
const SEM_RECORTE = "border-border text-foreground"
const COM_RECORTE = "border-primary bg-primary-soft text-primary-strong"

export function Escolha<T extends string>({
  rotulo,
  valores,
  rotulos,
  valor,
  aoEscolher,
}: {
  rotulo: string
  valores: readonly T[]
  rotulos: Record<T, string>
  valor: T | typeof TODOS
  aoEscolher: (valor: T | typeof TODOS) => void
}) {
  const escolhido = valor !== TODOS

  return (
    <span className="relative flex-1 menu:flex-none">
      <select
        aria-label={rotulo}
        value={valor}
        onChange={(evento) => aoEscolher(evento.target.value as T)}
        className={`w-full ${CAMPO} ${escolhido ? COM_RECORTE : SEM_RECORTE}`}
      >
        <option value={TODOS}>{rotulo}</option>
        {valores.map((item) => (
          <option key={item} value={item}>
            {rotulos[item]}
          </option>
        ))}
      </select>
      {/* O chevron fica por cima do campo, que esconde o da plataforma. */}
      <svg
        aria-hidden="true"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth={2}
        strokeLinecap="round"
        strokeLinejoin="round"
        className="pointer-events-none absolute top-2.5 right-2.5 size-4 text-muted-foreground"
      >
        <path d="m6 9 6 6 6-6" />
      </svg>
    </span>
  )
}
