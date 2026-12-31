import { cleanup, render, screen } from "@testing-library/react"
import { RouterProvider, createMemoryRouter } from "react-router"
import { afterEach, describe, expect, it, vi } from "vitest"

import { ARTIGO_FALSO, servirApiFalsa } from "@/testes/sessao-falsa"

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

/** A API falsa do contrato, com sessão válida: desde a v1.4 as telas de
 * trabalho só aparecem depois que `GET /api/sessao` responde, e por isso as
 * buscas delas aqui são todas assíncronas. O detalhe precisa de um ticket; o
 * resto se contenta com a resposta vazia, que mantém o teste nas rotas. */
function servirApi() {
  return servirApiFalsa({
    painel: (url) =>
      url.startsWith("/api/tickets/") ? Response.json(TICKET) : undefined,
  })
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
  it("abre o formulário público na raiz", async () => {
    // Assíncrona desde a v1.4: na demonstração "/" leva ao painel, então a raiz
    // espera a resposta de `GET /api/ambiente` antes de escolher a tela.
    servirApi()
    abrir("/")

    expect(
      await screen.findByRole("heading", { name: "Fale com o atendimento" })
    ).toBeInTheDocument()
  })

  it("abre o painel", async () => {
    servirApi()
    abrir("/painel")

    expect(
      await screen.findByRole("heading", { name: "Abertos", level: 1 })
    ).toBeInTheDocument()
  })

  it("abre a tela de entrada, que não depende de sessão", () => {
    servirApi()
    abrir("/entrar")

    expect(
      screen.getByRole("heading", { name: "Entrar no painel", level: 1 })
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

  // Os dois formulários da regra ficam em testes separados, e não em um só com
  // `cleanup()` no meio: cada montagem agora espera a sessão antes de desenhar
  // a tela, e duas montagens no mesmo teste deixavam a primeira com chamada em
  // voo enquanto a segunda era conferida.
  it("abre o formulário da regra nova", async () => {
    servirApi()
    abrir("/painel/base/novo")

    expect(
      await screen.findByRole("heading", { name: "Nova regra", level: 1 })
    ).toBeInTheDocument()
  })

  it("abre o formulário da regra existente, com os dados dela", async () => {
    servirApi()
    abrir("/painel/base/4")

    expect(
      await screen.findByRole("heading", { name: "Editar regra", level: 1 })
    ).toBeInTheDocument()
    // Conferir o conteúdo, e não só o título da tela: o formulário se desenha
    // antes de a regra chegar, então um corpo que ele não saiba ler o derruba
    // depois da primeira conferência — e a queda vira teste intermitente em
    // vez de falha.
    expect(
      await screen.findByDisplayValue(ARTIGO_FALSO.titulo)
    ).toBeInTheDocument()
  })

  it("abre os indicadores, e não o ticket “indicadores”", async () => {
    servirApi()
    abrir("/painel/indicadores")

    expect(
      await screen.findByRole("heading", { name: "Indicadores", level: 1 })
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
  it("aparece nas telas de trabalho", async () => {
    servirApi()
    abrir("/painel")
    await screen.findByRole("heading", { name: "Abertos", level: 1 })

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

  it("leva aos indicadores pelo menu, logo abaixo da base de conhecimento", async () => {
    servirApi()
    abrir("/painel")
    await screen.findByRole("heading", { name: "Abertos", level: 1 })

    const secoes = screen.getAllByRole("link", {
      name: /^(Base de conhecimento|Indicadores)/,
    })
    expect(secoes.map((item) => item.getAttribute("href"))).toEqual([
      "/painel/base",
      "/painel/indicadores",
    ])
  })

  it("marca a visão atual no menu", async () => {
    servirApi()
    abrir("/painel")

    const atual = await screen.findByRole("link", { name: /^Abertos/ })
    expect(atual).toHaveAttribute("href", "/painel")
    expect(atual).toHaveAttribute("aria-current", "page")
  })
})
