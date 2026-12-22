/** Campo de escolha em lista, com o rótulo ligado ao gatilho.
 *
 * Serve à barra de filtros do painel e ao formulário de classificação do
 * detalhe, que só diferem no destaque do rótulo e na largura. Em `discreto`, o
 * rótulo fica menor e em `muted-foreground`, como a barra de filtros pede.
 */

import { useId } from "react"

import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"

export type Opcao = { value: string; label: string }

export function CampoEmLista({
  rotulo,
  valor,
  opcoes,
  aoEscolher,
  discreto = false,
  classeDoCampo = "",
  desabilitado = false,
  idDoErro,
}: {
  rotulo: string
  valor: string
  opcoes: Opcao[]
  aoEscolher: (valor: string) => void
  discreto?: boolean
  classeDoCampo?: string
  desabilitado?: boolean
  /** Erro ligado ao campo, anunciado por leitor de tela quando existe. */
  idDoErro?: string
}) {
  const id = useId()

  return (
    <div className="grid gap-1.5">
      <Label
        htmlFor={id}
        className={discreto ? "text-xs text-muted-foreground" : ""}
      >
        {rotulo}
      </Label>
      <Select
        items={opcoes}
        value={valor}
        disabled={desabilitado}
        // O base-ui admite limpar a escolha; aqui sempre há um valor, e um
        // nulo inesperado deixa o campo como está.
        onValueChange={(escolhido) => {
          if (escolhido !== null) aoEscolher(escolhido)
        }}
      >
        <SelectTrigger
          id={id}
          aria-invalid={idDoErro ? true : undefined}
          aria-describedby={idDoErro}
          className={`h-9 w-full ${classeDoCampo}`}
        >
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

/** Monta as opções de um filtro ou campo a partir dos valores e dos rótulos. */
export function opcoesDe<T extends string>(
  valores: readonly T[],
  rotulos: Record<T, string>
): Opcao[] {
  return valores.map((valor) => ({ value: valor, label: rotulos[valor] }))
}
