/** Painel de tickets: a visão escolhida no menu, com busca e filtros.
 *
 * Visão, filtros e busca ficam na URL, então o recorte pode ser compartilhado e
 * a volta do detalhe traz a mesma lista. Enquanto houver ticket pendente na
 * tela, a lista se atualiza sozinha a cada dez segundos, sem esqueleto e sem
 * mexer no que está escrito na busca.
 *
 * No computador a lista é uma tabela com cabeçalho fixo; abaixo de 820px vira
 * uma lista de blocos, porque seis colunas não cabem na largura de um celular.
 */

import { useCallback, useEffect, useState } from "react"
import { Link, useNavigate, useSearchParams } from "react-router"

import {
  FILTROS_PADRAO,
  ROTULOS_DE_CATEGORIA,
  ROTULOS_DE_VISAO,
  filtrarPorBusca,
  filtrosDaUrl,
  listarTickets,
  temRecorte,
  tituloDoTicket,
  urlDosFiltros,
  type Filtros,
  type TicketDaLista,
} from "@/api/painel"
import { Avatar } from "@/componentes/avatar"
import { IconeDoCanal, MarcaDeEspera } from "@/componentes/canal"
import { FiltrosDaLista } from "@/componentes/filtros-da-lista"
import { Moldura, useContagens } from "@/componentes/moldura"
import { SEM_VALOR, TextoDePrioridade } from "@/componentes/prioridade"
import {
  SeloDeStatus,
  TextoDeStatus,
  estadoDoTicket,
} from "@/componentes/status"
import { Skeleton } from "@/components/ui/skeleton"
import { chegadaCompleta, formatarChegada } from "@/lib/datas"

export const INTERVALO_DE_ATUALIZACAO = 10_000

const FALHA_NA_LISTA =
  "Não foi possível carregar os tickets agora. Verifique a conexão com a API."

const COLUNAS = [
  { rotulo: "Prioridade", largura: "112px" },
  { rotulo: "Assunto", largura: undefined },
  // 196px em vez dos 176px da prévia: o ícone do canal entra antes do avatar e
  // sem esses 20px um nome como "Rafael Antunes" passaria a ser cortado.
  { rotulo: "Cliente", largura: "196px" },
  { rotulo: "Categoria", largura: "150px" },
  { rotulo: "Status", largura: "154px" },
  // A prévia reserva 96px, mas os dados dela são todos de hoje e só mostram a
  // hora. Uma data como "21 de dez" não cabe nesses 96px, então a coluna ganha
  // o bastante para o texto aparecer inteiro.
  { rotulo: "Chegada", largura: "112px" },
] as const

const CELULA = "h-13 border-b border-line px-3"

/** O endereço do detalhe carrega o recorte, para a volta cair na mesma lista. */
function enderecoDoTicket(ticket: TicketDaLista, busca: string): string {
  return busca ? `/painel/${ticket.id}?${busca}` : `/painel/${ticket.id}`
}

function Chegada({ iso }: { iso: string }) {
  return (
    <time dateTime={iso} title={chegadaCompleta(iso)}>
      {formatarChegada(iso)}
    </time>
  )
}

function Carregando() {
  return (
    <div
      aria-busy="true"
      aria-live="polite"
      className="grid gap-px p-4 menu:p-0"
      data-testid="esqueleto-do-painel"
    >
      <span className="sr-only">Carregando os tickets.</span>
      {Array.from({ length: 8 }, (_, posicao) => (
        <Skeleton
          key={posicao}
          className="h-13 w-full rounded-none motion-reduce:animate-none"
        />
      ))}
    </div>
  )
}

function Vazio({
  comRecorte,
  aoLimpar,
}: {
  comRecorte: boolean
  aoLimpar: () => void
}) {
  return (
    <div className="px-6 py-16 text-center text-muted-foreground">
      <strong className="mb-1 block text-base font-[650] text-foreground">
        Nenhum ticket aqui
      </strong>
      {comRecorte ? (
        <>
          <p>Mude os filtros ou limpe a busca para ver outros tickets.</p>
          <button
            type="button"
            onClick={aoLimpar}
            className="mt-4 h-9 rounded-[9px] border border-border px-3 font-[550] text-foreground outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            Limpar
          </button>
        </>
      ) : (
        <p>
          Os tickets aparecem aqui assim que alguém escreve pelo formulário
          público ou pelo Telegram.
        </p>
      )}
    </div>
  )
}

function Falha({ aoTentar }: { aoTentar: () => void }) {
  return (
    <div role="alert" className="px-6 py-16 text-center text-muted-foreground">
      <strong className="mb-1 block text-base font-[650] text-foreground">
        Não foi possível carregar
      </strong>
      <p>{FALHA_NA_LISTA}</p>
      <button
        type="button"
        onClick={aoTentar}
        className="mt-4 h-9 rounded-[9px] border border-border px-3 font-[550] text-foreground outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        Tentar novamente
      </button>
    </div>
  )
}

/** Uma linha da tabela. A linha inteira abre o ticket, e o assunto continua um
 * link de verdade: quem usa teclado chega nele pela tabulação e quem usa o
 * mouse clica em qualquer lugar. */
function LinhaDoTicket({
  ticket,
  busca,
  aoAbrir,
}: {
  ticket: TicketDaLista
  busca: string
  aoAbrir: (ticket: TicketDaLista) => void
}) {
  const alta = ticket.prioridade === "alta"

  return (
    // A divisória vai em cada célula: a tabela usa `border-separate`, e nesse
    // modo a borda posta na linha não é desenhada.
    <tr
      onClick={() => aoAbrir(ticket)}
      className="cursor-pointer hover:bg-muted"
    >
      <td
        className={`${CELULA} truncate pl-6 ${alta ? "shadow-[inset_3px_0_var(--high)]" : ""}`}
      >
        <TextoDePrioridade prioridade={ticket.prioridade} />
      </td>
      <td className={`${CELULA} overflow-hidden`}>
        <span className="flex min-w-0 items-center gap-2">
          <Link
            to={enderecoDoTicket(ticket, busca)}
            onClick={(evento) => evento.stopPropagation()}
            className={`truncate rounded-sm outline-none hover:underline hover:underline-offset-[3px] focus-visible:ring-3 focus-visible:ring-ring/50 ${
              ticket.assunto === null ? "text-muted-foreground" : "font-[550]"
            }`}
          >
            {tituloDoTicket(ticket)}
          </Link>
          {/* A marca fica ao lado do assunto: é onde o olho já está ao
              procurar o que falta responder. */}
          {ticket.aguardando_resposta ? <MarcaDeEspera compacta /> : null}
        </span>
      </td>
      <td className={CELULA}>
        <span className="flex min-w-0 items-center gap-2">
          <IconeDoCanal canal={ticket.canal} />
          <Avatar nome={ticket.nome} />
          <span className="truncate">{ticket.nome}</span>
        </span>
      </td>
      <td className={`${CELULA} truncate`}>
        {ticket.categoria ? (
          ROTULOS_DE_CATEGORIA[ticket.categoria]
        ) : (
          <span className="text-muted-foreground">{SEM_VALOR}</span>
        )}
      </td>
      <td className={`${CELULA} truncate`}>
        <SeloDeStatus estado={estadoDoTicket(ticket)} />
      </td>
      <td
        className={`${CELULA} truncate pr-6 text-right text-muted-foreground tabular-nums`}
      >
        <Chegada iso={ticket.criado_em} />
      </td>
    </tr>
  )
}

/** Um bloco da lista do celular, com os mesmos dados em duas linhas. */
export function BlocoDoTicket({
  ticket,
  busca,
  ativo = false,
}: {
  ticket: TicketDaLista
  busca: string
  ativo?: boolean
}) {
  return (
    <Link
      to={enderecoDoTicket(ticket, busca)}
      aria-current={ativo ? "true" : undefined}
      className={`grid grid-cols-[32px_minmax(0,1fr)] gap-[11px] border-b border-line px-4 py-3 outline-none focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset ${
        ativo ? "bg-primary-soft" : "hover:bg-muted"
      }`}
    >
      <Avatar nome={ticket.nome} className="size-8 text-xs" />
      <span className="min-w-0">
        <span className="flex items-center justify-between gap-2 font-[550]">
          <span className="flex min-w-0 items-center gap-1.5">
            <IconeDoCanal canal={ticket.canal} />
            <span className="truncate">{ticket.nome}</span>
          </span>
          <span className="flex-none text-xs font-normal text-muted-foreground">
            <Chegada iso={ticket.criado_em} />
          </span>
        </span>
        <span className="mt-px block truncate text-[13px] text-muted-foreground">
          {tituloDoTicket(ticket)}
        </span>
        <span className="mt-1.5 flex flex-wrap items-center gap-2">
          {ticket.prioridade ? (
            <TextoDePrioridade
              prioridade={ticket.prioridade}
              className="text-xs"
            />
          ) : (
            <TextoDeStatus estado={estadoDoTicket(ticket)} />
          )}
          {ticket.aguardando_resposta ? <MarcaDeEspera /> : null}
        </span>
      </span>
    </Link>
  )
}

function ListaDeTickets({
  tickets,
  busca,
  aoAbrir,
}: {
  tickets: TicketDaLista[]
  busca: string
  aoAbrir: (ticket: TicketDaLista) => void
}) {
  return (
    <>
      {/* No computador, a tabela inteira, com o cabeçalho fixo ao rolar. */}
      <table className="hidden w-full table-fixed border-separate border-spacing-0 menu:table">
        <colgroup>
          {COLUNAS.map((coluna) => (
            <col key={coluna.rotulo} style={{ width: coluna.largura }} />
          ))}
        </colgroup>
        <thead>
          <tr>
            {COLUNAS.map((coluna, posicao) => (
              <th
                key={coluna.rotulo}
                className={`sticky top-0 z-10 h-9 border-b border-line bg-muted px-3 text-left text-xs font-medium text-muted-foreground ${
                  posicao === 0 ? "pl-6" : ""
                } ${posicao === COLUNAS.length - 1 ? "pr-6 text-right" : ""}`}
              >
                {coluna.rotulo}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {tickets.map((ticket) => (
            <LinhaDoTicket
              key={ticket.id}
              ticket={ticket}
              busca={busca}
              aoAbrir={aoAbrir}
            />
          ))}
        </tbody>
      </table>

      {/* No celular, cada ticket vira um bloco. */}
      <div className="menu:hidden">
        {tickets.map((ticket) => (
          <BlocoDoTicket key={ticket.id} ticket={ticket} busca={busca} />
        ))}
      </div>
    </>
  )
}

type Resultado = {
  /** Recorte e tentativa a que estes dados pertencem. */
  chave: string
  tickets: TicketDaLista[] | null
  erro: boolean
}

/** Busca a lista do recorte atual e a mantém atualizada.
 *
 * O nome começa com `use` porque o React exige esse prefixo para reconhecer um
 * hook, apesar do resto do código estar em português.
 *
 * O carregamento é deduzido da chave guardada com os dados, em vez de virar um
 * estado próprio: enquanto o resultado na mão for de outro recorte, a tela está
 * carregando. A atualização automática reaproveita a mesma chave, então troca os
 * dados sem fazer o esqueleto voltar.
 */
export function useTickets(filtros: Filtros) {
  const [resultado, setResultado] = useState<Resultado | null>(null)
  const [tentativa, setTentativa] = useState(0)
  // `recarga` força uma busca sem trocar a chave, então a lista na tela
  // continua visível até a nova chegar. `carregamentos` conta toda chegada de
  // dados, e é o que faz o menu renovar as contagens junto com a lista.
  const [recarga, setRecarga] = useState(0)
  const [carregamentos, setCarregamentos] = useState(0)

  // A busca não entra na chave: ela é aplicada sobre a lista já carregada, e
  // incluí-la faria cada letra digitada refazer a consulta.
  const consulta = consultaDoRecorte(filtros)
  const chave = `${tentativa}|${consulta}`

  const recorte = useCallback(
    () => filtrosDaUrl(new URLSearchParams(consulta)),
    [consulta]
  )

  useEffect(() => {
    const controle = new AbortController()
    // A resposta de um recorte abandonado não pode chegar ao estado. O abort
    // corta a busca, e a marca cobre o caso de a resposta já ter chegado
    // quando a troca aconteceu.
    let abandonado = false

    listarTickets(recorte(), controle.signal)
      .then((tickets) => {
        if (abandonado) return
        setResultado({ chave, tickets, erro: false })
        setCarregamentos((anterior) => anterior + 1)
      })
      .catch(() => {
        if (abandonado || controle.signal.aborted) return
        setResultado({ chave, tickets: null, erro: true })
      })

    return () => {
      abandonado = true
      controle.abort()
    }
  }, [chave, recorte, recarga])

  const doRecorte = resultado?.chave === chave ? resultado : null
  const tickets = doRecorte?.tickets ?? null
  const temPendente = (tickets ?? []).some(
    (ticket) => ticket.status === "pendente"
  )

  // A atualização automática vive dentro do efeito para que a busca em voo
  // pertença ao ciclo que a começou: ao trocar de recorte ou sair da tela, ela
  // é cancelada junto. Sem isso, a resposta atrasada do recorte anterior
  // gravaria a chave antiga e deixaria a tela no esqueleto, sem nova busca.
  useEffect(() => {
    if (!temPendente) return

    const controle = new AbortController()
    let abandonado = false
    let emAndamento = false

    const ciclo = setInterval(() => {
      // Uma busca por vez: enquanto a resposta não chega, o ciclo seguinte não
      // começa outra, que poderia responder fora de ordem.
      if (emAndamento) return
      emAndamento = true

      listarTickets(recorte(), controle.signal)
        .then((tickets) => {
          if (abandonado) return
          setResultado({ chave, tickets, erro: false })
          setCarregamentos((anterior) => anterior + 1)
        })
        .catch(() => {
          // Mantém a lista na tela; o próximo ciclo tenta de novo.
        })
        .finally(() => {
          emAndamento = false
        })
    }, INTERVALO_DE_ATUALIZACAO)

    return () => {
      abandonado = true
      clearInterval(ciclo)
      controle.abort()
    }
  }, [temPendente, chave, recorte])

  return {
    tickets,
    erro: doRecorte?.erro ?? false,
    carregando: doRecorte === null,
    carregamentos,
    /** Busca de novo o mesmo recorte, mantendo a lista na tela enquanto isso. */
    recarregar: () => setRecarga((anterior) => anterior + 1),
    /** Recomeça depois de uma falha: a tela volta ao esqueleto. */
    tentar: () => setTentativa((anterior) => anterior + 1),
  }
}

/** O que identifica o recorte buscado na API: visão e filtros, sem a busca. */
function consultaDoRecorte(filtros: Filtros): string {
  return urlDosFiltros({ ...filtros, q: "" }).toString()
}

export function Painel() {
  const [parametros, definirParametros] = useSearchParams()
  const navegar = useNavigate()
  const filtros = filtrosDaUrl(parametros)
  const busca = urlDosFiltros(filtros).toString()
  const { tickets, erro, carregando, carregamentos, tentar } =
    useTickets(filtros)
  // O menu reflete a lista: cada chegada de dados renova as contagens, mesmo
  // quando o total não muda — um pendente que vira revisão manual troca os
  // números do menu sem tirar nem pôr ninguém na lista.
  const contagens = useContagens(carregamentos)

  const visiveis = tickets === null ? null : filtrarPorBusca(tickets, filtros.q)
  const comAltaPrioridade = (visiveis ?? []).filter(
    (ticket) => ticket.prioridade === "alta"
  ).length

  function mudar(mudanca: Partial<Filtros>) {
    definirParametros(urlDosFiltros({ ...filtros, ...mudanca }), {
      replace: true,
    })
  }

  function limpar() {
    definirParametros(
      urlDosFiltros({ ...FILTROS_PADRAO, visao: filtros.visao })
    )
  }

  return (
    <Moldura filtros={filtros} contagens={contagens}>
      <div className="px-4 pt-5 pb-3.5 menu:px-6 menu:pt-[22px] menu:pb-4">
        <h1 className="text-[22px] leading-tight font-[650] tracking-[-0.02em]">
          {ROTULOS_DE_VISAO[filtros.visao]}
        </h1>
        <p className="mt-1 text-muted-foreground">
          {visiveis === null
            ? "Carregando…"
            : `${visiveis.length} ${visiveis.length === 1 ? "ticket" : "tickets"}${
                comAltaPrioridade
                  ? `, ${comAltaPrioridade} com prioridade alta`
                  : ""
              }`}
        </p>
      </div>

      <FiltrosDaLista filtros={filtros} aoMudar={mudar} aoLimpar={limpar} />

      <div className="flex-1 border-t border-line menu:overflow-auto">
        {erro ? (
          <Falha aoTentar={tentar} />
        ) : carregando && visiveis === null ? (
          <Carregando />
        ) : visiveis !== null && visiveis.length === 0 ? (
          <Vazio comRecorte={temRecorte(filtros)} aoLimpar={limpar} />
        ) : visiveis !== null ? (
          <ListaDeTickets
            tickets={visiveis}
            busca={busca}
            aoAbrir={(ticket) => navegar(enderecoDoTicket(ticket, busca))}
          />
        ) : null}
      </div>
    </Moldura>
  )
}
