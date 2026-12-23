import { afterEach, describe, expect, it, vi } from "vitest"

import { contarCaracteres } from "@/lib/texto"

import { EMAIL_MAXIMO, MENSAGEM_MAXIMA, NOME_MAXIMO } from "./limites"
import {
  criarTicket,
  separarErrosDaApi,
  validarEnvio,
  type EnvioDeTicket,
} from "./tickets"

const ENVIO: EnvioDeTicket = {
  nome: "Ana Souza",
  email: "ana@exemplo.com",
  mensagem: "Minha fatura veio com valor errado.",
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("validação do envio", () => {
  it("aceita um envio completo", () => {
    expect(validarEnvio(ENVIO)).toEqual({})
  })

  it("aceita os campos no tamanho máximo", () => {
    expect(
      validarEnvio({
        nome: "n".repeat(NOME_MAXIMO),
        email: `${"a".repeat(EMAIL_MAXIMO - "@exemplo.com".length)}@exemplo.com`,
        mensagem: "m".repeat(MENSAGEM_MAXIMA),
      })
    ).toEqual({})
  })

  it("pede os campos em branco, inclusive só com espaço", () => {
    expect(validarEnvio({ nome: "   ", email: "", mensagem: "\n" })).toEqual({
      nome: "Informe o seu nome.",
      email: "Informe o seu e-mail.",
      mensagem: "Escreva a sua mensagem.",
    })
  })

  it("aponta o limite de cada campo", () => {
    const erros = validarEnvio({
      nome: "n".repeat(NOME_MAXIMO + 1),
      email: `${"a".repeat(EMAIL_MAXIMO)}@exemplo.com`,
      mensagem: "m".repeat(MENSAGEM_MAXIMA + 1),
    })

    expect(erros).toEqual({
      nome: `Use no máximo ${NOME_MAXIMO} caracteres.`,
      email: `Use no máximo ${EMAIL_MAXIMO} caracteres.`,
      mensagem: `Use no máximo ${MENSAGEM_MAXIMA} caracteres.`,
    })
  })

  it("conta pontos de código, como a API, e não unidades UTF-16", () => {
    // O emoji ocupa duas unidades UTF-16 e um ponto de código, que é o que o
    // `len` do Python conta do outro lado.
    expect(contarCaracteres("🙂")).toBe(1)
    expect("🙂".length).toBe(2)

    const noLimite = `${"m".repeat(MENSAGEM_MAXIMA - 1)}🙂`
    expect(validarEnvio({ ...ENVIO, mensagem: noLimite })).toEqual({})
    expect(validarEnvio({ ...ENVIO, mensagem: `m${noLimite}` }).mensagem).toBe(
      `Use no máximo ${MENSAGEM_MAXIMA} caracteres.`
    )
  })

  it("mede o texto sem o espaço das extremidades, como o envio", () => {
    const mensagem = `  ${"m".repeat(MENSAGEM_MAXIMA)}  `

    expect(validarEnvio({ ...ENVIO, mensagem })).toEqual({})
  })

  it("recusa um e-mail sem arroba ou sem domínio", () => {
    for (const email of ["ana", "ana@exemplo", "ana exemplo@teste.com"]) {
      expect(validarEnvio({ ...ENVIO, email }).email).toBe(
        "Informe um e-mail válido, como nome@exemplo.com."
      )
    }
  })
})

describe("erros devolvidos pela API", () => {
  it("separa os erros dos campos da tela dos demais", () => {
    const { campos, gerais } = separarErrosDaApi([
      { campo: "email", mensagem: "Informe o seu e-mail." },
      { campo: "status", mensagem: "Campo não esperado neste envio." },
    ])

    expect(campos).toEqual({ email: "Informe o seu e-mail." })
    expect(gerais).toEqual(["Campo não esperado neste envio."])
  })
})

describe("criação do ticket", () => {
  it("envia os campos em JSON e devolve a confirmação", async () => {
    const criado = {
      id: 7,
      status: "pendente",
      criado_em: "2026-01-01T00:00:00Z",
    }
    const fetchFalso = vi.fn<typeof fetch>(
      async () => new Response(JSON.stringify(criado), { status: 201 })
    )
    vi.stubGlobal("fetch", fetchFalso)

    await expect(criarTicket(ENVIO)).resolves.toEqual(criado)

    const [caminho, init] = fetchFalso.mock.calls[0]
    expect(caminho).toBe("/api/tickets")
    expect(init?.method).toBe("POST")
    expect(JSON.parse(String(init?.body))).toEqual(ENVIO)
  })

  it("descarta o espaço em volta dos campos antes de enviar", async () => {
    const fetchFalso = vi.fn<typeof fetch>(
      async () =>
        new Response(
          JSON.stringify({
            id: 1,
            status: "pendente",
            criado_em: "2026-01-01T00:00:00Z",
          }),
          { status: 201 }
        )
    )
    vi.stubGlobal("fetch", fetchFalso)

    await criarTicket({
      nome: "  Ana Souza  ",
      email: " ana@exemplo.com ",
      mensagem: "  Minha fatura veio com valor errado.  ",
    })

    expect(JSON.parse(String(fetchFalso.mock.calls[0][1]?.body))).toEqual(ENVIO)
  })
})
