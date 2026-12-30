/** O portão da sessão, exercitado pelas rotas de verdade.
 *
 * Estes testes montam o `ROTAS` inteiro, e não a tela solta, porque o que está
 * em jogo é justamente a camada: qual endereço exige sessão, para onde vai o
 * 401 e o que continua aberto. Montar as telas uma a uma passaria por cima
 * disso.
 */

import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { RouterProvider, createMemoryRouter } from "react-router"
import { afterEach, describe, expect, it, vi } from "vitest"

import { ROTAS } from "@/App"
import {
  SENHA_FALSA,
  USUARIO_FALSO,
  servirApiFalsa,
  type ApiFalsa,
} from "@/testes/sessao-falsa"

afterEach(() => {
  vi.unstubAllGlobals()
})

function abrir(caminho: string) {
  render(
    <RouterProvider
      router={createMemoryRouter(ROTAS, { initialEntries: [caminho] })}
    />
  )
}

async function esperarAEntrada() {
  return screen.findByRole("heading", { name: "Entrar no painel", level: 1 })
}

async function preencherEEntrar(usuario = USUARIO_FALSO) {
  const pessoa = userEvent.setup()
  await pessoa.type(screen.getByLabelText("Usuário"), usuario)
  await pessoa.type(screen.getByLabelText("Senha"), SENHA_FALSA)
  await pessoa.click(screen.getByRole("button", { name: "Entrar" }))
}

describe("as rotas do painel exigem sessão", () => {
  it("abre o painel com sessão", async () => {
    servirApiFalsa()
    abrir("/painel")

    expect(
      await screen.findByRole("heading", { name: "Abertos", level: 1 })
    ).toBeInTheDocument()
  })

  it("leva à entrada quando não há sessão", async () => {
    const api = servirApiFalsa({ comSessao: false })
    abrir("/painel")

    expect(await esperarAEntrada()).toBeInTheDocument()
    // A tela consulta `GET /api/sessao` ao abrir, e é o 401 dela que decide.
    expect(api.chamadasDe("/api/sessao")).toEqual([
      { url: "/api/sessao", metodo: "GET", corpo: null },
    ])
    expect(
      screen.queryByRole("heading", { name: "Abertos", level: 1 })
    ).not.toBeInTheDocument()
  })

  it("leva à entrada por um 401 de qualquer rota do painel, e não só da sessão", async () => {
    // Aqui a sessão existe na abertura e some depois, como some de verdade
    // quando a linha vence. A navegação seguinte pede dados, leva o 401 e cai
    // na entrada — e a sessão só foi consultada uma vez, na abertura: o 401
    // que decidiu veio de uma rota de dados, não de `GET /api/sessao`.
    const api = servirApiFalsa()
    abrir("/painel")
    await screen.findByRole("heading", { name: "Abertos", level: 1 })

    api.expirarSessao()

    const pessoa = userEvent.setup()
    await pessoa.click(
      screen.getByRole("link", { name: /^Base de conhecimento/ })
    )

    expect(await esperarAEntrada()).toBeInTheDocument()
    expect(api.chamadasDe("/api/sessao")).toHaveLength(1)
  })

  it("devolve ao endereço que foi pedido depois da entrada", async () => {
    const api = servirApiFalsa({ comSessao: false })
    abrir("/painel/indicadores")

    await esperarAEntrada()
    await preencherEEntrar()

    expect(
      await screen.findByRole("heading", { name: "Indicadores", level: 1 })
    ).toBeInTheDocument()
    expect(api.temSessao()).toBe(true)
  })
})

describe("o que continua aberto", () => {
  it("o formulário público funciona sem login", async () => {
    const api = servirApiFalsa({ comSessao: false })
    abrir("/")

    const pessoa = userEvent.setup()
    await pessoa.type(screen.getByLabelText("Nome"), "Ana Souza")
    await pessoa.type(screen.getByLabelText("E-mail"), "ana@exemplo.com")
    await pessoa.type(
      screen.getByLabelText("Mensagem"),
      "Minha fatura veio com valor errado."
    )
    await pessoa.click(screen.getByRole("button", { name: "Enviar mensagem" }))

    expect(await screen.findByText("Seu ticket é o 7")).toBeInTheDocument()
    // A tela pública não pergunta pela sessão: perguntar gastaria um 401 por
    // visita e não mudaria nada do que ela faz.
    expect(api.chamadasDe("/api/sessao")).toEqual([])
  })

  it("a tela de entrada abre sem sessão", async () => {
    servirApiFalsa({ comSessao: false })
    abrir("/entrar")

    expect(await esperarAEntrada()).toBeInTheDocument()
  })

  it("a página não encontrada não pede login", async () => {
    const api = servirApiFalsa({ comSessao: false })
    abrir("/inexistente")

    expect(
      await screen.findByRole("heading", { name: "Página não encontrada" })
    ).toBeInTheDocument()
    expect(api.chamadasDe("/api/sessao")).toEqual([])
  })
})

describe("sair", () => {
  async function entrarNoPainel(): Promise<ApiFalsa> {
    const api = servirApiFalsa()
    abrir("/painel")
    await screen.findByRole("heading", { name: "Abertos", level: 1 })
    return api
  }

  it("chama DELETE /api/sessao e volta para a entrada", async () => {
    const api = await entrarNoPainel()

    const pessoa = userEvent.setup()
    await pessoa.click(screen.getByRole("button", { name: "Sair" }))

    expect(await esperarAEntrada()).toBeInTheDocument()
    expect(api.chamadasDe("/api/sessao").map(({ metodo }) => metodo)).toContain(
      "DELETE"
    )
    expect(api.temSessao()).toBe(false)
  })

  it("volta para a entrada mesmo se o DELETE falhar", async () => {
    // O cookie é HttpOnly: não há como apagá-lo daqui. Deixar no painel quem
    // pediu para sair seria o pior dos dois lados.
    await entrarNoPainel()
    vi.stubGlobal(
      "fetch",
      vi.fn<typeof fetch>(async () => {
        throw new TypeError("Failed to fetch")
      })
    )

    const pessoa = userEvent.setup()
    await pessoa.click(screen.getByRole("button", { name: "Sair" }))

    expect(await esperarAEntrada()).toBeInTheDocument()
  })

  it("mostra quem está na sessão no rodapé do menu", async () => {
    await entrarNoPainel()

    await waitFor(() =>
      expect(screen.getByText(USUARIO_FALSO)).toBeInTheDocument()
    )
  })
})
