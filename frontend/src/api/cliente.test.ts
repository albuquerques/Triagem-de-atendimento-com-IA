import { afterEach, describe, expect, it, vi } from "vitest"

import { BASE_DA_API, ErroDaApi, pedirJson } from "./cliente"

function responderOk() {
  const fetchFalso = vi.fn<typeof fetch>(
    async () => new Response(JSON.stringify({ status: "ok" }), { status: 200 })
  )
  vi.stubGlobal("fetch", fetchFalso)
  return fetchFalso
}

function cabecalhosEnviados(fetchFalso: ReturnType<typeof responderOk>) {
  return new Headers(fetchFalso.mock.calls[0][1]?.headers)
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("cliente da API", () => {
  it("chama a API sob /api e devolve o JSON", async () => {
    const fetchFalso = responderOk()

    await expect(pedirJson("/saude")).resolves.toEqual({ status: "ok" })
    expect(fetchFalso.mock.calls[0][0]).toBe(`${BASE_DA_API}/saude`)
    expect(cabecalhosEnviados(fetchFalso).get("Content-Type")).toBe(
      "application/json"
    )
  })

  it("transforma uma resposta de erro em ErroDaApi", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("", { status: 503 }))
    )

    await expect(pedirJson("/saude")).rejects.toThrowError(ErroDaApi)
  })

  it("mantém o status quando a resposta de erro não traz JSON", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("", { status: 503 }))
    )

    await expect(pedirJson("/saude")).rejects.toMatchObject({
      status: 503,
      message: "A API respondeu 503.",
      erros: [],
    })
  })

  it("traz o detalhe e os erros por campo de uma resposta 422", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(
        async () =>
          new Response(
            JSON.stringify({
              detail: "Confira os dados do formulário.",
              erros: [{ campo: "nome", mensagem: "Informe o seu nome." }],
            }),
            { status: 422 }
          )
      )
    )

    await expect(pedirJson("/tickets")).rejects.toMatchObject({
      status: 422,
      message: "Confira os dados do formulário.",
      erros: [{ campo: "nome", mensagem: "Informe o seu nome." }],
    })
  })

  it("descarta erros fora do formato de campo e mensagem", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(
        async () =>
          new Response(JSON.stringify({ detail: 7, erros: "nenhum" }), {
            status: 400,
          })
      )
    )

    await expect(pedirJson("/tickets")).rejects.toMatchObject({
      status: 400,
      message: "A API respondeu 400.",
      erros: [],
    })
  })

  it("preserva cabeçalhos enviados como Headers", async () => {
    const fetchFalso = responderOk()

    await pedirJson("/saude", {
      headers: new Headers({ "x-request-id": "abc" }),
    })

    const enviados = cabecalhosEnviados(fetchFalso)
    expect(enviados.get("x-request-id")).toBe("abc")
    expect(enviados.get("Content-Type")).toBe("application/json")
  })

  it("preserva cabeçalhos enviados como lista de pares", async () => {
    const fetchFalso = responderOk()

    await pedirJson("/saude", { headers: [["x-request-id", "abc"]] })

    expect(cabecalhosEnviados(fetchFalso).get("x-request-id")).toBe("abc")
  })

  it("respeita o tipo de conteúdo informado por quem chama", async () => {
    const fetchFalso = responderOk()

    await pedirJson("/saude", { headers: { "Content-Type": "text/plain" } })

    expect(cabecalhosEnviados(fetchFalso).get("Content-Type")).toBe(
      "text/plain"
    )
  })
})
