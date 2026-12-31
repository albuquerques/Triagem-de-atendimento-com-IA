/** Moldura das telas de trabalho: o menu das visões e o cartão branco.
 *
 * O menu fica sobre o fundo cinza e o conteúdo dentro do cartão, que ocupa a
 * altura da janela no computador e cresce com o conteúdo no celular.
 *
 * As contagens do menu vivem aqui porque as duas telas as mostram. `versao`
 * é o que faz o menu atualizar junto com a lista: a tela a incrementa quando
 * recarrega ou quando muda um ticket, e a moldura busca os números de novo.
 */

import { useEffect, useState, type ReactNode } from "react"

import { buscarContagens, type Contagens, type Filtros } from "@/api/painel"
import { MenuLateral, type SecaoDoMenu } from "@/componentes/menu-lateral"

export function useContagens(versao: number): Contagens | null {
  const [contagens, setContagens] = useState<Contagens | null>(null)

  useEffect(() => {
    const controle = new AbortController()
    let abandonado = false

    buscarContagens(controle.signal)
      .then((lidas) => {
        if (!abandonado) setContagens(lidas)
      })
      .catch(() => {
        // Sem os números, o menu continua navegável: eles são um apoio, e um
        // erro aqui não pode esconder a lista.
      })

    return () => {
      abandonado = true
      controle.abort()
    }
  }, [versao])

  return contagens
}

export function Moldura({
  filtros,
  contagens,
  secao,
  children,
}: {
  filtros: Filtros
  contagens: Contagens | null
  /** Qual item do menu fica marcado. As telas da base passam "base"; as de
   * ticket deixam o padrão. */
  secao?: SecaoDoMenu
  children: ReactNode
}) {
  return (
    <div className="flex altura-minima-da-tela flex-col menu:altura-da-tela menu:flex-row">
      <MenuLateral filtros={filtros} contagens={contagens} secao={secao} />
      <main className="flex min-w-0 flex-1 flex-col px-2 pb-2 menu:overflow-hidden menu:py-3 menu:pr-3 menu:pl-0">
        <div className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-[16px] border border-border bg-card shadow-[0_1px_2px_oklch(0.2_0.02_264/0.05),0_4px_16px_oklch(0.2_0.02_264/0.035)]">
          {children}
        </div>
      </main>
    </div>
  )
}
