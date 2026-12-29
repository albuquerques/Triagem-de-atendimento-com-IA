import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter, Route, Routes, useLocation } from "react-router"
import { afterEach, describe, expect, it, vi } from "vitest"

import type { Artigo } from "@/api/artigos"
import {
  CONTEUDO_DE_ARTIGO_MAXIMO,
  TITULO_DE_ARTIGO_MAXIMO,
} from "@/api/limites"
import type { Contagens } from "@/api/painel"

import { AVISO_DE_SAIDA, PaginaDoArtigo, REGRA_AUSENTE } from "./artigo"

const CONTAGENS: Contagens = { abertos: 3, revisao_manual: 1, resolvidos: 2 }

function artigo(mudancas: Partial<Artigo> = {}): Artigo {
  return {
    id: 7,
    chave: null,
    titulo: "Prazo de reembolso",
    conteudo: "O reembolso integral vale por sete dias.",
    categoria: "financeiro",
    ativo: true,
    criado_em: "2026-12-01T12:00:00Z",
    atualizado_em: "2026-12-01T12:00:00Z",
    ...mudancas,
  }
}

type Chamada = { url: string; metodo: string; corpo: unknown }

/** Serve o artigo pedido e guarda as chamadas. As contagens do menu respondem à
 * parte: são de outra rota, e não entram na conta do teste. */
function servir(resposta: Artigo | null = artigo(), status = 200) {
  const chamadas: Chamada[] = []

  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(async (entrada, init) => {
      const url = String(entrada)
      if (url.startsWith("/api/contagens")) return Response.json(CONTAGENS)

      chamadas.push({
        url,
        metodo: init?.method ?? "GET",
        corpo: init?.body ? JSON.parse(String(init.body)) : null,
      })
      if (status !== 200) return new Response("{}", { status })
      return Response.json(resposta)
    })
  )

  return chamadas
}

afterEach(() => {
  vi.unstubAllGlobals()
})

/** O endereço atual, na tela, como no teste do detalhe: ler o `output` evita
 * guardar estado fora do componente durante a renderização. */
function Endereco() {
  const { pathname, search } = useLocation()
  return <output aria-label="endereço">{`${pathname}${search}`}</output>
}

function endereco() {
  return screen.getByLabelText("endereço").textContent
}

function abrir(caminho: string) {
  render(
    <MemoryRouter initialEntries={[caminho]}>
      <Endereco />
      <Routes>
        <Route path="/painel/base" element={<p>Lista da base</p>} />
        <Route path="/painel/base/novo" element={<PaginaDoArtigo />} />
        <Route path="/painel/base/:id" element={<PaginaDoArtigo />} />
      </Routes>
    </MemoryRouter>
  )
}

async function aguardarFormulario() {
  await waitFor(() =>
    expect(screen.queryByTestId("esqueleto-do-artigo")).toBeNull()
  )
}

describe("criação de uma regra", () => {
  it("abre o formulário vazio, sem pedir nada à API", async () => {
    const chamadas = servir()
    abrir("/painel/base/novo")

    expect(
      screen.getByRole("heading", { name: "Nova regra", level: 1 })
    ).toBeInTheDocument()
    expect(screen.getByLabelText("Título")).toHaveValue("")
    expect(screen.getByLabelText("Texto da regra")).toHaveValue("")
    expect(chamadas).toHaveLength(0)
  })

  it("salva a regra nova e volta à lista", async () => {
    const usuario = userEvent.setup()
    const chamadas = servir()
    abrir("/painel/base/novo?estado=ativos")

    await usuario.type(screen.getByLabelText("Título"), "Prazo de reembolso")
    await usuario.type(
      screen.getByLabelText("Texto da regra"),
      "O reembolso integral vale por sete dias."
    )
    await usuario.selectOptions(
      screen.getByLabelText("Categoria"),
      "financeiro"
    )
    await usuario.click(screen.getByRole("button", { name: "Salvar" }))

    await waitFor(() =>
      expect(screen.getByText("Lista da base")).toBeInTheDocument()
    )
    expect(chamadas[0]).toMatchObject({
      url: "/api/artigos",
      metodo: "POST",
      corpo: {
        titulo: "Prazo de reembolso",
        conteudo: "O reembolso integral vale por sete dias.",
        categoria: "financeiro",
      },
    })
    // O recorte da lista viaja com o endereço, para a volta cair onde partiu.
    expect(endereco()).toBe("/painel/base?estado=ativos")
  })

  it("a regra sem categoria vale para qualquer uma", async () => {
    const usuario = userEvent.setup()
    const chamadas = servir()
    abrir("/painel/base/novo")

    await usuario.type(screen.getByLabelText("Título"), "Horário")
    await usuario.type(
      screen.getByLabelText("Texto da regra"),
      "Das 9h às 18h."
    )
    await usuario.click(screen.getByRole("button", { name: "Salvar" }))

    await waitFor(() => expect(chamadas).toHaveLength(1))
    expect(chamadas[0].corpo).toMatchObject({ categoria: null })
  })

  it("pede o título e o texto antes de enviar", async () => {
    const usuario = userEvent.setup()
    const chamadas = servir()
    abrir("/painel/base/novo")

    await usuario.click(screen.getByRole("button", { name: "Salvar" }))

    expect(screen.getByText("Escreva o título da regra.")).toBeInTheDocument()
    expect(screen.getByText("Escreva o texto da regra.")).toBeInTheDocument()
    expect(screen.getByLabelText("Título")).toHaveFocus()
    expect(chamadas).toHaveLength(0)
  })

  it("conta os caracteres de cada campo com o limite da API", async () => {
    const usuario = userEvent.setup()
    servir()
    abrir("/painel/base/novo")

    expect(
      screen.getByText(`0 de ${TITULO_DE_ARTIGO_MAXIMO} caracteres`)
    ).toBeInTheDocument()
    expect(
      screen.getByText(`0 de ${CONTEUDO_DE_ARTIGO_MAXIMO} caracteres`)
    ).toBeInTheDocument()

    await usuario.type(screen.getByLabelText("Título"), "Prazo")
    expect(
      screen.getByText(`5 de ${TITULO_DE_ARTIGO_MAXIMO} caracteres`)
    ).toBeInTheDocument()
  })

  it("não envia o que passa do limite", async () => {
    const usuario = userEvent.setup()
    const chamadas = servir()
    abrir("/painel/base/novo")

    await usuario.type(screen.getByLabelText("Texto da regra"), "Texto curto.")
    // Digitar 121 caracteres levaria tempo demais: o valor entra colado.
    await usuario.click(screen.getByLabelText("Título"))
    await usuario.paste("t".repeat(TITULO_DE_ARTIGO_MAXIMO + 1))
    await usuario.click(screen.getByRole("button", { name: "Salvar" }))

    expect(
      screen.getByText(`Use no máximo ${TITULO_DE_ARTIGO_MAXIMO} caracteres.`)
    ).toBeInTheDocument()
    expect(chamadas).toHaveLength(0)
  })
})

describe("edição de uma regra", () => {
  it("carrega a regra e grava com PUT", async () => {
    const usuario = userEvent.setup()
    const chamadas = servir()
    abrir("/painel/base/7")
    await aguardarFormulario()

    expect(
      screen.getByRole("heading", { name: "Editar regra", level: 1 })
    ).toBeInTheDocument()
    expect(screen.getByLabelText("Título")).toHaveValue("Prazo de reembolso")
    expect(screen.getByLabelText("Categoria")).toHaveValue("financeiro")

    await usuario.clear(screen.getByLabelText("Título"))
    await usuario.type(screen.getByLabelText("Título"), "Prazo de devolução")
    await usuario.click(screen.getByRole("button", { name: "Salvar" }))

    await waitFor(() => expect(chamadas).toHaveLength(2))
    expect(chamadas[0]).toMatchObject({ url: "/api/artigos/7", metodo: "GET" })
    expect(chamadas[1]).toMatchObject({
      url: "/api/artigos/7",
      metodo: "PUT",
      corpo: { titulo: "Prazo de devolução" },
    })
    expect(endereco()).toBe("/painel/base")
  })

  it.each([
    ["a regra que não existe", "/painel/base/99", 404],
    // A rota da API recebe `int`, então um id que nem é número para no 422:
    // o endereço é que está errado, e não a conexão.
    ["o endereço que não é um id", "/painel/base/abc", 422],
  ])(
    "%s explica que o problema é o endereço",
    async (_nome, caminho, status) => {
      servir(null, status)
      abrir(caminho)

      expect(
        await screen.findByText("Não foi possível abrir a regra")
      ).toBeInTheDocument()
      expect(screen.getByText(REGRA_AUSENTE)).toBeInTheDocument()
      expect(
        screen.getByRole("link", { name: "Voltar à base de conhecimento" })
      ).toBeInTheDocument()
    }
  )

  it("a falha da API ainda manda conferir a conexão", async () => {
    servir(null, 500)
    abrir("/painel/base/7")

    expect(
      await screen.findByText(/Verifique a conexão com a API/)
    ).toBeInTheDocument()
    expect(screen.queryByText(REGRA_AUSENTE)).toBeNull()
  })

  it("a falha ao salvar mantém o texto na tela", async () => {
    const usuario = userEvent.setup()
    vi.stubGlobal(
      "fetch",
      vi.fn<typeof fetch>(async (entrada, init) => {
        const url = String(entrada)
        if (url.startsWith("/api/contagens")) return Response.json(CONTAGENS)
        if (init?.method === "PUT") return new Response("{}", { status: 500 })
        return Response.json(artigo())
      })
    )
    abrir("/painel/base/7")
    await aguardarFormulario()

    await usuario.type(screen.getByLabelText("Título"), " revisto")
    await usuario.click(screen.getByRole("button", { name: "Salvar" }))

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Não foi possível salvar a regra agora."
    )
    expect(screen.getByLabelText("Título")).toHaveValue(
      "Prazo de reembolso revisto"
    )
  })
})

describe("saída com texto não salvo", () => {
  it("Cancelar sem mudanças volta direto à lista", async () => {
    const usuario = userEvent.setup()
    servir()
    abrir("/painel/base/novo")

    await usuario.click(screen.getByRole("button", { name: "Cancelar" }))

    expect(screen.getByText("Lista da base")).toBeInTheDocument()
  })

  it("Cancelar com texto escrito pede confirmação", async () => {
    const usuario = userEvent.setup()
    servir()
    abrir("/painel/base/novo")

    await usuario.type(screen.getByLabelText("Título"), "Regra começada")
    await usuario.click(screen.getByRole("button", { name: "Cancelar" }))

    expect(screen.getByText(AVISO_DE_SAIDA)).toBeInTheDocument()
    expect(screen.queryByText("Lista da base")).toBeNull()
    // O foco vai para quem fica: sair é a opção que perde o texto.
    expect(
      screen.getByRole("button", { name: "Continuar editando" })
    ).toHaveFocus()
  })

  it("continuar editando devolve o texto", async () => {
    const usuario = userEvent.setup()
    servir()
    abrir("/painel/base/novo")

    await usuario.type(screen.getByLabelText("Título"), "Regra começada")
    await usuario.click(screen.getByRole("button", { name: "Cancelar" }))
    await usuario.click(
      screen.getByRole("button", { name: "Continuar editando" })
    )

    expect(screen.queryByText(AVISO_DE_SAIDA)).toBeNull()
    expect(screen.getByLabelText("Título")).toHaveValue("Regra começada")
  })

  it("sair sem salvar abandona o texto", async () => {
    const usuario = userEvent.setup()
    servir()
    abrir("/painel/base/novo")

    await usuario.type(screen.getByLabelText("Título"), "Regra começada")
    await usuario.click(screen.getByRole("button", { name: "Cancelar" }))
    await usuario.click(screen.getByRole("button", { name: "Sair sem salvar" }))

    expect(screen.getByText("Lista da base")).toBeInTheDocument()
  })

  it("o botão de voltar segue a mesma regra", async () => {
    const usuario = userEvent.setup()
    servir()
    abrir("/painel/base/7")
    await aguardarFormulario()

    await usuario.click(
      screen.getByRole("button", { name: "Voltar à base de conhecimento" })
    )
    expect(screen.getByText("Lista da base")).toBeInTheDocument()
  })

  it("o texto igual ao gravado não conta como mudança", async () => {
    const usuario = userEvent.setup()
    servir()
    abrir("/painel/base/7")
    await aguardarFormulario()

    await usuario.type(screen.getByLabelText("Título"), " ")
    await usuario.click(screen.getByRole("button", { name: "Cancelar" }))

    expect(screen.getByText("Lista da base")).toBeInTheDocument()
  })
})
