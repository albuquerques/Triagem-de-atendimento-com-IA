/** Busca e filtros da lista, na barra abaixo do título da visão.
 *
 * Os campos de escolha são a peça `Escolha`, que a base de conhecimento também
 * usa: são filtros de uma opção só, e o `select` nativo já traz teclado, leitor
 * de tela e o seletor do sistema no celular.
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
  temRecorte,
  type Filtros,
} from "@/api/painel"
import { Escolha } from "@/componentes/escolha"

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
