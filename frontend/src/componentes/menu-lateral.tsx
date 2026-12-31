/** Menu do painel: as três visões de tickets, com a contagem de cada uma, a
 * base de conhecimento e os indicadores.
 *
 * Fica sobre o fundo cinza, fora do cartão branco: é a moldura do painel, não
 * conteúdo dele. Em telas estreitas vira uma barra no topo que rola na
 * horizontal, porque 236px de coluna não cabem ao lado da lista.
 *
 * A base de conhecimento e os indicadores ficam separados das visões por uma
 * divisória: as três primeiras são recortes da mesma fila de tickets, e os dois
 * de baixo são outro assunto, as regras que a IA consulta e a leitura sobre a
 * fila. Sem a divisória, pareceriam mais filas.
 *
 * Não usa o `sidebar` do shadcn/ui: são poucos itens fixos e nenhum estado de
 * abrir e fechar, então o componente instalado traria muito mais do que o
 * necessário.
 */

import {
  BookOpen,
  ChartColumn,
  Inbox,
  CircleCheck,
  ExternalLink,
  LogOut,
  UserRoundPen,
} from "lucide-react"
import { useEffect, useId, useRef, type ReactNode, type RefObject } from "react"
import { Link } from "react-router"

import {
  ROTULOS_DE_VISAO,
  VISOES,
  urlDosFiltros,
  type Contagens,
  type Filtros,
  type Visao,
} from "@/api/painel"
import { ENDERECO_DA_BASE } from "@/api/artigos"
import { ENDERECO_DOS_INDICADORES } from "@/api/indicadores"
import { Avatar } from "@/componentes/avatar"
import { Marca } from "@/componentes/marca"
import { useDemonstracao } from "@/componentes/demonstracao"
import { useSessao } from "@/componentes/sessao"

/** O `DELETE /api/sessao` que não deu certo. O texto diz as duas coisas que
 * importam: a saída não aconteceu e a sessão continua aberta. Sem a segunda,
 * quem lesse só "não foi possível sair" poderia fechar a aba achando que, no
 * pior dos casos, ficou um botão sem efeito. */
export const FALHA_AO_SAIR = "Não foi possível sair. A sessão continua aberta."

/** Em que seção do painel a tela está: a fila de tickets, a base de
 * conhecimento ou os indicadores. É o que decide qual item do menu aparece como
 * o atual. */
export type SecaoDoMenu = "tickets" | "base" | "indicadores"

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

/** Um item do menu: ícone, rótulo e, nas visões, a contagem. */
function Item({
  para,
  icone: Icone,
  rotulo,
  atual,
  referencia,
  children,
}: {
  para: string
  icone: typeof Inbox
  rotulo: string
  atual: boolean
  referencia?: RefObject<HTMLAnchorElement | null>
  children?: ReactNode
}) {
  return (
    <Link
      to={para}
      ref={referencia}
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
      {rotulo}
      {children}
    </Link>
  )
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
  secao = "tickets",
}: {
  filtros: Filtros
  contagens: Contagens | null
  secao?: SecaoDoMenu
}) {
  const identificador = useId()
  const avisoDaSaida = `${identificador}-falha-ao-sair`
  const ativa = useRef<HTMLAnchorElement>(null)
  // O menu lê a sessão do contexto em vez de recebê-la por prop: cinco telas
  // montam esta moldura, e nenhuma delas tem o que dizer sobre quem está
  // logado. Fora do provedor, o contexto cai no padrão e o "Sair" não faz nada.
  const { usuario, sair, saindo, falhaAoSair } = useSessao()
  // Na demonstração não há sessão para largar: o painel já abre sem login,
  // e o botão só levaria a um 403. Esconder é mais honesto que desligar. Pelo
  // mesmo motivo sai o atalho para o formulário público: ali "/" leva ao
  // painel, e um link que volta para onde já se está não é atalho nenhum.
  const demonstracao = useDemonstracao()

  // No celular o menu é uma barra que rola na horizontal, e a visão aberta
  // pode estar fora da vista. `nearest` nas duas direções move só o necessário,
  // sem puxar a página para cima no computador.
  //
  // As contagens chegam depois e alargam os itens, o que pode empurrar a visão
  // aberta para fora: por isso a conta refaz quando os números aparecem.
  const comContagens = contagens !== null
  useEffect(() => {
    ativa.current?.scrollIntoView?.({ inline: "nearest", block: "nearest" })
  }, [filtros.visao, secao, comContagens])

  return (
    <nav
      aria-label="Seções do painel"
      className="flex items-center gap-1 p-3 menu:w-[236px] menu:flex-none menu:flex-col menu:items-stretch menu:gap-0.5 menu:p-4 menu:pr-3"
    >
      {/* Na barra do celular este trecho é o que rola na horizontal, e o rodapé
          fica fora dele, parado à direita: "Sair" é a saída do painel e não
          pode depender de rolar a barra até o fim para aparecer. No computador
          a caixa some (`display: contents`) e os itens voltam a ser filhos
          diretos da coluna, para o rodapé continuar colado embaixo. */}
      <div className="flex min-w-0 flex-1 items-center gap-1 overflow-x-auto menu:contents">
        <Link
          to="/painel"
          className="flex flex-none items-center rounded-[9px] pr-1.5 outline-none focus-visible:ring-3 focus-visible:ring-ring/50 menu:px-2 menu:pt-1 menu:pb-5"
        >
          <Marca nomeOculto />
        </Link>

        {VISOES.map((visao) => {
          const atual = secao === "tickets" && filtros.visao === visao

          return (
            <Item
              key={visao}
              para={enderecoDaVisao(visao)}
              icone={ICONES[visao]}
              rotulo={ROTULOS_DE_VISAO[visao]}
              atual={atual}
              referencia={atual ? ativa : undefined}
            >
              {/* Revisão manual destaca o número mesmo fora da visão: é a fila
                que pede ação de uma pessoa. */}
              <Contagem
                valor={contagens?.[visao]}
                destacada={
                  atual || (visao === "revisao_manual" && !!contagens?.[visao])
                }
              />
            </Item>
          )
        })}

        {/* A base de conhecimento e os indicadores não são mais filas de
          tickets, então uma divisória os separa: uma linha à esquerda na barra
          do celular, que rola na horizontal, e uma linha acima na coluna do
          computador. Os indicadores vêm abaixo da base porque leem o que as
          duas telas de cima produzem. */}
        <span className="flex flex-none items-center gap-1 border-l border-border pl-1 menu:mt-2 menu:w-full menu:flex-col menu:items-stretch menu:gap-0.5 menu:border-t menu:border-l-0 menu:pt-2 menu:pl-0">
          <Item
            para={ENDERECO_DA_BASE}
            icone={BookOpen}
            rotulo="Base de conhecimento"
            atual={secao === "base"}
            referencia={secao === "base" ? ativa : undefined}
          />
          <Item
            para={ENDERECO_DOS_INDICADORES}
            icone={ChartColumn}
            rotulo="Indicadores"
            atual={secao === "indicadores"}
            referencia={secao === "indicadores" ? ativa : undefined}
          />
        </span>
      </div>

      {/* O rodapé do menu. "Sair" aparece nas duas larguras, porque sair é
          ação de quem está dentro e o painel é usado no celular; o atalho para
          o formulário público continua só no computador, onde ele cabe sem
          disputar espaço com as visões na barra que rola. Na demonstração os
          dois somem: não há sessão para largar nem formulário para onde ir. */}
      <span className="ml-1 flex flex-none items-center gap-1 border-l border-border pl-1.5 menu:mt-auto menu:ml-0 menu:w-full menu:flex-col menu:items-stretch menu:gap-0.5 menu:border-t menu:border-l-0 menu:pt-2.5 menu:pl-0">
        {usuario ? (
          <span className="hidden min-w-0 items-center gap-2.5 px-2.5 pb-1.5 menu:flex">
            <Avatar nome={usuario} />
            <span className="truncate text-[13px] text-muted-foreground">
              {usuario}
            </span>
          </span>
        ) : null}
        {demonstracao ? null : (
          <>
            <a
              href="/"
              target="_blank"
              rel="noreferrer"
              className="hidden h-[38px] w-full items-center gap-2.5 rounded-[9px] px-2.5 font-medium text-muted-foreground outline-none hover:bg-border/60 hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 menu:flex"
            >
              <ExternalLink aria-hidden="true" className="size-4" />
              Formulário público
            </a>
            {/* A saída que não deu certo. O aviso fica colado no botão, que
                continua sendo a tentativa seguinte: dizer "não foi possível
                sair" e esconder o "Sair" deixaria sem saída quem está preso
                dentro. No celular ele é estreito e quebra em linhas, porque o
                rodapé é uma faixa ao lado do botão, e não uma coluna. */}
            {falhaAoSair ? (
              <p
                role="alert"
                id={avisoDaSaida}
                data-testid="falha-ao-sair"
                className="max-w-[124px] flex-none text-[12px] leading-tight text-destructive menu:max-w-none menu:px-2.5 menu:pb-1.5 menu:text-[13px] menu:leading-relaxed"
              >
                {FALHA_AO_SAIR}
              </p>
            ) : null}
            <button
              type="button"
              onClick={() => void sair()}
              disabled={saindo}
              // Depois da falha o botão é a tentativa seguinte, e o aviso é a
              // descrição dele: quem usa leitor de tela ouve o motivo junto com o
              // "Sair", em vez de ter de procurar o texto ao lado.
              aria-describedby={falhaAoSair ? avisoDaSaida : undefined}
              className="flex h-10 flex-none items-center gap-2.5 rounded-[9px] px-2.5 font-medium whitespace-nowrap text-muted-foreground outline-none hover:bg-border/60 hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:opacity-50 menu:h-[38px] menu:w-full"
            >
              <LogOut aria-hidden="true" className="hidden size-4 menu:block" />
              {saindo ? "Saindo…" : "Sair"}
            </button>
          </>
        )}
      </span>
    </nav>
  )
}
