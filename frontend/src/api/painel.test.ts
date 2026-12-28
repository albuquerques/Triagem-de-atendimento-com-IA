import { describe, expect, it } from "vitest"

import {
  FILTROS_PADRAO,
  TODOS,
  consultaDaApi,
  filtrarPorBusca,
  filtrosDaUrl,
  recorteDaVisao,
  temRecorte,
  tituloDoTicket,
  urlDosFiltros,
  type Filtros,
  type TicketDaLista,
} from "./painel"

const COMBINADO: Filtros = {
  visao: "resolvidos",
  categoria: "financeiro",
  prioridade: "alta",
  q: "cobrança",
}

function ticket(mudancas: Partial<TicketDaLista> = {}): TicketDaLista {
  return {
    id: 1,
    nome: "Ana Souza",
    status: "classificado",
    criado_em: "2026-12-01T12:00:00Z",
    resolvido_em: null,
    categoria: "financeiro",
    prioridade: "alta",
    assunto: "Cobrança em duplicidade",
    resumo: "Cobraram a mensalidade duas vezes hoje.",
    canal: "formulario",
    aguardando_resposta: false,
    ...mudancas,
  }
}

describe("visão, filtros e busca na URL", () => {
  it("usa Abertos e nenhum recorte quando a URL vem vazia", () => {
    expect(filtrosDaUrl(new URLSearchParams())).toEqual(FILTROS_PADRAO)
  })

  it("lê a visão, os filtros e a busca", () => {
    const parametros = new URLSearchParams(
      "visao=resolvidos&categoria=financeiro&prioridade=alta&q=cobrança"
    )

    expect(filtrosDaUrl(parametros)).toEqual(COMBINADO)
  })

  it("ignora um valor desconhecido em vez de quebrar a tela", () => {
    const parametros = new URLSearchParams(
      "visao=arquivados&categoria=suporte&prioridade=urgente"
    )

    expect(filtrosDaUrl(parametros)).toEqual(FILTROS_PADRAO)
  })

  it("deixa fora da URL o que está no padrão", () => {
    expect(urlDosFiltros(FILTROS_PADRAO).toString()).toBe("")
    expect(
      urlDosFiltros({ ...FILTROS_PADRAO, prioridade: "alta" }).toString()
    ).toBe("prioridade=alta")
  })

  it("não guarda uma busca que só tem espaço", () => {
    expect(urlDosFiltros({ ...FILTROS_PADRAO, q: "   " }).toString()).toBe("")
  })

  it("vai e volta sem perder o recorte", () => {
    expect(filtrosDaUrl(urlDosFiltros(COMBINADO))).toEqual(COMBINADO)
  })

  it("reconhece quando há filtro ou busca além do padrão", () => {
    expect(temRecorte(FILTROS_PADRAO)).toBe(false)
    expect(temRecorte({ ...FILTROS_PADRAO, prioridade: "alta" })).toBe(true)
    expect(temRecorte({ ...FILTROS_PADRAO, q: "ana" })).toBe(true)
    // Trocar de visão não é recorte: é outra lista, e o "Limpar" não se aplica.
    expect(temRecorte({ ...FILTROS_PADRAO, visao: "resolvidos" })).toBe(false)
  })
})

describe("recorte de cada visão", () => {
  it("Abertos são os tickets sem data de resolução", () => {
    expect(recorteDaVisao("abertos")).toEqual({ resolucao: "abertos" })
  })

  it("Revisão manual é um recorte de abertos, não outra resolução", () => {
    expect(recorteDaVisao("revisao_manual")).toEqual({
      resolucao: "abertos",
      status: "revisao_manual",
    })
  })

  it("Resolvidos são os que têm data", () => {
    expect(recorteDaVisao("resolvidos")).toEqual({ resolucao: "resolvidos" })
  })
})

describe("consulta enviada à API", () => {
  it("sempre leva a resolução, inclusive no padrão", () => {
    expect(consultaDaApi(FILTROS_PADRAO)).toBe("resolucao=abertos")
  })

  it("leva o status só na visão de revisão manual", () => {
    expect(consultaDaApi({ ...FILTROS_PADRAO, visao: "revisao_manual" })).toBe(
      "resolucao=abertos&status=revisao_manual"
    )
  })

  it("leva os filtros com recorte", () => {
    expect(consultaDaApi(COMBINADO)).toBe(
      "resolucao=resolvidos&categoria=financeiro&prioridade=alta"
    )
  })

  it("omite o filtro em todos", () => {
    expect(
      consultaDaApi({ ...COMBINADO, categoria: TODOS, prioridade: TODOS })
    ).toBe("resolucao=resolvidos")
  })

  it("não leva a busca: ela acontece sobre a lista já carregada", () => {
    expect(consultaDaApi({ ...FILTROS_PADRAO, q: "cobrança" })).toBe(
      "resolucao=abertos"
    )
  })
})

describe("busca sobre a lista carregada", () => {
  const lista = [
    ticket({ id: 1, nome: "Ana Souza", assunto: "Cobrança em duplicidade" }),
    ticket({
      id: 2,
      nome: "Júlia Prado",
      assunto: null,
      resumo: "O site não abre.",
    }),
    ticket({ id: 3, nome: "Bruno Lima", assunto: "Código de acesso" }),
  ]

  it("sem texto, devolve a lista inteira", () => {
    expect(filtrarPorBusca(lista, "")).toHaveLength(3)
    expect(filtrarPorBusca(lista, "   ")).toHaveLength(3)
  })

  it("acha pelo assunto", () => {
    expect(filtrarPorBusca(lista, "duplicidade").map((t) => t.id)).toEqual([1])
  })

  it("acha pelo resumo de quem ainda não tem assunto", () => {
    expect(filtrarPorBusca(lista, "site não abre").map((t) => t.id)).toEqual([
      2,
    ])
  })

  it("acha pelo nome do cliente", () => {
    expect(filtrarPorBusca(lista, "bruno").map((t) => t.id)).toEqual([3])
  })

  it("não depende de caixa nem de acento", () => {
    expect(filtrarPorBusca(lista, "JULIA").map((t) => t.id)).toEqual([2])
    expect(filtrarPorBusca(lista, "cobranca").map((t) => t.id)).toEqual([1])
  })

  it("devolve vazio quando nada casa", () => {
    expect(filtrarPorBusca(lista, "cancelamento")).toEqual([])
  })
})

describe("título do ticket", () => {
  it("é o assunto quando há classificação", () => {
    expect(tituloDoTicket(ticket())).toBe("Cobrança em duplicidade")
  })

  it("é o começo da mensagem enquanto não há", () => {
    expect(tituloDoTicket(ticket({ assunto: null }))).toBe(
      "Cobraram a mensalidade duas vezes hoje."
    )
  })
})
