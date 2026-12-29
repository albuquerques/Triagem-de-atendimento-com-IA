import { afterEach, describe, expect, it, vi } from "vitest"

import { ASSUNTO_MAXIMO, RESPOSTA_MAXIMA } from "./limites"
import { TEXTO_MAXIMO } from "./limites"
import {
  aceitaMensagem,
  classificarTicket,
  enderecoDeResposta,
  entregaIncerta,
  enviarMensagem,
  reabrirTicket,
  reenviarMensagem,
  resolverTicket,
  respondePorEmail,
  separarErrosDaApi,
  validarClassificacao,
  validarMensagem,
  type EnvioDeClassificacao,
  type MensagemDaConversa,
  type TicketDetalhado,
} from "./detalhe"

const ENVIO: EnvioDeClassificacao = {
  categoria: "cancelamento",
  prioridade: "media",
  assunto: "Pedido de cancelamento",
  resposta_sugerida: "Vamos cuidar do cancelamento hoje.",
}

/** O ticket do formulário, que é o que tem endereço de e-mail garantido. */
function ticket(
  mudancas: Partial<TicketDetalhado> = {}
): TicketDetalhado & { email: string } {
  const base: TicketDetalhado = {
    id: 7,
    nome: "Ana Souza",
    email: "ana@exemplo.com",
    mensagem: "Minha fatura veio com valor errado.",
    canal: "formulario",
    status: "classificado",
    criado_em: "2026-12-01T12:00:00Z",
    resolvido_em: null,
    conversa: [
      {
        id: 1,
        autor: "cliente",
        texto: "Minha fatura veio com valor errado.",
        criado_em: "2026-12-01T12:00:00Z",
        envio: null,
      },
    ],
    classificacao: {
      origem: "ia",
      categoria: "financeiro",
      prioridade: "alta",
      assunto: "Cobrança em duplicidade",
      resposta_sugerida: "Vamos verificar a cobrança.",
      criado_em: "2026-12-01T12:05:00Z",
      regras: [],
    },
    ...mudancas,
  }

  return { ...base, email: base.email ?? "ana@exemplo.com" }
}

function noTelegram(mudancas: Partial<TicketDetalhado> = {}): TicketDetalhado {
  return { ...ticket(), canal: "telegram", email: null, ...mudancas }
}

function mensagem(
  mudancas: Partial<MensagemDaConversa> = {}
): MensagemDaConversa {
  return {
    id: 2,
    autor: "atendente",
    texto: "Vamos verificar a cobrança.",
    criado_em: "2026-12-01T12:10:00Z",
    envio: { estado: "pendente", tentativas: 0, erro: null },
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

describe("resposta pelo Telegram", () => {
  it("só o Telegram em aberto aceita mensagem pelo sistema", () => {
    expect(aceitaMensagem(noTelegram())).toBe(true)
    expect(
      aceitaMensagem(noTelegram({ resolvido_em: "2026-12-02T09:00:00Z" }))
    ).toBe(false)
    expect(aceitaMensagem(ticket())).toBe(false)
  })

  it("só o formulário com endereço responde por e-mail", () => {
    expect(respondePorEmail(ticket())).toBe(true)
    expect(respondePorEmail(noTelegram())).toBe(false)
    // No Telegram a resposta sai pelo próprio Telegram, mesmo com endereço.
    expect(respondePorEmail(noTelegram({ email: "ana@exemplo.com" }))).toBe(
      false
    )
  })

  it("pede o texto e aplica o limite do Telegram", () => {
    expect(validarMensagem("Vamos verificar.")).toBe(null)
    expect(validarMensagem("   ")).toBe("Escreva a resposta antes de enviar.")
    expect(validarMensagem("a".repeat(TEXTO_MAXIMO))).toBe(null)
    expect(validarMensagem("a".repeat(TEXTO_MAXIMO + 1))).toBe(
      `Use no máximo ${TEXTO_MAXIMO} caracteres.`
    )
  })

  it("envia o texto aparado com a chave da tela", async () => {
    const chamadas = servir(noTelegram())
    const chave = "6b1f2c7e-9a2b-4d1f-8f3a-2c5d7e9a1b3c"

    await enviarMensagem("7", "  Vamos verificar.  ", chave)

    const [chamada] = chamadas
    expect(chamada.url).toBe("/api/tickets/7/mensagens")
    expect(chamada.init?.method).toBe("POST")
    expect(JSON.parse(String(chamada.init?.body))).toEqual({
      texto: "Vamos verificar.",
      chave,
    })
  })

  it("reenvia pela rota da própria mensagem", async () => {
    const chamadas = servir(noTelegram())

    await reenviarMensagem("7", 42)

    expect(chamadas[0].url).toBe("/api/tickets/7/mensagens/42/reenvio")
    expect(chamadas[0].init?.method).toBe("POST")
  })

  it("reconhece a entrega incerta pelo erro da T17", () => {
    expect(
      entregaIncerta(
        mensagem({
          envio: {
            estado: "falhou",
            tentativas: 1,
            erro: "Resultado incerto: a mensagem pode ter sido entregue.",
          },
        }).envio
      )
    ).toBe(true)
    expect(
      entregaIncerta({
        estado: "falhou",
        tentativas: 3,
        erro: "O cliente bloqueou o bot.",
      })
    ).toBe(false)
    expect(entregaIncerta(null)).toBe(false)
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
