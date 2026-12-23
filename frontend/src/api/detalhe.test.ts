import { afterEach, describe, expect, it, vi } from "vitest"

import { ASSUNTO_MAXIMO, RESPOSTA_MAXIMA } from "./limites"
import {
  classificarTicket,
  enderecoDeResposta,
  reabrirTicket,
  resolverTicket,
  separarErrosDaApi,
  validarClassificacao,
  type EnvioDeClassificacao,
  type TicketDetalhado,
} from "./detalhe"

const ENVIO: EnvioDeClassificacao = {
  categoria: "cancelamento",
  prioridade: "media",
  assunto: "Pedido de cancelamento",
  resposta_sugerida: "Vamos cuidar do cancelamento hoje.",
}

function ticket(mudancas: Partial<TicketDetalhado> = {}): TicketDetalhado {
  return {
    id: 7,
    nome: "Ana Souza",
    email: "ana@exemplo.com",
    mensagem: "Minha fatura veio com valor errado.",
    status: "classificado",
    criado_em: "2026-12-01T12:00:00Z",
    resolvido_em: null,
    classificacao: {
      origem: "ia",
      categoria: "financeiro",
      prioridade: "alta",
      assunto: "Cobrança em duplicidade",
      resposta_sugerida: "Vamos verificar a cobrança.",
      criado_em: "2026-12-01T12:05:00Z",
    },
    ...mudancas,
  }
}

/** Responde a qualquer chamada com o ticket e guarda o que foi pedido. */
function servir(resposta: TicketDetalhado = ticket()) {
  const chamadas: { url: string; init?: RequestInit }[] = []

  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(async (entrada, init) => {
      chamadas.push({ url: String(entrada), init })
      return new Response(JSON.stringify(resposta), { status: 200 })
    })
  )

  return chamadas
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("validação da classificação manual", () => {
  it("aceita um envio completo", () => {
    expect(validarClassificacao(ENVIO)).toEqual({})
  })

  it("aceita um envio sem sugestão de resposta", () => {
    expect(
      validarClassificacao({ ...ENVIO, resposta_sugerida: "   " })
    ).toEqual({})
  })

  it("pede o assunto quando ele fica em branco", () => {
    expect(validarClassificacao({ ...ENVIO, assunto: "   " })).toEqual({
      assunto: "Escreva o assunto do ticket.",
    })
  })

  it("aplica os mesmos limites da API", () => {
    expect(
      validarClassificacao({ ...ENVIO, assunto: "a".repeat(ASSUNTO_MAXIMO) })
    ).toEqual({})
    expect(
      validarClassificacao({
        ...ENVIO,
        assunto: "a".repeat(ASSUNTO_MAXIMO + 1),
      }).assunto
    ).toBe(`Use no máximo ${ASSUNTO_MAXIMO} caracteres.`)
    expect(
      validarClassificacao({
        ...ENVIO,
        resposta_sugerida: "r".repeat(RESPOSTA_MAXIMA + 1),
      }).resposta_sugerida
    ).toBe(`Use no máximo ${RESPOSTA_MAXIMA} caracteres.`)
  })

  it("separa os erros da API por campo", () => {
    expect(
      separarErrosDaApi([
        { campo: "assunto", mensagem: "Escreva o assunto do ticket." },
        { campo: "", mensagem: "Confira os dados." },
      ])
    ).toEqual({
      campos: { assunto: "Escreva o assunto do ticket." },
      gerais: ["Confira os dados."],
    })
  })
})

describe("chamadas do detalhe", () => {
  it("envia a classificação com o texto já aparado", async () => {
    const chamadas = servir()

    await classificarTicket("7", {
      ...ENVIO,
      assunto: "  Pedido de cancelamento  ",
      resposta_sugerida: "  Vamos cuidar disso.  ",
    })

    const [chamada] = chamadas
    expect(chamada.url).toBe("/api/tickets/7/classificacao")
    expect(chamada.init?.method).toBe("POST")
    expect(JSON.parse(String(chamada.init?.body))).toEqual({
      categoria: "cancelamento",
      prioridade: "media",
      assunto: "Pedido de cancelamento",
      resposta_sugerida: "Vamos cuidar disso.",
    })
  })

  it("manda nulo quando não há sugestão para gravar", async () => {
    const chamadas = servir()

    await classificarTicket("7", { ...ENVIO, resposta_sugerida: "   " })

    expect(JSON.parse(String(chamadas[0].init?.body)).resposta_sugerida).toBe(
      null
    )
  })

  it("resolve com POST e reabre com DELETE no mesmo caminho", async () => {
    const chamadas = servir()

    await resolverTicket("7")
    await reabrirTicket("7")

    expect(chamadas.map(({ url, init }) => [url, init?.method])).toEqual([
      ["/api/tickets/7/resolucao", "POST"],
      ["/api/tickets/7/resolucao", "DELETE"],
    ])
  })
})

describe("endereço de resposta por e-mail", () => {
  it("leva destinatário, assunto e sugestão", () => {
    const endereco = new URL(enderecoDeResposta(ticket()))
    const parametros = new URLSearchParams(endereco.search)

    expect(endereco.pathname).toBe("ana@exemplo.com")
    expect(parametros.get("subject")).toBe(
      "Atendimento 7 — Cobrança em duplicidade"
    )
    expect(parametros.get("body")).toBe("Vamos verificar a cobrança.")
  })

  it("mantém o @ literal e codifica as duas partes do endereço", () => {
    // A RFC 6068 §2 trata o `@` como separador do `addr-spec`: codificá-lo
    // deixaria o endereço inválido. O `+` da caixa continua codificado.
    const endereco = enderecoDeResposta(
      ticket({ email: "ana+suporte@exemplo.com.br" })
    )

    expect(endereco.startsWith("mailto:ana%2Bsuporte@exemplo.com.br?")).toBe(
      true
    )
    expect(endereco).not.toContain("%40")
    // O `@` fica fora do trecho codificado, então ainda separa caixa e domínio.
    expect(new URL(endereco).pathname.split("@")).toEqual([
      "ana%2Bsuporte",
      "exemplo.com.br",
    ])
  })

  it("reduz a quebra de linha do assunto a um espaço", () => {
    // A RFC 6068 §5 deixa a quebra de linha só para o corpo: um cabeçalho é de
    // uma linha. A API apara as pontas do assunto, mas aceita quebra no meio.
    const endereco = enderecoDeResposta(
      ticket({
        classificacao: {
          ...ticket().classificacao!,
          assunto: "Cobrança em duplicidade\r\nna assinatura anual",
        },
      })
    )
    const assunto = endereco.split("?")[1].split("&")[0]

    expect(assunto).not.toContain("%0D")
    expect(assunto).not.toContain("%0A")
    expect(new URLSearchParams(new URL(endereco).search).get("subject")).toBe(
      "Atendimento 7 — Cobrança em duplicidade na assinatura anual"
    )
  })

  it("codifica a quebra de linha do corpo como CRLF", () => {
    // A RFC 6068 §5 exige CRLF no corpo; a API guarda o texto com `\n`.
    const endereco = enderecoDeResposta(
      ticket({
        classificacao: {
          ...ticket().classificacao!,
          resposta_sugerida: "Olá, Ana.\n\nJá cancelamos a cobrança.",
        },
      })
    )

    expect(endereco).toContain("body=Ol%C3%A1%2C%20Ana.%0D%0A%0D%0AJ%C3%A1")
    // Nenhum %0A solto: toda quebra vai acompanhada do retorno.
    expect(endereco.split("%0A")).toHaveLength(endereco.split("%0D%0A").length)
    expect(new URLSearchParams(new URL(endereco).search).get("body")).toBe(
      "Olá, Ana.\r\n\r\nJá cancelamos a cobrança."
    )
  })

  it("não duplica o retorno de um texto que já vem com CRLF", () => {
    const endereco = enderecoDeResposta(
      ticket({
        classificacao: {
          ...ticket().classificacao!,
          resposta_sugerida: "Primeira linha.\r\nSegunda linha.",
        },
      })
    )

    expect(endereco).toContain("%0D%0A")
    expect(endereco).not.toContain("%0D%0D")
  })

  it("usa só o número do ticket quando não há classificação", () => {
    const endereco = enderecoDeResposta(ticket({ classificacao: null }))
    const parametros = new URLSearchParams(new URL(endereco).search)

    expect(parametros.get("subject")).toBe("Atendimento 7")
    expect(parametros.get("body")).toBe("")
  })
})
