import { afterEach, describe, expect, it, vi } from "vitest"

import {
  CONTEUDO_DE_ARTIGO_MAXIMO,
  TITULO_DE_ARTIGO_MAXIMO,
} from "@/api/limites"
import { TODOS } from "@/api/painel"

import {
  FILTROS_DA_BASE_PADRAO,
  SEM_CATEGORIA,
  ativarArtigo,
  consultaDaBase,
  criarArtigo,
  desativarArtigo,
  editarArtigo,
  filtrarArtigos,
  filtrosDaBaseDaUrl,
  listarArtigos,
  temRecorteDaBase,
  urlDaBase,
  validarArtigo,
  type Artigo,
  type EnvioDeArtigo,
  type FiltrosDaBase,
} from "./artigos"

function artigo(mudancas: Partial<Artigo> = {}): Artigo {
  return {
    id: 1,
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

const ENVIO: EnvioDeArtigo = {
  titulo: "Prazo de reembolso",
  conteudo: "O reembolso integral vale por sete dias.",
  categoria: "financeiro",
}

function filtros(mudancas: Partial<FiltrosDaBase> = {}): FiltrosDaBase {
  return { ...FILTROS_DA_BASE_PADRAO, ...mudancas }
}

type Chamada = { url: string; init?: RequestInit }

function servir(resposta: unknown = artigo()) {
  const chamadas: Chamada[] = []

  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(async (entrada, init) => {
      chamadas.push({ url: String(entrada), init })
      return Response.json(resposta)
    })
  )

  return chamadas
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("recorte da base na URL", () => {
  it("sem parâmetros, mostra a base inteira", () => {
    expect(filtrosDaBaseDaUrl(new URLSearchParams())).toEqual(
      FILTROS_DA_BASE_PADRAO
    )
  })

  it("lê estado, categoria e busca", () => {
    expect(
      filtrosDaBaseDaUrl(
        new URLSearchParams("estado=inativos&categoria=financeiro&q=prazo")
      )
    ).toEqual({ estado: "inativos", categoria: "financeiro", q: "prazo" })
  })

  it("aceita o recorte das regras sem categoria", () => {
    expect(
      filtrosDaBaseDaUrl(new URLSearchParams(`categoria=${SEM_CATEGORIA}`))
        .categoria
    ).toBe(SEM_CATEGORIA)
  })

  it("um valor desconhecido cai no padrão em vez de virar erro", () => {
    expect(
      filtrosDaBaseDaUrl(new URLSearchParams("estado=talvez&categoria=outra"))
    ).toEqual(FILTROS_DA_BASE_PADRAO)
  })

  it("só o que difere do padrão entra na URL", () => {
    expect(urlDaBase(FILTROS_DA_BASE_PADRAO).toString()).toBe("")
    expect(urlDaBase(filtros({ estado: "ativos", q: "  " })).toString()).toBe(
      "estado=ativos"
    )
  })

  it("há recorte quando o estado, a categoria ou a busca mudam", () => {
    expect(temRecorteDaBase(FILTROS_DA_BASE_PADRAO)).toBe(false)
    expect(temRecorteDaBase(filtros({ estado: "inativos" }))).toBe(true)
    expect(temRecorteDaBase(filtros({ q: "prazo" }))).toBe(true)
  })
})

describe("consulta à API", () => {
  it("a base inteira não leva parâmetro", async () => {
    expect(consultaDaBase(FILTROS_DA_BASE_PADRAO)).toBe("")

    const chamadas = servir([artigo()])
    await listarArtigos(FILTROS_DA_BASE_PADRAO)

    expect(chamadas[0].url).toBe("/api/artigos")
  })

  it("o estado vira o recorte que a API sabe fazer", async () => {
    const chamadas = servir([artigo()])
    await listarArtigos(filtros({ estado: "ativos" }))
    await listarArtigos(filtros({ estado: "inativos" }))

    expect(chamadas[0].url).toBe("/api/artigos?ativo=true")
    expect(chamadas[1].url).toBe("/api/artigos?ativo=false")
  })

  it("a categoria e a busca não vão à API", async () => {
    const chamadas = servir([artigo()])
    await listarArtigos(filtros({ categoria: "financeiro", q: "prazo" }))

    expect(chamadas[0].url).toBe("/api/artigos")
  })
})

describe("filtro sobre a lista já carregada", () => {
  const lista = [
    artigo({ id: 1, titulo: "Prazo de reembolso", categoria: "financeiro" }),
    artigo({
      id: 2,
      titulo: "Senha esquecida",
      conteudo: "Oriente o cliente a usar o link de recuperação.",
      categoria: "acesso_conta",
    }),
    artigo({
      id: 3,
      titulo: "Horário de atendimento",
      conteudo: "Das 9h às 18h, de segunda a sexta.",
      categoria: null,
    }),
  ]

  it("sem recorte, devolve tudo", () => {
    expect(filtrarArtigos(lista, FILTROS_DA_BASE_PADRAO)).toHaveLength(3)
  })

  it("filtra por categoria", () => {
    expect(
      filtrarArtigos(lista, filtros({ categoria: "acesso_conta" })).map(
        (item) => item.id
      )
    ).toEqual([2])
  })

  it("filtra as regras que valem para qualquer categoria", () => {
    expect(
      filtrarArtigos(lista, filtros({ categoria: SEM_CATEGORIA })).map(
        (item) => item.id
      )
    ).toEqual([3])
  })

  it("busca no título e no texto, sem acento e sem caixa", () => {
    expect(
      filtrarArtigos(lista, filtros({ q: "REEMBOLSO" })).map((i) => i.id)
    ).toEqual([1])
    expect(
      filtrarArtigos(lista, filtros({ q: "recuperacao" })).map((i) => i.id)
    ).toEqual([2])
    expect(
      filtrarArtigos(lista, filtros({ q: "horario" })).map((i) => i.id)
    ).toEqual([3])
  })

  it("a busca e a categoria valem juntas", () => {
    expect(
      filtrarArtigos(lista, filtros({ categoria: "financeiro", q: "senha" }))
    ).toEqual([])
  })
})

describe("validação do artigo", () => {
  it("aceita o que está dentro dos limites", () => {
    expect(validarArtigo(ENVIO)).toEqual({})
  })

  it("pede o título e o texto", () => {
    expect(validarArtigo({ ...ENVIO, titulo: "   ", conteudo: "" })).toEqual({
      titulo: "Escreva o título da regra.",
      conteudo: "Escreva o texto da regra.",
    })
  })

  it("avisa quando o texto passa do limite da API", () => {
    expect(
      validarArtigo({ ...ENVIO, titulo: "t".repeat(TITULO_DE_ARTIGO_MAXIMO) })
        .titulo
    ).toBeUndefined()
    expect(
      validarArtigo({
        ...ENVIO,
        titulo: "t".repeat(TITULO_DE_ARTIGO_MAXIMO + 1),
      }).titulo
    ).toBe(`Use no máximo ${TITULO_DE_ARTIGO_MAXIMO} caracteres.`)
    expect(
      validarArtigo({
        ...ENVIO,
        conteudo: "c".repeat(CONTEUDO_DE_ARTIGO_MAXIMO + 1),
      }).conteudo
    ).toBe(`Use no máximo ${CONTEUDO_DE_ARTIGO_MAXIMO} caracteres.`)
  })

  it("conta pontos de código, como a API", () => {
    expect(
      validarArtigo({ ...ENVIO, titulo: "🙂".repeat(TITULO_DE_ARTIGO_MAXIMO) })
        .titulo
    ).toBeUndefined()
  })
})

describe("envio do artigo", () => {
  it("cria com o texto já aparado", async () => {
    const chamadas = servir()
    await criarArtigo({ ...ENVIO, titulo: "  Prazo de reembolso  " })

    expect(chamadas[0].url).toBe("/api/artigos")
    expect(chamadas[0].init?.method).toBe("POST")
    expect(JSON.parse(String(chamadas[0].init?.body))).toEqual({
      titulo: "Prazo de reembolso",
      conteudo: ENVIO.conteudo,
      categoria: "financeiro",
    })
  })

  it("a regra sem categoria vai com nulo", async () => {
    const chamadas = servir()
    await criarArtigo({ ...ENVIO, categoria: null })

    expect(JSON.parse(String(chamadas[0].init?.body)).categoria).toBeNull()
  })

  it("edita pelo id, com PUT", async () => {
    const chamadas = servir()
    await editarArtigo(7, ENVIO)

    expect(chamadas[0].url).toBe("/api/artigos/7")
    expect(chamadas[0].init?.method).toBe("PUT")
  })

  it("ativa e desativa pela própria rota, sem exclusão", async () => {
    const chamadas = servir()
    await ativarArtigo(7)
    await desativarArtigo(7)

    expect(chamadas[0]).toMatchObject({ url: "/api/artigos/7/ativacao" })
    expect(chamadas[0].init?.method).toBe("POST")
    expect(chamadas[1]).toMatchObject({ url: "/api/artigos/7/ativacao" })
    expect(chamadas[1].init?.method).toBe("DELETE")
  })
})

describe("recorte sem estado", () => {
  it("o padrão não recorta nada", () => {
    expect(FILTROS_DA_BASE_PADRAO.estado).toBe(TODOS)
    expect(FILTROS_DA_BASE_PADRAO.categoria).toBe(TODOS)
  })
})
