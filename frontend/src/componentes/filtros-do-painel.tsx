/** Barra de filtros do painel.
 *
 * O recorte de resolução vem primeiro, com os atalhos ao lado, e os filtros de
 * triagem ficam em uma linha abaixo. Todos se combinam: mudar um só troca o seu
 * campo e mantém os demais.
 *
 * No celular, a barra não cabe em uma linha: os atalhos e os filtros ficam em
 * duas colunas, em vez de virar uma pilha alta que empurra a lista para fora da
 * tela.
 */

import { useId } from "react"

import {
  CATEGORIAS,
  PRIORIDADES,
  RESOLUCOES,
  ROTULOS_DE_CATEGORIA,
  ROTULOS_DE_PRIORIDADE,
  ROTULOS_DE_RESOLUCAO,
  ROTULOS_DE_STATUS,
  STATUS,
  TODOS,
  temFiltroAlemDoPadrao,
  type Filtros,
} from "@/api/painel"
import {
  CampoEmLista,
  opcoesDe,
  type Opcao,
} from "@/componentes/campo-em-lista"
import { Button } from "@/components/ui/button"

/** A opção "todos" encabeça cada filtro, porque é o estado sem recorte. */
function comSemRecorte<T extends string>(
  valores: readonly T[],
  rotulos: Record<T, string>,
  semRecorte: string
): Opcao[] {
  return [{ value: TODOS, label: semRecorte }, ...opcoesDe(valores, rotulos)]
}

const OPCOES_DE_STATUS = comSemRecorte(
  STATUS,
  ROTULOS_DE_STATUS,
  "Qualquer status"
)
const OPCOES_DE_CATEGORIA = comSemRecorte(
  CATEGORIAS,
  ROTULOS_DE_CATEGORIA,
  "Qualquer categoria"
)
const OPCOES_DE_PRIORIDADE = comSemRecorte(
  PRIORIDADES,
  ROTULOS_DE_PRIORIDADE,
  "Qualquer prioridade"
)

/** Botão que liga e desliga um recorte de um clique. O estado fica em
 * `aria-pressed` para não depender da cor. */
function Atalho({
  rotulo,
  ligado,
  aoAlternar,
}: {
  rotulo: string
  ligado: boolean
  aoAlternar: () => void
}) {
  return (
    <Button
      type="button"
      size="lg"
      variant={ligado ? "secondary" : "outline"}
      aria-pressed={ligado}
      onClick={aoAlternar}
    >
      {rotulo}
    </Button>
  )
}

export function FiltrosDoPainel({
  filtros,
  aoMudar,
  aoLimpar,
}: {
  filtros: Filtros
  aoMudar: (mudanca: Partial<Filtros>) => void
  aoLimpar: () => void
}) {
  const grupo = useId()

  return (
    <section aria-label="Filtros" className="grid gap-4">
      <div className="grid gap-4 md:flex md:flex-wrap md:items-center md:justify-between">
        <fieldset className="grid grid-cols-3 gap-1 rounded-lg border border-border p-1 md:flex md:items-center">
          <legend className="sr-only">Resolução</legend>
          {RESOLUCOES.map((resolucao) => {
            const id = `${grupo}-${resolucao}`
            const ativo = filtros.resolucao === resolucao

            return (
              <div key={resolucao} className="flex">
                <input
                  id={id}
                  className="peer sr-only"
                  type="radio"
                  name={`${grupo}-resolucao`}
                  value={resolucao}
                  checked={ativo}
                  onChange={() => aoMudar({ resolucao })}
                />
                <label
                  htmlFor={id}
                  className="w-full cursor-pointer rounded-md px-3 py-1.5 text-center text-sm font-medium text-muted-foreground peer-checked:bg-primary peer-checked:text-primary-foreground peer-focus-visible:ring-3 peer-focus-visible:ring-ring/50 hover:text-foreground peer-checked:hover:text-primary-foreground"
                >
                  {ROTULOS_DE_RESOLUCAO[resolucao]}
                </label>
              </div>
            )
          })}
        </fieldset>

        <div className="grid grid-cols-2 gap-2 md:flex md:flex-wrap md:items-center">
          <Atalho
            rotulo="Revisão manual"
            ligado={filtros.status === "revisao_manual"}
            aoAlternar={() =>
              aoMudar({
                status:
                  filtros.status === "revisao_manual"
                    ? TODOS
                    : "revisao_manual",
              })
            }
          />
          <Atalho
            rotulo="Prioridade alta"
            ligado={filtros.prioridade === "alta"}
            aoAlternar={() =>
              aoMudar({
                prioridade: filtros.prioridade === "alta" ? TODOS : "alta",
              })
            }
          />
        </div>
      </div>

      <div className="grid grid-cols-2 items-end gap-3 md:flex md:flex-wrap">
        <CampoEmLista
          rotulo="Status"
          discreto
          classeDoCampo="md:min-w-44"
          valor={filtros.status}
          opcoes={OPCOES_DE_STATUS}
          aoEscolher={(status) =>
            aoMudar({ status: status as Filtros["status"] })
          }
        />
        <CampoEmLista
          rotulo="Categoria"
          discreto
          classeDoCampo="md:min-w-44"
          valor={filtros.categoria}
          opcoes={OPCOES_DE_CATEGORIA}
          aoEscolher={(categoria) =>
            aoMudar({ categoria: categoria as Filtros["categoria"] })
          }
        />
        <CampoEmLista
          rotulo="Prioridade"
          discreto
          classeDoCampo="md:min-w-44"
          valor={filtros.prioridade}
          opcoes={OPCOES_DE_PRIORIDADE}
          aoEscolher={(prioridade) =>
            aoMudar({ prioridade: prioridade as Filtros["prioridade"] })
          }
        />
        <Button
          type="button"
          size="lg"
          variant="ghost"
          onClick={aoLimpar}
          disabled={!temFiltroAlemDoPadrao(filtros)}
        >
          Limpar filtros
        </Button>
      </div>
    </section>
  )
}
