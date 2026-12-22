import { afterEach, describe, expect, it, vi } from "vitest"

import { BASE_DA_API, ErroDaApi, pedirJson } from "./cliente"

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("cliente da API", () => {
  it("chama a API sob /api e devolve o JSON", async () => {
    const fetchFalso = vi.fn<typeof fetch>(
      async () => new Response(JSON.stringify({ status: "ok" }), { status: 200 })
    )
    vi.stubGlobal("fetch", fetchFalso)

    await expect(pedirJson("/saude")).resolves.toEqual({ status: "ok" })
    expect(fetchFalso.mock.calls[0][0]).toBe(`${BASE_DA_API}/saude`)
  })

  it("transforma uma resposta de erro em ErroDaApi", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("", { status: 503 }))
    )

    await expect(pedirJson("/saude")).rejects.toThrowError(ErroDaApi)
  })
})
