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
import { FALHA_AO_SAIR } from "@/componentes/menu-lateral"
import { TITULO_DA_FALHA } from "@/componentes/sessao"
import {
  SENHA_FALSA,
  USUARIO_FALSO,
  servirApiFalsa,
  type ApiFalsa,
  type DesfechoDaConferencia,
  type DesfechoDaSaida,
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

describe("só o 401 significa sem sessão", () => {
  // O 401 é a API dizendo que a sessão acabou. Rede fora e 500 dizem outra
  // coisa — a API caiu —, e mandar para a entrada nesses casos pareceria
  // logout: a pessoa redigitaria a senha para o login cair na mesma falha.
  const falhas: [string, DesfechoDaConferencia][] = [
    ["responde 500", { tipo: "erro" }],
    ["não responde", { tipo: "rede" }],
  ]

  it.each(falhas)(
    "mostra erro, e não a entrada, quando a API %s",
    async (_, desfecho) => {
      servirApiFalsa({ conferencia: desfecho })
      abrir("/painel")

      expect(await screen.findByText(TITULO_DA_FALHA)).toBeInTheDocument()
      expect(
        screen.getByRole("button", { name: "Tentar novamente" })
      ).toBeInTheDocument()
      expect(
        screen.queryByRole("heading", { name: "Entrar no painel", level: 1 })
      ).not.toBeInTheDocument()
      // Nem mostra o painel: ninguém sabe se há sessão.
      expect(
        screen.queryByRole("heading", { name: "Abertos", level: 1 })
      ).not.toBeInTheDocument()
    }
  )

  it("o 401, esse sim, leva à entrada", async () => {
    // A outra ponta das duas de cima, no mesmo lugar: o que separa a tela de
    // erro da tela de entrada é o status, e só ele.
    servirApiFalsa({ comSessao: false })
    abrir("/painel")

    expect(await esperarAEntrada()).toBeInTheDocument()
    expect(screen.queryByText(TITULO_DA_FALHA)).not.toBeInTheDocument()
  })

  it("tenta de novo e abre o painel quando a API volta", async () => {
    const api = servirApiFalsa({ conferencia: { tipo: "rede" } })
    abrir("/painel")
    await screen.findByText(TITULO_DA_FALHA)

    api.responderConferenciaCom({ tipo: "responde" })

    const pessoa = userEvent.setup()
    await pessoa.click(screen.getByRole("button", { name: "Tentar novamente" }))

    expect(
      await screen.findByRole("heading", { name: "Abertos", level: 1 })
    ).toBeInTheDocument()
    // Nenhuma senha foi redigitada: a sessão era a mesma o tempo todo.
    expect(api.chamadasDe("/api/sessao").map(({ metodo }) => metodo)).toEqual([
      "GET",
      "GET",
    ])
  })
})

describe("o que continua aberto", () => {
  it("o formulário público funciona sem login", async () => {
    const api = servirApiFalsa({ comSessao: false })
    abrir("/")

    const pessoa = userEvent.setup()
    // A raiz espera `GET /api/ambiente` antes de escolher entre o formulário e
    // o painel da demonstração, então o campo só existe depois da resposta.
    await pessoa.type(await screen.findByLabelText("Nome"), "Ana Souza")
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

  // As duas falhas que **não** são 401. A sessão continua valendo no servidor,
  // então a tela que limpasse o estado e voltasse à entrada estaria mentindo: um
  // recarregar devolveria o painel a quem acha que saiu.
  const falhas: [string, DesfechoDaSaida][] = [
    ["a API responde 500", { tipo: "erro" }],
    ["a rede cai", { tipo: "rede" }],
  ]

  it.each(falhas)(
    "não finge que saiu quando %s no DELETE",
    async (_, desfecho) => {
      const api = await entrarNoPainel()
      api.responderSaidaCom(desfecho)

      const pessoa = userEvent.setup()
      await pessoa.click(screen.getByRole("button", { name: "Sair" }))

      expect(await screen.findByText(FALHA_AO_SAIR)).toBeInTheDocument()
      // Continua no painel, e a sessão continua existindo no servidor.
      expect(
        screen.getByRole("heading", { name: "Abertos", level: 1 })
      ).toBeInTheDocument()
      expect(
        screen.queryByRole("heading", { name: "Entrar no painel", level: 1 })
      ).not.toBeInTheDocument()
      expect(api.temSessao()).toBe(true)
    }
  )

  it("sai de verdade na tentativa seguinte, depois da falha", async () => {
    const api = await entrarNoPainel()
    api.responderSaidaCom({ tipo: "erro" })

    const pessoa = userEvent.setup()
    await pessoa.click(screen.getByRole("button", { name: "Sair" }))
    await screen.findByText(FALHA_AO_SAIR)

    // O mesmo botão é a tentativa seguinte: avisar que não deu e esconder o
    // "Sair" deixaria sem saída quem está preso dentro.
    api.responderSaidaCom({ tipo: "aceita" })
    await pessoa.click(screen.getByRole("button", { name: "Sair" }))

    expect(await esperarAEntrada()).toBeInTheDocument()
    expect(api.temSessao()).toBe(false)
  })

  it("um 401 no DELETE conta como saída", async () => {
    // A linha já não vale: não há o que apagar, e insistir no painel prenderia
    // dentro dele justamente quem pediu para sair.
    const api = await entrarNoPainel()
    api.responderSaidaCom({ tipo: "sem-sessao" })

    const pessoa = userEvent.setup()
    await pessoa.click(screen.getByRole("button", { name: "Sair" }))

    expect(await esperarAEntrada()).toBeInTheDocument()
    expect(screen.queryByText(FALHA_AO_SAIR)).not.toBeInTheDocument()
  })

  it("mostra quem está na sessão no rodapé do menu", async () => {
    await entrarNoPainel()

    await waitFor(() =>
      expect(screen.getByText(USUARIO_FALSO)).toBeInTheDocument()
    )
  })
})
