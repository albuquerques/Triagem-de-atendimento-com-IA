import { cleanup, render, screen } from "@testing-library/react"
import { MemoryRouter } from "react-router"
import { afterEach, describe, expect, it, vi } from "vitest"

import App from "./App"

/** O painel busca a lista ao abrir; a resposta vazia mantém o teste nas rotas. */
function semTickets() {
  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(async () => new Response("[]", { status: 200 }))
  )
}

afterEach(() => {
  vi.unstubAllGlobals()
})

function abrir(caminho: string) {
  render(
    <MemoryRouter initialEntries={[caminho]}>
      <App />
    </MemoryRouter>
  )
}

describe("rotas das telas", () => {
  it("abre o formulário público na raiz", () => {
    abrir("/")

    expect(
      screen.getByRole("heading", { name: "Falar com o atendimento" })
    ).toBeInTheDocument()
  })

  it("abre o painel", () => {
    semTickets()
    abrir("/painel")

    expect(
      screen.getByRole("heading", { name: "Painel de tickets" })
    ).toBeInTheDocument()
  })

  it("abre o detalhe com o id do ticket", () => {
    abrir("/painel/42")

    expect(
      screen.getByRole("heading", { name: "Ticket 42" })
    ).toBeInTheDocument()
  })

  it("mostra a página não encontrada em um endereço desconhecido", () => {
    abrir("/inexistente")

    expect(
      screen.getByRole("heading", { name: "Página não encontrada" })
    ).toBeInTheDocument()
  })
})

describe("nome do sistema", () => {
  it("aparece no topo das telas do painel", () => {
    semTickets()
    abrir("/painel")

    expect(screen.getByRole("banner")).toHaveTextContent("Encaminha")
  })

  it("aparece no topo do detalhe e da página não encontrada", () => {
    abrir("/painel/42")
    expect(screen.getByRole("banner")).toHaveTextContent("Encaminha")

    cleanup()

    abrir("/inexistente")
    expect(screen.getByRole("banner")).toHaveTextContent("Encaminha")
  })

  it("aparece no topo da tela pública", () => {
    abrir("/")

    expect(screen.getByRole("banner")).toHaveTextContent("Encaminha")
  })
})
