import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter } from "react-router"
import { afterEach, describe, expect, it, vi } from "vitest"

import type { Artigo } from "@/api/artigos"
import type { ClassificacaoVigente } from "@/api/detalhe"

import {
  AVISO_DA_EDICAO,
  REGRA_EDITADA,
  RegrasDaSugestao,
  SEM_REGRA,
} from "./regras-da-sugestao"

const REGRA = {
  artigo_id: 4,
  titulo: "Prazo de reembolso",
  conteudo: "O reembolso integral vale por sete dias.",
}

function classificacao(
  mudancas: Partial<ClassificacaoVigente> = {}
): ClassificacaoVigente {
  return {
    origem: "ia",
    categoria: "financeiro",
    prioridade: "alta",
    assunto: "Cobrança em duplicidade",
    resposta_sugerida: "Vamos verificar a cobrança.",
    criado_em: "2026-12-01T12:05:00Z",
    regras: [],
    ...mudancas,
  }
}

function artigo(mudancas: Partial<Artigo> = {}): Artigo {
  return {
    id: REGRA.artigo_id,
    chave: null,
    titulo: REGRA.titulo,
    conteudo: REGRA.conteudo,
    categoria: "financeiro",
    ativo: true,
    criado_em: "2026-12-01T10:00:00Z",
    atualizado_em: "2026-12-01T10:00:00Z",
    ...mudancas,
  }
}

/** Responde pelo artigo atual de cada regra, que é com quem o texto da época é
 * comparado. */
function servir(atual: Artigo | null = artigo()) {
  const pedidos: string[] = []

  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(async (entrada) => {
      pedidos.push(String(entrada))
      if (atual === null) return new Response("{}", { status: 404 })
      return Response.json(atual)
    })
  )

  return pedidos
}

afterEach(() => {
  vi.unstubAllGlobals()
})

function abrir(vigente: ClassificacaoVigente | null) {
  render(
    <MemoryRouter>
      <RegrasDaSugestao classificacao={vigente} />
    </MemoryRouter>
  )
}

describe("regras que a sugestão usou", () => {
  it("lista as regras sob “Baseada em”", async () => {
    servir()
    abrir(classificacao({ regras: [REGRA] }))

    expect(screen.getByText("Baseada em")).toBeInTheDocument()
    expect(
      screen.getByRole("button", { name: /Prazo de reembolso/ })
    ).toBeInTheDocument()
    expect(screen.queryByText(SEM_REGRA)).toBeNull()
  })

  it("a regra abre e mostra o texto da época, com link para a base", async () => {
    const usuario = userEvent.setup()
    // A regra foi reescrita depois; o que a sugestão leu é o texto guardado.
    servir(artigo({ conteudo: "O reembolso integral vale por trinta dias." }))
    abrir(classificacao({ regras: [REGRA] }))

    const gatilho = screen.getByRole("button", { name: /Prazo de reembolso/ })
    expect(gatilho).toHaveAttribute("aria-expanded", "false")

    await usuario.click(gatilho)

    expect(gatilho).toHaveAttribute("aria-expanded", "true")
    expect(screen.getByText(REGRA.conteudo)).toBeInTheDocument()
    expect(
      screen.getByRole("link", { name: "Ver a regra na base" })
    ).toHaveAttribute("href", "/painel/base/4")
  })

  it("avisa quando a regra foi editada depois da sugestão", async () => {
    const usuario = userEvent.setup()
    servir(artigo({ conteudo: "O reembolso integral vale por trinta dias." }))
    abrir(classificacao({ regras: [REGRA] }))

    // O aviso aparece com a regra fechada: quem passa o olho precisa vê-lo.
    expect(await screen.findByText(REGRA_EDITADA)).toBeInTheDocument()

    await usuario.click(screen.getByRole("button", { name: /Prazo/ }))
    expect(screen.getByText(AVISO_DA_EDICAO)).toBeInTheDocument()
  })

  it("a regra intacta não ganha aviso", async () => {
    const pedidos = servir(artigo())
    abrir(classificacao({ regras: [REGRA] }))

    await waitFor(() => expect(pedidos).toContain("/api/artigos/4"))
    expect(screen.queryByText(REGRA_EDITADA)).toBeNull()
  })

  it("a regra que sumiu da base não vira aviso falso", async () => {
    const pedidos = servir(null)
    abrir(classificacao({ regras: [REGRA] }))

    await waitFor(() => expect(pedidos).toContain("/api/artigos/4"))
    expect(screen.queryByText(REGRA_EDITADA)).toBeNull()
    expect(
      screen.getByRole("button", { name: /Prazo de reembolso/ })
    ).toBeInTheDocument()
  })
})

describe("sugestão sem regra da empresa", () => {
  it("a classificação da IA diz que nenhuma regra foi usada", () => {
    servir()
    abrir(classificacao())

    expect(screen.getByText(SEM_REGRA)).toBeInTheDocument()
  })

  it("a classificação manual não diz nada: quem escreveu foi uma pessoa", () => {
    servir()
    abrir(classificacao({ origem: "manual" }))

    expect(screen.queryByText(SEM_REGRA)).toBeNull()
  })

  it("sem sugestão não há procedência a explicar", () => {
    servir()
    abrir(classificacao({ resposta_sugerida: null }))

    expect(screen.queryByText(SEM_REGRA)).toBeNull()
    expect(screen.queryByText("Baseada em")).toBeNull()
  })

  it("o ticket sem classificação não mostra o bloco", () => {
    servir()
    abrir(null)

    expect(screen.queryByText(SEM_REGRA)).toBeNull()
  })
})
