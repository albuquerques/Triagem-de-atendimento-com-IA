import { afterEach, describe, expect, it, vi } from "vitest"

import { ErroDaApi, esperaDoCabecalho } from "@/api/cliente"
import {
  SENHA_FALSA,
  USUARIO_FALSO,
  servirApiFalsa,
} from "@/testes/sessao-falsa"

import {
  ENDERECO_DO_PAINEL,
  buscarSessao,
  classificarFalhaDaEntrada,
  destinoSeguro,
  ehFaltaDeSessao,
  entrar,
  formatarEspera,
  sair,
} from "./sessao"

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("as três chamadas da sessão", () => {
  it("entra com usuário e senha no corpo, e lê só quem está na sessão", async () => {
    const api = servirApiFalsa({ comSessao: false })

    const sessao = await entrar({
      usuario: USUARIO_FALSO,
      senha: SENHA_FALSA,
    })

    expect(api.chamadasDe("/api/sessao")).toEqual([
      {
        url: "/api/sessao",
        metodo: "POST",
        corpo: { usuario: USUARIO_FALSO, senha: SENHA_FALSA },
      },
    ])
    // A falsa manda um `token` junto, e ele não entra no que a tela conhece: o
    // token mora no cookie HttpOnly, e nada aqui tem o que fazer com ele.
    expect(sessao).toEqual({ usuario: USUARIO_FALSO })
    expect(Object.keys(sessao)).toEqual(["usuario"])
  })

  it("pergunta quem está na sessão e recebe 401 quando não há nenhuma", async () => {
    servirApiFalsa({ comSessao: false })

    await expect(buscarSessao()).rejects.toMatchObject({
      name: "ErroDaApi",
      status: 401,
    })
  })

  it("sai com DELETE e aceita a resposta sem corpo", async () => {
    const api = servirApiFalsa()

    await expect(sair()).resolves.toBeUndefined()

    expect(api.chamadasDe("/api/sessao").map(({ metodo }) => metodo)).toEqual([
      "DELETE",
    ])
    expect(api.temSessao()).toBe(false)
  })

  it("não trata o 401 da própria entrada como sessão perdida", async () => {
    // Se tratasse, a tela de entrada mandaria a si mesma de volta para a
    // entrada a cada senha errada. Quem avisa é o cliente, e estas três
    // chamadas pedem para ficar de fora.
    const api = servirApiFalsa({
      comSessao: false,
      entrada: { tipo: "credencial" },
    })

    await expect(
      entrar({ usuario: USUARIO_FALSO, senha: "outra" })
    ).rejects.toMatchObject({ status: 401 })

    expect(api.chamadasDe("/api/sessao")).toHaveLength(1)
  })
})

describe("classificação da falha da entrada", () => {
  it("separa credencial, limite, servidor ocupado e rede", () => {
    expect(classificarFalhaDaEntrada(new ErroDaApi(401, "x"))).toEqual({
      tipo: "credencial",
    })
    expect(classificarFalhaDaEntrada(new ErroDaApi(429, "x", [], 900))).toEqual(
      { tipo: "tentativas", segundos: 900 }
    )
    expect(classificarFalhaDaEntrada(new ErroDaApi(503, "x", [], 3))).toEqual({
      tipo: "ocupado",
      segundos: 3,
    })
    expect(classificarFalhaDaEntrada(new TypeError("Failed to fetch"))).toEqual(
      {
        tipo: "rede",
      }
    )
  })

  it("trata qualquer outra resposta como falha de conexão, não como senha errada", () => {
    // Um 500 não é motivo para a pessoa desconfiar da senha que digitou.
    expect(classificarFalhaDaEntrada(new ErroDaApi(500, "x"))).toEqual({
      tipo: "rede",
    })
  })
})

describe("o que é falta de sessão", () => {
  it("só o 401", () => {
    expect(ehFaltaDeSessao(new ErroDaApi(401, "x"))).toBe(true)
    // As duas falhas que a tela não pode confundir com logout: a API caiu, e
    // ninguém sabe se a sessão ainda vale.
    expect(ehFaltaDeSessao(new ErroDaApi(500, "x"))).toBe(false)
    expect(ehFaltaDeSessao(new ErroDaApi(503, "x"))).toBe(false)
    expect(ehFaltaDeSessao(new TypeError("Failed to fetch"))).toBe(false)
    expect(ehFaltaDeSessao(undefined)).toBe(false)
  })
})

describe("Retry-After", () => {
  it("lê segundos", () => {
    expect(esperaDoCabecalho(new Headers({ "Retry-After": "900" }))).toBe(900)
  })

  it("lê data HTTP como segundos a partir de agora", () => {
    const daqui = new Date(Date.now() + 120_000).toUTCString()
    const lido = esperaDoCabecalho(new Headers({ "Retry-After": daqui }))

    expect(lido).not.toBeNull()
    expect(Math.abs((lido ?? 0) - 120)).toBeLessThanOrEqual(2)
  })

  it("devolve nulo sem cabeçalho ou com valor que não se entende", () => {
    expect(esperaDoCabecalho(new Headers())).toBeNull()
    expect(esperaDoCabecalho(new Headers({ "Retry-After": "" }))).toBeNull()
    expect(esperaDoCabecalho(new Headers({ "Retry-After": "logo" }))).toBeNull()
  })
})

describe("formatarEspera", () => {
  it("escreve segundos, minutos e os dois juntos", () => {
    expect(formatarEspera(0)).toBe("0 s")
    expect(formatarEspera(3)).toBe("3 s")
    expect(formatarEspera(59)).toBe("59 s")
    expect(formatarEspera(60)).toBe("1 min")
    expect(formatarEspera(900)).toBe("15 min")
    expect(formatarEspera(891)).toBe("14 min 51 s")
  })
})

describe("destino depois da entrada", () => {
  it("aceita caminho interno e recusa o resto", () => {
    expect(destinoSeguro("/painel/base?q=fatura")).toBe("/painel/base?q=fatura")
    expect(destinoSeguro("//outro.site")).toBe(ENDERECO_DO_PAINEL)
    expect(destinoSeguro("https://outro.site")).toBe(ENDERECO_DO_PAINEL)
    expect(destinoSeguro("/entrar")).toBe(ENDERECO_DO_PAINEL)
    expect(destinoSeguro(undefined)).toBe(ENDERECO_DO_PAINEL)
  })
})
