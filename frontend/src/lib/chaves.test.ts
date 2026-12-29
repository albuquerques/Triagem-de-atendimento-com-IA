import { afterEach, describe, expect, it, vi } from "vitest"

import { novaChave } from "./chaves"

/** O formato que a API exige: um UUID versão 4. */
const UUID =
  /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("chave de envio", () => {
  it("gera um UUID versão 4", () => {
    expect(novaChave()).toMatch(UUID)
  })

  it("não repete a chave", () => {
    const chaves = new Set(Array.from({ length: 50 }, () => novaChave()))

    expect(chaves.size).toBe(50)
  })

  it("monta o UUID por conta própria quando o navegador não oferece", () => {
    // Sem HTTPS nem localhost não há `randomUUID`, e um clique em Enviar não
    // pode falhar por falta de chave.
    vi.stubGlobal("crypto", {
      getRandomValues: (bytes: Uint8Array) => {
        bytes.fill(0xab)
        return bytes
      },
    })

    const chave = novaChave()

    expect(chave).toMatch(UUID)
    // A versão e a variante entram nos bits que a RFC 9562 reserva.
    expect(chave).toBe("abababab-abab-4bab-abab-abababababab")
  })

  it("funciona sem nenhuma fonte de aleatoriedade do navegador", () => {
    vi.stubGlobal("crypto", undefined)

    expect(novaChave()).toMatch(UUID)
  })
})
