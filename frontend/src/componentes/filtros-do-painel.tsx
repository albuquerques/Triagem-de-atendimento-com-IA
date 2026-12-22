/** Barra de filtros do painel.
 *
 * O recorte de resolução vem primeiro, com os atalhos ao lado, e os filtros de
 * triagem ficam em uma linha abaixo. Todos se combinam: mudar um só troca o seu
 * campo e mantém os demais.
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
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"

type Opcao = { value: string; label: string }

/** A opção "todos" encabeça cada filtro, porque é o estado sem recorte. */
function opcoes<T extends string>(
  valores: readonly T[],
  rotulos: Record<T, string>,
  semRecorte: string
): Opcao[] {
  return [
    { value: TODOS, label: semRecorte },
    ...valores.map((valor) => ({ value: valor, label: rotulos[valor] })),
  ]
}

const OPCOES_DE_STATUS = opcoes(STATUS, ROTULOS_DE_STATUS, "Qualquer status")
const OPCOES_DE_CATEGORIA = opcoes(
  CATEGORIAS,
  ROTULOS_DE_CATEGORIA,
  "Qualquer categoria"
)
const OPCOES_DE_PRIORIDADE = opcoes(
  PRIORIDADES,
  ROTULOS_DE_PRIORIDADE,
  "Qualquer prioridade"
)

function FiltroEmLista({
  rotulo,
  valor,
  opcoes,
  aoEscolher,
}: {
  rotulo: string
  valor: string
  opcoes: Opcao[]
  aoEscolher: (valor: string) => void
}) {
  const id = useId()

  return (
    <div className="grid gap-1.5">
      <Label htmlFor={id} className="text-xs text-muted-foreground">
        {rotulo}
      </Label>
      <Select
        items={opcoes}
        value={valor}
        // O base-ui admite limpar a escolha; aqui sempre há um valor, e um
        // nulo inesperado deixa o filtro como está.
        onValueChange={(escolhido) => {
          if (escolhido !== null) aoEscolher(escolhido)
        }}
      >
        <SelectTrigger id={id} className="h-9 w-full min-w-44">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {opcoes.map((opcao) => (
            <SelectItem key={opcao.value} value={opcao.value}>
              {opcao.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  )
}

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
      <div className="flex flex-wrap items-center justify-between gap-4">
        <fieldset className="flex items-center gap-1 rounded-lg border border-border p-1">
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
                  className="cursor-pointer rounded-md px-3 py-1.5 text-sm font-medium text-muted-foreground peer-checked:bg-primary peer-checked:text-primary-foreground peer-focus-visible:ring-3 peer-focus-visible:ring-ring/50 hover:text-foreground peer-checked:hover:text-primary-foreground"
                >
                  {ROTULOS_DE_RESOLUCAO[resolucao]}
                </label>
              </div>
            )
          })}
        </fieldset>

        <div className="flex flex-wrap items-center gap-2">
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

      <div className="flex flex-wrap items-end gap-3">
        <FiltroEmLista
          rotulo="Status"
          valor={filtros.status}
          opcoes={OPCOES_DE_STATUS}
          aoEscolher={(status) =>
            aoMudar({ status: status as Filtros["status"] })
          }
        />
        <FiltroEmLista
          rotulo="Categoria"
          valor={filtros.categoria}
          opcoes={OPCOES_DE_CATEGORIA}
          aoEscolher={(categoria) =>
            aoMudar({ categoria: categoria as Filtros["categoria"] })
          }
        />
        <FiltroEmLista
          rotulo="Prioridade"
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
