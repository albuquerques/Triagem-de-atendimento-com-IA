import { cleanup, render, screen } from "@testing-library/react"
import { RouterProvider, createMemoryRouter } from "react-router"
import { afterEach, describe, expect, it, vi } from "vitest"

import { ROTAS } from "./App"

const TICKET = {
  id: 42,
  nome: "Ana Souza",
  email: "ana@exemplo.com",
  mensagem: "Minha fatura veio com valor errado.",
  canal: "formulario",
  status: "pendente",
  criado_em: "2026-12-01T12:00:00Z",
  resolvido_em: null,
  classificacao: null,
  conversa: [
    {
      id: 1,
      autor: "cliente",
      texto: "Minha fatura veio com valor errado.",
      criado_em: "2026-12-01T12:00:00Z",
      envio: null,
    },
  ],
}

/** As telas de trabalho pedem a lista e as contagens do menu; a resposta vazia
 * mantém o teste nas rotas. */
function servirApi() {
  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(async (entrada) => {
      const url = String(entrada)
      if (url.startsWith("/api/contagens")) {
        return Response.json({ abertos: 0, revisao_manual: 0, resolvidos: 0 })
      }
      if (url.startsWith("/api/tickets/")) return Response.json(TICKET)
      return Response.json([])
    })
  )
}

afterEach(() => {
  vi.unstubAllGlobals()
})

/** As rotas de verdade, no mesmo tipo de roteador do `main.tsx`: só o roteador
 * de dados oferece o bloqueio de navegação do formulário da regra. */
function abrir(caminho: string) {
  render(
    <RouterProvider
      router={createMemoryRouter(ROTAS, { initialEntries: [caminho] })}
    />
  )
}

describe("rotas das telas", () => {
  it("abre o formulário público na raiz", () => {
    servirApi()
    abrir("/")

    expect(
      screen.getByRole("heading", { name: "Fale com o atendimento" })
    ).toBeInTheDocument()
  })

  it("abre o painel", () => {
    servirApi()
    abrir("/painel")

    expect(
      screen.getByRole("heading", { name: "Abertos", level: 1 })
    ).toBeInTheDocument()
  })

  it("abre o detalhe com o id do ticket", async () => {
    servirApi()
    abrir("/painel/42")

    expect(await screen.findByText("Ticket 42")).toBeInTheDocument()
  })

  it("abre a base de conhecimento, e não o ticket “base”", async () => {
    servirApi()
    abrir("/painel/base")

    expect(
      await screen.findByRole("heading", {
        name: "Base de conhecimento",
        level: 1,
      })
    ).toBeInTheDocument()
  })

  it("abre o formulário da regra nova e o da regra existente", async () => {
    servirApi()
    abrir("/painel/base/novo")
    expect(
      screen.getByRole("heading", { name: "Nova regra", level: 1 })
    ).toBeInTheDocument()

    cleanup()

    abrir("/painel/base/4")
    expect(
      screen.getByRole("heading", { name: "Editar regra", level: 1 })
    ).toBeInTheDocument()
  })

  it("mostra a página não encontrada em um endereço desconhecido", () => {
    servirApi()
    abrir("/inexistente")

    expect(
      screen.getByRole("heading", { name: "Página não encontrada" })
    ).toBeInTheDocument()
  })
})

describe("marca do sistema", () => {
  it("aparece nas telas de trabalho", () => {
    servirApi()
    abrir("/painel")

    expect(screen.getAllByText("Encaminha").length).toBeGreaterThan(0)
  })

  it("aparece na página não encontrada e na tela pública", () => {
    servirApi()
    abrir("/inexistente")
    expect(screen.getByText("Encaminha")).toBeInTheDocument()

    cleanup()

    abrir("/")
    expect(screen.getByText("Encaminha")).toBeInTheDocument()
  })

  it("marca a visão atual no menu", async () => {
    servirApi()
    abrir("/painel")

    const atual = await screen.findByRole("link", { name: /^Abertos/ })
    expect(atual).toHaveAttribute("href", "/painel")
    expect(atual).toHaveAttribute("aria-current", "page")
  })
})
