/** Menu das três visões, com a contagem de cada uma.
 *
 * Fica sobre o fundo cinza, fora do cartão branco: é a moldura do painel, não
 * conteúdo dele. Em telas estreitas vira uma barra no topo que rola na
 * horizontal, porque 236px de coluna não cabem ao lado da lista.
 *
 * Não usa o `sidebar` do shadcn/ui: só há três itens fixos e nenhum estado de
 * abrir e fechar, então o componente instalado traria muito mais do que o
 * necessário.
 */

import { Inbox, CircleCheck, ExternalLink, UserRoundPen } from "lucide-react"
import { useEffect, useRef } from "react"
import { Link } from "react-router"

import {
  ROTULOS_DE_VISAO,
  VISOES,
  urlDosFiltros,
  type Contagens,
  type Filtros,
  type Visao,
} from "@/api/painel"
import { Marca } from "@/componentes/marca"

const ICONES: Record<Visao, typeof Inbox> = {
  abertos: Inbox,
  revisao_manual: UserRoundPen,
  resolvidos: CircleCheck,
}

/** Trocar de visão zera filtros e busca: o recorte anterior raramente faz
 * sentido na visão nova, e a lista vazia pareceria um erro. */
function enderecoDaVisao(visao: Visao): string {
  const parametros = urlDosFiltros({
    visao,
    categoria: "todos",
    prioridade: "todos",
    q: "",
  })
  const consulta = parametros.toString()
  return consulta ? `/painel?${consulta}` : "/painel"
}

function Contagem({
  valor,
  destacada,
}: {
  valor?: number
  destacada: boolean
}) {
  if (valor === undefined) return null

  return (
    <span
      className={`ml-auto text-xs font-[550] tabular-nums ${
        destacada
          ? "rounded-full bg-primary-soft px-[7px] py-px text-primary-strong"
          : "text-muted-foreground"
      }`}
    >
      {valor}
    </span>
  )
}

export function MenuLateral({
  filtros,
  contagens,
}: {
  filtros: Filtros
  contagens: Contagens | null
}) {
  const ativa = useRef<HTMLAnchorElement>(null)

  // No celular o menu é uma barra que rola na horizontal, e a visão aberta
  // pode estar fora da vista. `nearest` nas duas direções move só o necessário,
  // sem puxar a página para cima no computador.
  //
  // As contagens chegam depois e alargam os itens, o que pode empurrar a visão
  // aberta para fora: por isso a conta refaz quando os números aparecem.
  const comContagens = contagens !== null
  useEffect(() => {
    ativa.current?.scrollIntoView?.({ inline: "nearest", block: "nearest" })
  }, [filtros.visao, comContagens])

  return (
    <nav
      aria-label="Visões do painel"
      className="flex gap-1 overflow-x-auto p-3 menu:w-[236px] menu:flex-none menu:flex-col menu:gap-0.5 menu:overflow-visible menu:p-4 menu:pr-3"
    >
      <Link
        to="/painel"
        className="flex flex-none items-center rounded-[9px] pr-1.5 outline-none focus-visible:ring-3 focus-visible:ring-ring/50 menu:px-2 menu:pt-1 menu:pb-5"
      >
        <Marca nomeOculto />
      </Link>

      {VISOES.map((visao) => {
        const Icone = ICONES[visao]
        const atual = filtros.visao === visao
        const quantos = contagens?.[visao]

        return (
          <Link
            key={visao}
            to={enderecoDaVisao(visao)}
            ref={atual ? ativa : undefined}
            aria-current={atual ? "page" : undefined}
            className={`flex h-10 flex-none items-center gap-2.5 rounded-[9px] px-2.5 font-medium whitespace-nowrap outline-none focus-visible:ring-3 focus-visible:ring-ring/50 menu:h-[38px] menu:w-full ${
              atual
                ? "bg-card text-foreground shadow-[0_1px_2px_oklch(0.2_0.02_264/0.05),0_4px_16px_oklch(0.2_0.02_264/0.035)]"
                : "text-muted-foreground hover:bg-border/60 hover:text-foreground"
            }`}
          >
            <Icone
              aria-hidden="true"
              className={`hidden size-4 menu:block ${atual ? "text-primary" : ""}`}
            />
            {ROTULOS_DE_VISAO[visao]}
            {/* Revisão manual destaca o número mesmo fora da visão: é a fila
                que pede ação de uma pessoa. */}
            <Contagem
              valor={quantos}
              destacada={atual || (visao === "revisao_manual" && !!quantos)}
            />
          </Link>
        )
      })}

      <div className="mt-auto hidden border-t border-border pt-2.5 menu:block">
        <a
          href="/"
          target="_blank"
          rel="noreferrer"
          className="flex h-[38px] w-full items-center gap-2.5 rounded-[9px] px-2.5 font-medium text-muted-foreground outline-none hover:bg-border/60 hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <ExternalLink aria-hidden="true" className="size-4" />
          Formulário público
        </a>
      </div>
    </nav>
  )
}
