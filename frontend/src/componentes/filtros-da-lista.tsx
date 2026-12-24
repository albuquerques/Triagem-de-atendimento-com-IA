/** Busca e filtros da lista, na barra abaixo do título da visão.
 *
 * Os campos de escolha são `select` nativos, como na prévia: são dois filtros
 * de uma opção só, e o nativo já traz teclado, leitor de tela e o seletor do
 * sistema no celular sem nenhum código a mais.
 *
 * A busca percorre a lista já carregada, então digitar não gera viagem à API.
 */

import { Search } from "lucide-react"
import { useId } from "react"

import {
  CATEGORIAS,
  PRIORIDADES,
  ROTULOS_DE_CATEGORIA,
  ROTULOS_DE_PRIORIDADE,
  TODOS,
  temRecorte,
  type Filtros,
} from "@/api/painel"

const CAMPO =
  "h-9 rounded-[9px] border bg-card pr-8 pl-3 font-medium outline-none appearance-none"
const SEM_RECORTE = "border-border text-foreground"
const COM_RECORTE = "border-primary bg-primary-soft text-primary-strong"

function Escolha<T extends string>({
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
        className={`w-full ${CAMPO} ${escolhido ? COM_RECORTE : SEM_RECORTE} focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50`}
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

export function FiltrosDaLista({
  filtros,
  aoMudar,
  aoLimpar,
}: {
  filtros: Filtros
  aoMudar: (mudanca: Partial<Filtros>) => void
  aoLimpar: () => void
}) {
  const idDaBusca = useId()

  return (
    <div className="flex flex-wrap items-center gap-2 px-4 pb-3.5 menu:px-6 menu:pb-4">
      <label
        htmlFor={idDaBusca}
        className="flex h-9 w-full items-center gap-2 rounded-[9px] border border-border px-[11px] text-muted-foreground focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/50 menu:w-[270px]"
      >
        <Search aria-hidden="true" className="size-4 flex-none" />
        <input
          id={idDaBusca}
          type="search"
          value={filtros.q}
          onChange={(evento) => aoMudar({ q: evento.target.value })}
          placeholder="Buscar assunto ou cliente"
          aria-label="Buscar"
          className="w-full border-0 bg-transparent text-foreground outline-none placeholder:text-muted-foreground"
        />
      </label>

      <Escolha
        rotulo="Prioridade"
        valores={PRIORIDADES}
        rotulos={ROTULOS_DE_PRIORIDADE}
        valor={filtros.prioridade}
        aoEscolher={(prioridade) => aoMudar({ prioridade })}
      />
      <Escolha
        rotulo="Categoria"
        valores={CATEGORIAS}
        rotulos={ROTULOS_DE_CATEGORIA}
        valor={filtros.categoria}
        aoEscolher={(categoria) => aoMudar({ categoria })}
      />

      {temRecorte(filtros) ? (
        <button
          type="button"
          onClick={aoLimpar}
          className="h-9 rounded-[9px] px-2 font-medium text-muted-foreground outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          Limpar
        </button>
      ) : null}
    </div>
  )
}
