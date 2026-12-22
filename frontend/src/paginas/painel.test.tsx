import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter, Route, Routes, useLocation } from "react-router"
import { afterEach, describe, expect, it, vi } from "vitest"

import type { TicketDaLista } from "@/api/painel"
import { formatarChegada } from "@/lib/datas"

import { INTERVALO_DE_ATUALIZACAO, Painel } from "./painel"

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
    ...mudancas,
  }
}

/** Serve as listas na ordem em que forem pedidas e guarda os endereços
 * chamados; a última resposta vale para os pedidos seguintes. */
function servir(...listas: TicketDaLista[][]) {
  const pedidos: string[] = []
  let posicao = 0

  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(async (entrada) => {
      pedidos.push(String(entrada))
      const lista = listas[Math.min(posicao, listas.length - 1)] ?? []
      posicao += 1
      return new Response(JSON.stringify(lista), { status: 200 })
    })
  )

  return pedidos
}

type PedidoEmVoo = {
  url: string
  sinal: AbortSignal | null
  entregar: (lista: TicketDaLista[]) => void
}

/** Guarda cada busca sem responder, para o teste decidir a ordem de chegada. */
function servirSobControle() {
  const pedidos: PedidoEmVoo[] = []

  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(
      (entrada, init) =>
        new Promise((resolve) => {
          pedidos.push({
            url: String(entrada),
            sinal: init?.signal ?? null,
            entregar: (lista) =>
              resolve(new Response(JSON.stringify(lista), { status: 200 })),
          })
        })
    )
  )

  return pedidos
}

function falhar() {
  const chamadas = { total: 0 }

  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(async () => {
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

/** Lê a tabela do computador, que é a que traz todas as colunas. */
function linhasDaTabela() {
  const [cabecalho, ...linhas] = screen.getAllByRole("row")
  return { cabecalho, linhas }
}

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

describe("painel de tickets", () => {
  it("mostra Encaminha no topo", async () => {
    servir([])
    abrir()

    expect(
      within(screen.getByRole("banner")).getByRole("link", {
        name: "Encaminha",
      })
    ).toBeInTheDocument()
    await aguardarLista()
  })

  it("pede só os abertos por padrão", async () => {
    const pedidos = servir([])
    abrir()
    await aguardarLista()

    expect(pedidos).toEqual(["/api/tickets?resolucao=abertos"])
    expect(screen.getByRole("radio", { name: "Abertos" })).toBeChecked()
  })

  it("mostra o esqueleto enquanto a primeira lista não chega", () => {
    servir([])
    abrir()

    expect(screen.getByTestId("esqueleto-do-painel")).toBeInTheDocument()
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
    expect(
      linha.getByText(formatarChegada("2026-12-01T12:00:00Z"))
    ).toBeInTheDocument()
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

  it("abre o detalhe pelo assunto, preservando os filtros", async () => {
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

  it("troca o recorte de resolução e guarda na URL", async () => {
    const usuario = userEvent.setup()
    const pedidos = servir([])
    abrir()
    await aguardarLista()

    await usuario.click(screen.getByRole("radio", { name: "Resolvidos" }))

    await waitFor(() =>
      expect(ultimoPedido(pedidos)).toBe("/api/tickets?resolucao=resolvidos")
    )
    expect(endereco()).toBe("?resolucao=resolvidos")
  })

  it("combina o recorte de resolução com os filtros de triagem", async () => {
    const usuario = userEvent.setup()
    const pedidos = servir([])
    abrir("/painel?resolucao=todos")
    await aguardarLista()

    await usuario.click(screen.getByRole("combobox", { name: "Categoria" }))
    await usuario.click(
      await screen.findByRole("option", { name: "Financeiro" })
    )
    await usuario.click(screen.getByRole("combobox", { name: "Status" }))
    await usuario.click(await screen.findByRole("option", { name: "Pendente" }))

    await waitFor(() =>
      expect(ultimoPedido(pedidos)).toBe(
        "/api/tickets?resolucao=todos&status=pendente&categoria=financeiro"
      )
    )
    expect(endereco()).toBe(
      "?resolucao=todos&status=pendente&categoria=financeiro"
    )
  })

  it("liga e desliga o atalho de revisão manual", async () => {
    const usuario = userEvent.setup()
    const pedidos = servir([])
    abrir()
    await aguardarLista()

    const atalho = screen.getByRole("button", { name: "Revisão manual" })
    expect(atalho).toHaveAttribute("aria-pressed", "false")

    await usuario.click(atalho)
    await waitFor(() =>
      expect(ultimoPedido(pedidos)).toBe(
        "/api/tickets?resolucao=abertos&status=revisao_manual"
      )
    )
    expect(atalho).toHaveAttribute("aria-pressed", "true")

    await usuario.click(atalho)
    await waitFor(() =>
      expect(ultimoPedido(pedidos)).toBe("/api/tickets?resolucao=abertos")
    )
    expect(atalho).toHaveAttribute("aria-pressed", "false")
  })

  it("liga o atalho de prioridade alta", async () => {
    const usuario = userEvent.setup()
    const pedidos = servir([])
    abrir()
    await aguardarLista()

    await usuario.click(screen.getByRole("button", { name: "Prioridade alta" }))

    await waitFor(() =>
      expect(ultimoPedido(pedidos)).toBe(
        "/api/tickets?resolucao=abertos&prioridade=alta"
      )
    )
    expect(
      screen.getByRole("combobox", { name: "Prioridade" })
    ).toHaveTextContent("Alta")
  })

  it("parte dos filtros que vieram na URL", async () => {
    const pedidos = servir([])
    abrir("/painel?resolucao=todos&status=classificado&prioridade=media")
    await aguardarLista()

    expect(pedidos).toEqual([
      "/api/tickets?resolucao=todos&status=classificado&prioridade=media",
    ])
    expect(screen.getByRole("radio", { name: "Todos" })).toBeChecked()
    expect(screen.getByRole("combobox", { name: "Status" })).toHaveTextContent(
      "Classificado"
    )
    expect(
      screen.getByRole("combobox", { name: "Prioridade" })
    ).toHaveTextContent("Média")
  })

  it("limpa os filtros de volta para Abertos", async () => {
    const usuario = userEvent.setup()
    const pedidos = servir([])
    abrir("/painel?resolucao=todos&status=classificado&prioridade=media")
    await aguardarLista()

    // A lista vazia também oferece limpar; aqui vale o botão da barra de filtros.
    await usuario.click(
      screen.getAllByRole("button", { name: "Limpar filtros" })[0]
    )

    await waitFor(() =>
      expect(ultimoPedido(pedidos)).toBe("/api/tickets?resolucao=abertos")
    )
    expect(endereco()).toBe("")
    expect(screen.getByRole("radio", { name: "Abertos" })).toBeChecked()
  })

  it("não oferece limpar quando não há filtro além do padrão", async () => {
    servir([])
    abrir()
    await aguardarLista()

    expect(
      screen.getByRole("button", { name: "Limpar filtros" })
    ).toBeDisabled()
  })

  it("explica a lista vazia e oferece limpar quando há filtro", async () => {
    servir([])
    abrir("/painel?prioridade=alta")
    await aguardarLista()

    expect(screen.getByText("Nenhum ticket neste recorte")).toBeInTheDocument()
    expect(
      screen.getAllByRole("button", { name: "Limpar filtros" }).length
    ).toBe(2)
  })

  it("explica a lista vazia sem filtro apontando o formulário público", async () => {
    servir([])
    abrir()
    await aguardarLista()

    expect(
      screen.getByText(/formulário público/, { selector: "p" })
    ).toBeInTheDocument()
  })

  it("mostra a falha com Tentar novamente e refaz a busca", async () => {
    const usuario = userEvent.setup()
    const chamadas = falhar()
    abrir()

    const aviso = await screen.findByRole("alert")
    expect(aviso).toHaveTextContent("Não foi possível carregar")
    expect(chamadas.total).toBe(1)

    await usuario.click(
      screen.getByRole("button", { name: "Tentar novamente" })
    )

    await waitFor(() => expect(chamadas.total).toBe(2))
  })

  it("atualiza sozinho a cada dez segundos enquanto houver pendente", async () => {
    vi.useFakeTimers()
    const pedidos = servir(
      [ticket({ id: 1, status: "pendente", assunto: "Fatura" })],
      [
        ticket({
          id: 1,
          status: "classificado",
          assunto: "Fatura",
          categoria: "financeiro",
          prioridade: "alta",
        }),
      ]
    )
    abrir()

    await vi.waitFor(() =>
      expect(screen.getAllByText("Pendente").length).toBe(2)
    )
    expect(pedidos).toHaveLength(1)

    await vi.advanceTimersByTimeAsync(INTERVALO_DE_ATUALIZACAO)

    await vi.waitFor(() =>
      expect(screen.getAllByText("Classificado").length).toBe(2)
    )
    expect(pedidos).toHaveLength(2)
    // A lista troca sem esqueleto: a leitura não pisca a cada ciclo.
    expect(screen.queryByTestId("esqueleto-do-painel")).not.toBeInTheDocument()
  })

  it("mantém os filtros na atualização automática", async () => {
    vi.useFakeTimers()
    const pedidos = servir([ticket({ status: "pendente" })])
    abrir("/painel?resolucao=todos&prioridade=alta")

    // Espera a lista na tela: o ciclo só começa depois que o pendente aparece.
    await vi.waitFor(() =>
      expect(screen.getAllByText("Pendente").length).toBe(2)
    )
    expect(pedidos).toHaveLength(1)

    await vi.advanceTimersByTimeAsync(INTERVALO_DE_ATUALIZACAO)

    await vi.waitFor(() => expect(pedidos).toHaveLength(2))
    expect(ultimoPedido(pedidos)).toBe(
      "/api/tickets?resolucao=todos&prioridade=alta"
    )
  })

  it("para de atualizar quando não há mais pendente na tela", async () => {
    vi.useFakeTimers()
    const pedidos = servir([
      ticket({
        status: "classificado",
        categoria: "outros",
        prioridade: "baixa",
      }),
    ])
    abrir()

    await vi.waitFor(() =>
      expect(screen.getAllByText("Classificado").length).toBe(2)
    )
    expect(pedidos).toHaveLength(1)

    await vi.advanceTimersByTimeAsync(INTERVALO_DE_ATUALIZACAO * 3)

    expect(pedidos).toHaveLength(1)
  })

  it("ignora a resposta atrasada do recorte anterior", async () => {
    vi.useFakeTimers()
    const pedidos = servirSobControle()
    abrir()

    // 1. Abertos chega com um pendente, então a atualização automática começa.
    await vi.waitFor(() => expect(pedidos).toHaveLength(1))
    pedidos[0].entregar([
      ticket({ id: 1, status: "pendente", assunto: "Em Abertos" }),
    ])
    await vi.waitFor(() =>
      expect(screen.getAllByText("Em Abertos").length).toBe(2)
    )

    // 2. A atualização automática de Abertos sai e não responde.
    await vi.advanceTimersByTimeAsync(INTERVALO_DE_ATUALIZACAO)
    await vi.waitFor(() => expect(pedidos).toHaveLength(2))

    // 3. O recorte muda e o novo responde primeiro. O clique vai direto no
    // rádio: com temporizador falso, o userEvent espera por tempo que não corre.
    fireEvent.click(screen.getByRole("radio", { name: "Resolvidos" }))
    await vi.waitFor(() => expect(pedidos).toHaveLength(3))
    expect(pedidos[1].sinal?.aborted).toBe(true)
    pedidos[2].entregar([
      ticket({
        id: 2,
        status: "classificado",
        assunto: "Em Resolvidos",
        categoria: "outros",
        prioridade: "baixa",
        resolvido_em: "2026-12-01T13:00:00Z",
      }),
    ])
    await vi.waitFor(() =>
      expect(screen.getAllByText("Em Resolvidos").length).toBe(2)
    )

    // 4. A resposta atrasada de Abertos chega e não pode voltar ao esqueleto.
    pedidos[1].entregar([
      ticket({ id: 1, status: "pendente", assunto: "Em Abertos" }),
    ])
    await vi.advanceTimersByTimeAsync(0)

    expect(screen.queryByTestId("esqueleto-do-painel")).not.toBeInTheDocument()
    expect(screen.getAllByText("Em Resolvidos").length).toBe(2)
    expect(screen.queryByText("Em Abertos")).not.toBeInTheDocument()
    expect(pedidos).toHaveLength(3)
  })

  it("não sobrepõe atualizações automáticas do mesmo recorte", async () => {
    vi.useFakeTimers()
    const pedidos = servirSobControle()
    abrir()

    await vi.waitFor(() => expect(pedidos).toHaveLength(1))
    pedidos[0].entregar([ticket({ status: "pendente" })])
    await vi.waitFor(() =>
      expect(screen.getAllByText("Pendente").length).toBe(2)
    )

    await vi.advanceTimersByTimeAsync(INTERVALO_DE_ATUALIZACAO)
    expect(pedidos).toHaveLength(2)

    // Enquanto a busca anterior não responde, o ciclo seguinte não começa outra.
    await vi.advanceTimersByTimeAsync(INTERVALO_DE_ATUALIZACAO * 2)
    expect(pedidos).toHaveLength(2)

    pedidos[1].entregar([ticket({ status: "pendente" })])
    await vi.advanceTimersByTimeAsync(INTERVALO_DE_ATUALIZACAO)
    await vi.waitFor(() => expect(pedidos).toHaveLength(3))
  })

  it("cancela a atualização automática ao sair da tela", async () => {
    vi.useFakeTimers()
    const pedidos = servirSobControle()
    const { unmount } = abrir()

    await vi.waitFor(() => expect(pedidos).toHaveLength(1))
    pedidos[0].entregar([ticket({ status: "pendente" })])
    await vi.waitFor(() =>
      expect(screen.getAllByText("Pendente").length).toBe(2)
    )

    await vi.advanceTimersByTimeAsync(INTERVALO_DE_ATUALIZACAO)
    await vi.waitFor(() => expect(pedidos).toHaveLength(2))

    unmount()

    expect(pedidos[1].sinal?.aborted).toBe(true)
    await vi.advanceTimersByTimeAsync(INTERVALO_DE_ATUALIZACAO * 2)
    expect(pedidos).toHaveLength(2)
  })

  it("mostra o resumo em uma linha no bloco do celular", async () => {
    servir([ticket({ assunto: null, resumo: "O site não abre desde ontem." })])
    abrir()
    await aguardarLista()

    const [, noCelular] = screen.getAllByRole("link", {
      name: "O site não abre desde ontem.",
    })
    expect(noCelular).toHaveClass("truncate")
    expect(noCelular).not.toHaveClass("line-clamp-2")
  })
})
