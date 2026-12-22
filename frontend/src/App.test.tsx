import { render, screen } from "@testing-library/react"
import { MemoryRouter } from "react-router"
import { describe, expect, it } from "vitest"

import App from "./App"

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
