/** Tela 2 do guia visual: painel de tickets com filtros.
 *
 * Os filtros ficam na URL, então o recorte pode ser compartilhado e a volta do
 * detalhe traz a mesma lista. Enquanto houver ticket pendente na tela, a lista
 * se atualiza sozinha a cada dez segundos, sem esqueleto e sem mexer nos
 * filtros, para a leitura não piscar a cada ciclo.
 */

import { useCallback, useEffect, useState } from "react"
import { Link, useSearchParams } from "react-router"

import {
  FILTROS_PADRAO,
  filtrosDaUrl,
  listarTickets,
  temFiltroAlemDoPadrao,
  urlDosFiltros,
  type Filtros,
  type TicketDaLista,
} from "@/api/painel"
import { FiltrosDoPainel } from "@/componentes/filtros-do-painel"
import {
  SeloDePrioridade,
  SeloDeStatus,
  TextoDeCategoria,
} from "@/componentes/selos"
import { Topo } from "@/componentes/topo"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { formatarChegada } from "@/lib/datas"

export const INTERVALO_DE_ATUALIZACAO = 10_000

const FALHA_NA_LISTA =
  "Não foi possível carregar os tickets agora. Verifique a conexão com a API."

const COLUNAS = [
  "Prioridade",
  "Assunto",
  "Cliente",
  "Categoria",
  "Status",
  "Chegada",
] as const

function tituloDoTicket(ticket: TicketDaLista): string {
  return ticket.assunto ?? ticket.resumo
}

/** O link do assunto carrega os filtros, para o detalhe poder voltar ao mesmo
 * recorte do painel.
 *
 * O assunto fica na cor normal do texto, e não no azul dos links: com uma coluna
 * inteira de assuntos, o azul repetido disputa a atenção com a prioridade, que é
 * o que o guia visual manda destacar. O sublinhado ao passar o mouse e o anel de
 * foco continuam mostrando que é um link.
 */
function LinkDoTicket({
  ticket,
  busca,
  className = "",
}: {
  ticket: TicketDaLista
  busca: string
  className?: string
}) {
  return (
    <Link
      to={{ pathname: `/painel/${ticket.id}`, search: busca }}
      className={`rounded-sm font-medium text-foreground outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50 ${className}`}
    >
      {tituloDoTicket(ticket)}
    </Link>
  )
}

function Carregando() {
  return (
    <div
      aria-busy="true"
      aria-live="polite"
      className="grid gap-2"
      data-testid="esqueleto-do-painel"
    >
      <span className="sr-only">Carregando os tickets.</span>
      {Array.from({ length: 5 }, (_, posicao) => (
        <Skeleton
          key={posicao}
          className="h-12 w-full motion-reduce:animate-none"
        />
      ))}
    </div>
  )
}

function Vazio({
  comFiltro,
  aoLimpar,
}: {
  comFiltro: boolean
  aoLimpar: () => void
}) {
  return (
    <div className="grid justify-items-start gap-3 rounded-lg border border-border p-8">
      <p className="text-base font-semibold">Nenhum ticket neste recorte</p>
      <p className="text-sm text-muted-foreground">
        {comFiltro
          ? "Nenhum ticket atende a todos os filtros escolhidos. Limpe os filtros para ver os tickets abertos."
          : "Os tickets aparecem aqui assim que alguém envia uma mensagem pelo formulário público."}
      </p>
      {comFiltro ? (
        <Button type="button" size="lg" variant="outline" onClick={aoLimpar}>
          Limpar filtros
        </Button>
      ) : null}
    </div>
  )
}

function Falha({ aoTentar }: { aoTentar: () => void }) {
  return (
    <div
      role="alert"
      className="grid justify-items-start gap-3 rounded-lg border border-border p-8"
    >
      <p className="text-base font-semibold">Não foi possível carregar</p>
      <p className="text-sm text-muted-foreground">{FALHA_NA_LISTA}</p>
      <Button type="button" size="lg" variant="outline" onClick={aoTentar}>
        Tentar novamente
      </Button>
    </div>
  )
}

function TabelaDeTickets({
  tickets,
  busca,
}: {
  tickets: TicketDaLista[]
  busca: string
}) {
  return (
    <>
      {/* No computador, a tabela inteira. */}
      <div className="hidden rounded-lg border border-border md:block">
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              {COLUNAS.map((coluna) => (
                <TableHead key={coluna}>{coluna}</TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {tickets.map((ticket) => (
              <TableRow key={ticket.id} className="h-12">
                <TableCell>
                  <SeloDePrioridade prioridade={ticket.prioridade} />
                </TableCell>
                {/* O assunto pode ser longo: a célula corta em uma linha. */}
                <TableCell className="max-w-xs truncate">
                  <LinkDoTicket ticket={ticket} busca={busca} />
                </TableCell>
                <TableCell className="max-w-40 truncate">
                  {ticket.nome}
                </TableCell>
                <TableCell>
                  <TextoDeCategoria categoria={ticket.categoria} />
                </TableCell>
                <TableCell>
                  <SeloDeStatus status={ticket.status} />
                </TableCell>
                <TableCell className="text-muted-foreground">
                  {formatarChegada(ticket.criado_em)}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>

      {/* No celular, cada ticket vira um bloco. */}
      <ul className="grid gap-2 md:hidden">
        {tickets.map((ticket) => (
          <li
            key={ticket.id}
            className="grid gap-2 rounded-lg border border-border p-4"
          >
            <div className="flex items-center justify-between gap-2">
              <SeloDePrioridade prioridade={ticket.prioridade} />
              <SeloDeStatus status={ticket.status} />
            </div>
            {/* O resumo que substitui o assunto fica em uma linha, como o
                guia visual pede; um assunto longo pode usar duas. */}
            <LinkDoTicket
              ticket={ticket}
              busca={busca}
              className={
                ticket.assunto === null
                  ? "block truncate"
                  : "line-clamp-2 block"
              }
            />
            <p className="text-sm text-muted-foreground">{ticket.nome}</p>
          </li>
        ))}
      </ul>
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
function useTickets(filtros: Filtros) {
  const [resultado, setResultado] = useState<Resultado | null>(null)
  const [tentativa, setTentativa] = useState(0)

  // A consulta é a identidade do recorte; a tentativa faz "Tentar novamente"
  // valer como uma busca nova mesmo sem nenhum filtro ter mudado.
  const consulta = urlDosFiltros(filtros).toString()
  const chave = `${tentativa}|${consulta}`

  // O recorte vem da consulta, que é o que o efeito observa. Assim o efeito não
  // depende do objeto de filtros, que é novo a cada renderização.
  const recorteDaConsulta = useCallback(
    () => filtrosDaUrl(new URLSearchParams(consulta)),
    [consulta]
  )

  useEffect(() => {
    const controle = new AbortController()
    // A resposta de um recorte abandonado não pode chegar ao estado. O abort
    // corta a busca, e a marca cobre o caso de a resposta já ter chegado
    // quando a troca aconteceu.
    let abandonado = false

    listarTickets(recorteDaConsulta(), controle.signal)
      .then((tickets) => {
        if (!abandonado) setResultado({ chave, tickets, erro: false })
      })
      .catch(() => {
        if (abandonado || controle.signal.aborted) return
        setResultado({ chave, tickets: null, erro: true })
      })

    return () => {
      abandonado = true
      controle.abort()
    }
  }, [chave, recorteDaConsulta])

  const doRecorte = resultado?.chave === chave ? resultado : null
  const tickets = doRecorte?.tickets ?? null
  const temPendente = (tickets ?? []).some(
    (ticket) => ticket.status === "pendente"
  )

  // A atualização automática vive dentro do efeito para que a busca em voo
  // pertença ao ciclo que a começou: ao trocar de filtro ou sair da tela, ela é
  // cancelada junto. Sem isso, a resposta atrasada do recorte anterior gravaria
  // a chave antiga e deixaria a tela no esqueleto, sem nova busca.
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

      listarTickets(recorteDaConsulta(), controle.signal)
        .then((tickets) => {
          if (!abandonado) setResultado({ chave, tickets, erro: false })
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
  }, [temPendente, chave, recorteDaConsulta])

  return {
    tickets,
    erro: doRecorte?.erro ?? false,
    carregando: doRecorte === null,
    tentar: () => setTentativa((anterior) => anterior + 1),
  }
}

export function Painel() {
  const [parametros, definirParametros] = useSearchParams()
  const filtros = filtrosDaUrl(parametros)
  const busca = urlDosFiltros(filtros).toString()
  const { tickets, erro, carregando, tentar } = useTickets(filtros)

  function mudar(mudanca: Partial<Filtros>) {
    definirParametros(urlDosFiltros({ ...filtros, ...mudanca }))
  }

  function limpar() {
    definirParametros(urlDosFiltros(FILTROS_PADRAO))
  }

  return (
    <>
      <Topo />
      <main className="mx-auto w-full max-w-6xl px-4 py-8">
        <h1 className="text-2xl font-semibold">Painel de tickets</h1>

        <div className="mt-6 grid gap-6">
          <FiltrosDoPainel
            filtros={filtros}
            aoMudar={mudar}
            aoLimpar={limpar}
          />

          {erro ? (
            <Falha aoTentar={tentar} />
          ) : carregando && tickets === null ? (
            <Carregando />
          ) : tickets !== null && tickets.length === 0 ? (
            <Vazio
              comFiltro={temFiltroAlemDoPadrao(filtros)}
              aoLimpar={limpar}
            />
          ) : tickets !== null ? (
            <TabelaDeTickets tickets={tickets} busca={busca} />
          ) : null}
        </div>
      </main>
    </>
  )
}
