import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter, Route, Routes, useLocation } from "react-router"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import type { Contagens, TicketDaLista } from "@/api/painel"

import { INTERVALO_DE_ATUALIZACAO, Painel } from "./painel"

const CONTAGENS: Contagens = { abertos: 3, revisao_manual: 1, resolvidos: 2 }

/** Endereços de contagem pedidos, zerados a cada teste. */
let contagensPedidas: string[] = []

function ticket(mudancas: Partial<TicketDaLista> = {}): TicketDaLista {
  return {
    id: 1,
    nome: "Ana Souza",
    status: "pendente",
    criado_em: "2026-12-01T12:00:00Z",
    resolvido_em: null,
    categoria: null,
    prioridade: null,
    assunto: null,
    resumo: "Minha fatura veio com valor errado.",
    canal: "formulario",
    aguardando_resposta: false,
    ...mudancas,
  }
}

/** Serve as listas na ordem em que forem pedidas e guarda os endereços de
 * lista; a última resposta vale para os pedidos seguintes. As contagens do
 * menu respondem à parte, como na API. */
function servir(...listas: TicketDaLista[][]) {
  const pedidos: string[] = []
  let posicao = 0

  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(async (entrada) => {
      const url = String(entrada)
      if (url.startsWith("/api/contagens")) {
        contagensPedidas.push(url)
        return Response.json(CONTAGENS)
      }

      pedidos.push(url)
      const lista = listas[Math.min(posicao, listas.length - 1)] ?? []
      posicao += 1
      return Response.json(lista)
    })
  )

  return pedidos
}

function falhar() {
  const chamadas = { total: 0 }

  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(async (entrada) => {
      if (String(entrada).startsWith("/api/contagens")) {
        return Response.json(CONTAGENS)
      }
      chamadas.total += 1
      return new Response(JSON.stringify({ detail: "Erro" }), { status: 500 })
    })
  )

  return chamadas
}

function Endereco() {
  const { search } = useLocation()
  return <output aria-label="endereço">{search}</output>
}

function abrir(caminho = "/painel") {
  return render(
    <MemoryRouter initialEntries={[caminho]}>
      <Routes>
        <Route
          path="/painel"
          element={
            <>
              <Painel />
              <Endereco />
            </>
          }
        />
        <Route path="/painel/:id" element={<h2>Detalhe aberto</h2>} />
      </Routes>
    </MemoryRouter>
  )
}

function endereco() {
  return screen.getByLabelText("endereço").textContent
}

async function aguardarLista() {
  await waitFor(() =>
    expect(screen.queryByTestId("esqueleto-do-painel")).not.toBeInTheDocument()
  )
}

function ultimoPedido(pedidos: string[]) {
  return pedidos[pedidos.length - 1]
}

/** Lê a tabela do computador, que é a que traz todas as colunas.
 *
 * O jsdom não aplica o CSS, então a tabela e os blocos do celular existem ao
 * mesmo tempo na árvore: consultar dentro da tabela evita o texto em dobro.
 */
function linhasDaTabela() {
  const [cabecalho, ...linhas] = screen.getAllByRole("row")
  return { cabecalho, linhas }
}

function tabela() {
  return within(screen.getByRole("table"))
}

beforeEach(() => {
  contagensPedidas = []
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

describe("menu do painel", () => {
  it("mostra as três visões com a contagem de cada uma", async () => {
    servir([])
    abrir()
    await aguardarLista()

    const menu = within(
      screen.getByRole("navigation", { name: "Seções do painel" })
    )
    // As contagens chegam em uma segunda viagem, depois dos rótulos.
    expect(await menu.findByText("3")).toBeInTheDocument()
    for (const [visao, quantos] of [
      [/^Abertos/, "3"],
      [/^Revisão manual/, "1"],
      [/^Resolvidos/, "2"],
    ] as const) {
      expect(menu.getByRole("link", { name: visao })).toHaveTextContent(quantos)
    }
  })

  it("marca a visão aberta", async () => {
    servir([])
    abrir("/painel?visao=resolvidos")
    await aguardarLista()

    expect(screen.getByRole("link", { name: /^Resolvidos/ })).toHaveAttribute(
      "aria-current",
      "page"
    )
  })

  it("mostra a base de conhecimento separada das filas de tickets", async () => {
    servir([])
    abrir()
    await aguardarLista()

    const link = screen.getByRole("link", { name: "Base de conhecimento" })
    expect(link).toHaveAttribute("href", "/painel/base")
    expect(link).not.toHaveAttribute("aria-current")
  })

  it("leva ao formulário público em outra aba", async () => {
    servir([])
    abrir()
    await aguardarLista()

    const link = screen.getByRole("link", { name: "Formulário público" })
    expect(link).toHaveAttribute("href", "/")
    expect(link).toHaveAttribute("target", "_blank")
  })
})

describe("painel de tickets", () => {
  it("pede só os abertos por padrão", async () => {
    const pedidos = servir([])
    abrir()
    await aguardarLista()

    expect(pedidos).toEqual(["/api/tickets?resolucao=abertos"])
    expect(
      screen.getByRole("heading", { name: "Abertos", level: 1 })
    ).toBeInTheDocument()
  })

  it("mostra o esqueleto enquanto a primeira lista não chega", () => {
    servir([])
    abrir()

    expect(screen.getByTestId("esqueleto-do-painel")).toBeInTheDocument()
  })

  it("conta os tickets e os de prioridade alta", async () => {
    servir([
      ticket({ id: 1, prioridade: "alta" }),
      ticket({ id: 2, prioridade: "baixa" }),
      ticket({ id: 3, prioridade: "alta" }),
    ])
    abrir()
    await aguardarLista()

    expect(
      screen.getByText("3 tickets, 2 com prioridade alta")
    ).toBeInTheDocument()
  })

  it("concorda o singular quando há um ticket só", async () => {
    servir([ticket()])
    abrir()
    await aguardarLista()

    expect(screen.getByText("1 ticket")).toBeInTheDocument()
  })

  it("mostra as colunas e os dados da classificação vigente", async () => {
    servir([
      ticket({
        id: 7,
        nome: "Bruno Lima",
        status: "classificado",
        categoria: "financeiro",
        prioridade: "alta",
        assunto: "Cobrança em duplicidade",
      }),
    ])
    abrir()
    await aguardarLista()

    const { cabecalho, linhas } = linhasDaTabela()
    expect(
      within(cabecalho)
        .getAllByRole("columnheader")
        .map((coluna) => coluna.textContent)
    ).toEqual([
      "Prioridade",
      "Assunto",
      "Cliente",
      "Categoria",
      "Status",
      "Chegada",
    ])

    const linha = within(linhas[0])
    expect(linha.getByText("Alta")).toBeInTheDocument()
    expect(linha.getByText("Financeiro")).toBeInTheDocument()
    expect(linha.getByText("Classificado")).toBeInTheDocument()
    expect(linha.getByText("Bruno Lima")).toBeInTheDocument()
  })

  it("mostra Resolvido no lugar do status de triagem", async () => {
    servir([
      ticket({
        status: "classificado",
        resolvido_em: "2026-12-02T09:00:00Z",
        assunto: "Já resolvido",
      }),
    ])
    abrir("/painel?visao=resolvidos")
    await aguardarLista()

    const { linhas } = linhasDaTabela()
    expect(within(linhas[0]).getByText("Resolvido")).toBeInTheDocument()
    expect(within(linhas[0]).queryByText("Classificado")).toBeNull()
  })

  it("mostra o começo da mensagem quando ainda não há assunto", async () => {
    servir([ticket({ resumo: "O site não abre desde ontem…" })])
    abrir()
    await aguardarLista()

    expect(
      screen.getAllByRole("link", { name: "O site não abre desde ontem…" })[0]
    ).toBeInTheDocument()
    expect(screen.getAllByText("—").length).toBeGreaterThan(0)
  })

  it("abre o detalhe pelo assunto, preservando o recorte", async () => {
    const usuario = userEvent.setup()
    servir([ticket({ id: 7, assunto: "Cobrança em duplicidade" })])
    abrir("/painel?prioridade=alta")
    await aguardarLista()

    const link = screen.getAllByRole("link", {
      name: "Cobrança em duplicidade",
    })[0]
    expect(link).toHaveAttribute("href", "/painel/7?prioridade=alta")

    await usuario.click(link)
    expect(
      screen.getByRole("heading", { name: "Detalhe aberto" })
    ).toBeInTheDocument()
  })

  it("abre o detalhe clicando em qualquer lugar da linha", async () => {
    const usuario = userEvent.setup()
    servir([ticket({ id: 7, nome: "Bruno Lima", assunto: "Cobrança" })])
    abrir()
    await aguardarLista()

    const { linhas } = linhasDaTabela()
    await usuario.click(within(linhas[0]).getByText("Bruno Lima"))

    expect(
      screen.getByRole("heading", { name: "Detalhe aberto" })
    ).toBeInTheDocument()
  })

  it("mostra os mais recentes primeiro, na ordem que a API devolve", async () => {
    servir([
      ticket({ id: 2, assunto: "Mais recente" }),
      ticket({ id: 1, assunto: "Mais antigo" }),
    ])
    abrir()
    await aguardarLista()

    const { linhas } = linhasDaTabela()
    expect(within(linhas[0]).getByRole("link")).toHaveTextContent(
      "Mais recente"
    )
    expect(within(linhas[1]).getByRole("link")).toHaveTextContent("Mais antigo")
  })
})

describe("canal e espera na lista", () => {
  it("mostra o canal de cada ticket", async () => {
    servir([
      ticket({ id: 1, nome: "Ana Souza", canal: "telegram" }),
      ticket({ id: 2, nome: "Bruno Lima", canal: "formulario" }),
    ])
    abrir()
    await aguardarLista()

    const { linhas } = linhasDaTabela()
    // O nome do canal acompanha o ícone, para a informação não depender do
    // desenho: é o que leitor de tela e `title` mostram.
    expect(within(linhas[0]).getByText("Telegram")).toBeInTheDocument()
    expect(within(linhas[1]).getByText("Formulário")).toBeInTheDocument()
  })

  it("destaca quem aguarda resposta", async () => {
    servir([
      ticket({
        id: 1,
        canal: "telegram",
        assunto: "Cobrança em duplicidade",
        aguardando_resposta: true,
      }),
      ticket({ id: 2, canal: "telegram", assunto: "Já respondido" }),
    ])
    abrir()
    await aguardarLista()

    const { linhas } = linhasDaTabela()
    expect(within(linhas[0]).getByText("Aguarda resposta")).toBeInTheDocument()
    expect(within(linhas[1]).queryByText("Aguarda resposta")).toBeNull()
  })
})

describe("visões, filtros e busca", () => {
  it("a visão de revisão manual recorta os abertos nesse status", async () => {
    const pedidos = servir([])
    abrir("/painel?visao=revisao_manual")
    await aguardarLista()

    expect(pedidos).toEqual([
      "/api/tickets?resolucao=abertos&status=revisao_manual",
    ])
    expect(
      screen.getByRole("heading", { name: "Revisão manual", level: 1 })
    ).toBeInTheDocument()
  })

  it("a visão de resolvidos recorta pela data de resolução", async () => {
    const pedidos = servir([])
    abrir("/painel?visao=resolvidos")
    await aguardarLista()

    expect(pedidos).toEqual(["/api/tickets?resolucao=resolvidos"])
  })

  it("filtra por prioridade e guarda na URL", async () => {
    const usuario = userEvent.setup()
    const pedidos = servir([])
    abrir()
    await aguardarLista()

    await usuario.selectOptions(screen.getByLabelText("Prioridade"), "alta")

    await waitFor(() =>
      expect(ultimoPedido(pedidos)).toBe(
        "/api/tickets?resolucao=abertos&prioridade=alta"
      )
    )
    expect(endereco()).toBe("?prioridade=alta")
  })

  it("combina prioridade e categoria", async () => {
    const usuario = userEvent.setup()
    const pedidos = servir([])
    abrir("/painel?visao=resolvidos")
    await aguardarLista()

    await usuario.selectOptions(
      screen.getByLabelText("Categoria"),
      "financeiro"
    )
    await usuario.selectOptions(screen.getByLabelText("Prioridade"), "alta")

    await waitFor(() =>
      expect(ultimoPedido(pedidos)).toBe(
        "/api/tickets?resolucao=resolvidos&categoria=financeiro&prioridade=alta"
      )
    )
    expect(endereco()).toBe(
      "?visao=resolvidos&prioridade=alta&categoria=financeiro"
    )
  })

  it("parte do recorte que veio na URL", async () => {
    const pedidos = servir([])
    abrir("/painel?visao=resolvidos&categoria=financeiro&prioridade=media")
    await aguardarLista()

    expect(pedidos).toEqual([
      "/api/tickets?resolucao=resolvidos&categoria=financeiro&prioridade=media",
    ])
    expect(screen.getByLabelText("Categoria")).toHaveValue("financeiro")
    expect(screen.getByLabelText("Prioridade")).toHaveValue("media")
  })

  it("busca sobre a lista carregada, sem pedir de novo à API", async () => {
    const usuario = userEvent.setup()
    const pedidos = servir([
      ticket({ id: 1, nome: "Ana Souza", assunto: "Cobrança em duplicidade" }),
      ticket({ id: 2, nome: "Bruno Lima", assunto: "Código de acesso" }),
    ])
    abrir()
    await aguardarLista()
    expect(linhasDaTabela().linhas).toHaveLength(2)

    await usuario.type(screen.getByLabelText("Buscar"), "bruno")

    await waitFor(() => expect(linhasDaTabela().linhas).toHaveLength(1))
    expect(tabela().getByText("Bruno Lima")).toBeInTheDocument()
    // Uma viagem só: digitar não refaz a consulta.
    expect(pedidos).toHaveLength(1)
    expect(endereco()).toBe("?q=bruno")
  })

  it("a busca não depende de acento nem de caixa", async () => {
    const usuario = userEvent.setup()
    servir([
      ticket({ id: 1, nome: "Júlia Prado", assunto: "Certificado" }),
      ticket({ id: 2, nome: "Bruno Lima", assunto: "Acesso" }),
    ])
    abrir()
    await aguardarLista()

    await usuario.type(screen.getByLabelText("Buscar"), "JULIA")

    await waitFor(() => expect(linhasDaTabela().linhas).toHaveLength(1))
  })

  it("oferece Limpar quando há recorte e o apaga", async () => {
    const usuario = userEvent.setup()
    servir([])
    abrir("/painel?categoria=financeiro&q=ana")
    await aguardarLista()

    await usuario.click(screen.getAllByRole("button", { name: "Limpar" })[0])

    await waitFor(() => expect(endereco()).toBe(""))
    expect(screen.getByLabelText("Categoria")).toHaveValue("todos")
  })

  it("não oferece Limpar sem recorte", async () => {
    servir([])
    abrir()
    await aguardarLista()

    expect(screen.queryByRole("button", { name: "Limpar" })).toBeNull()
  })

  it("limpar mantém a visão escolhida", async () => {
    const usuario = userEvent.setup()
    servir([])
    abrir("/painel?visao=resolvidos&prioridade=alta")
    await aguardarLista()

    await usuario.click(screen.getAllByRole("button", { name: "Limpar" })[0])

    await waitFor(() => expect(endereco()).toBe("?visao=resolvidos"))
  })

  it("trocar de visão zera o recorte anterior", async () => {
    servir([])
    abrir("/painel?prioridade=alta")
    await aguardarLista()

    expect(screen.getByRole("link", { name: /^Resolvidos/ })).toHaveAttribute(
      "href",
      "/painel?visao=resolvidos"
    )
  })
})

describe("estados da lista", () => {
  it("explica a lista vazia e oferece limpar quando há recorte", async () => {
    servir([])
    abrir("/painel?prioridade=alta")
    await aguardarLista()

    expect(screen.getByText("Nenhum ticket aqui")).toBeInTheDocument()
    expect(
      screen.getByText(
        "Mude os filtros ou limpe a busca para ver outros tickets."
      )
    ).toBeInTheDocument()
  })

  it("explica a lista vazia sem recorte apontando as entradas", async () => {
    servir([])
    abrir()
    await aguardarLista()

    expect(
      screen.getByText(/formulário\s+público ou pelo Telegram/)
    ).toBeInTheDocument()
  })

  it("a busca sem resultado também mostra o vazio", async () => {
    const usuario = userEvent.setup()
    servir([ticket({ assunto: "Cobrança" })])
    abrir()
    await aguardarLista()

    await usuario.type(screen.getByLabelText("Buscar"), "cancelamento")

    expect(await screen.findByText("Nenhum ticket aqui")).toBeInTheDocument()
  })

  it("mostra a falha com Tentar novamente e refaz a busca", async () => {
    const usuario = userEvent.setup()
    const chamadas = falhar()
    abrir()

    expect(
      await screen.findByText("Não foi possível carregar")
    ).toBeInTheDocument()
    expect(chamadas.total).toBe(1)

    servir([ticket({ assunto: "Chegou" })])
    await usuario.click(
      screen.getByRole("button", { name: "Tentar novamente" })
    )

    await waitFor(() =>
      expect(tabela().getByText("Chegou")).toBeInTheDocument()
    )
  })
})

describe("atualização automática", () => {
  it("atualiza a cada dez segundos enquanto houver pendente", async () => {
    vi.useFakeTimers()
    const pedidos = servir(
      [ticket({ status: "pendente" })],
      [ticket({ status: "classificado", assunto: "Classificado agora" })]
    )
    abrir()

    await vi.waitFor(() =>
      expect(
        screen.queryByTestId("esqueleto-do-painel")
      ).not.toBeInTheDocument()
    )
    expect(pedidos).toHaveLength(1)

    await vi.advanceTimersByTimeAsync(INTERVALO_DE_ATUALIZACAO)

    await vi.waitFor(() => expect(pedidos).toHaveLength(2))
    vi.useRealTimers()
  })

  it("para de atualizar quando não há mais pendente", async () => {
    vi.useFakeTimers()
    const pedidos = servir([
      ticket({ status: "classificado", assunto: "Pronto" }),
    ])
    abrir()

    await vi.waitFor(() =>
      expect(
        screen.queryByTestId("esqueleto-do-painel")
      ).not.toBeInTheDocument()
    )
    await vi.advanceTimersByTimeAsync(INTERVALO_DE_ATUALIZACAO * 3)

    expect(pedidos).toHaveLength(1)
    vi.useRealTimers()
  })

  it("a atualização não apaga o que está escrito na busca", async () => {
    const usuario = userEvent.setup()
    servir([ticket({ status: "pendente", nome: "Ana Souza" })])
    abrir()
    await aguardarLista()

    await usuario.type(screen.getByLabelText("Buscar"), "ana")

    expect(screen.getByLabelText("Buscar")).toHaveValue("ana")
  })
})

describe("contagens do menu", () => {
  it("(c) atualiza a cada recarga da lista, mesmo sem mudar o total", async () => {
    vi.useFakeTimers()
    // O mesmo ticket deixa de ser pendente e vai para revisão manual: a lista
    // continua com um item, mas as contagens do menu mudam.
    const pedidos = servir(
      [ticket({ id: 1, status: "pendente" })],
      [ticket({ id: 1, status: "revisao_manual" })]
    )
    abrir()

    await vi.waitFor(() =>
      expect(
        screen.queryByTestId("esqueleto-do-painel")
      ).not.toBeInTheDocument()
    )
    const antes = contagensPedidas.length

    await vi.advanceTimersByTimeAsync(INTERVALO_DE_ATUALIZACAO)
    await vi.waitFor(() => expect(pedidos).toHaveLength(2))

    await vi.waitFor(() =>
      expect(contagensPedidas.length).toBeGreaterThan(antes)
    )
    vi.useRealTimers()
  })

  it("(c) atualiza ao refazer a busca depois de uma falha", async () => {
    const usuario = userEvent.setup()
    falhar()
    abrir()
    await screen.findByText("Não foi possível carregar")

    servir([ticket({ assunto: "Chegou" })])
    const antes = contagensPedidas.length
    await usuario.click(
      screen.getByRole("button", { name: "Tentar novamente" })
    )

    await waitFor(() => expect(contagensPedidas.length).toBeGreaterThan(antes))
  })
})

describe("menu no celular", () => {
  it("(h) rola para deixar a visão aberta à vista", async () => {
    const rolagens: Element[] = []
    // O jsdom não implementa scrollIntoView; o espião confirma a chamada.
    Element.prototype.scrollIntoView = function () {
      rolagens.push(this)
    }
    servir([])
    abrir("/painel?visao=resolvidos")
    await aguardarLista()

    await waitFor(() => expect(rolagens.length).toBeGreaterThan(0))
    expect(rolagens[0]).toHaveTextContent("Resolvidos")
  })

  it("(h) rola de novo quando as contagens chegam e alargam os itens", async () => {
    const rolagens: Element[] = []
    Element.prototype.scrollIntoView = function () {
      rolagens.push(this)
    }
    servir([])
    abrir("/painel?visao=resolvidos")
    await aguardarLista()
    // Os números chegam depois dos rótulos e empurram a visão aberta para fora
    // da barra; sem refazer a conta, ela fica cortada.
    await screen.findByText("2")

    await waitFor(() => expect(rolagens.length).toBeGreaterThan(1))
    expect(rolagens.at(-1)).toHaveTextContent("Resolvidos")
  })
})
