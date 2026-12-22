import { describe, expect, it } from "vitest"

import {
  FILTROS_PADRAO,
  TODOS,
  consultaDaApi,
  filtrosDaUrl,
  temFiltroAlemDoPadrao,
  urlDosFiltros,
  type Filtros,
} from "./painel"

const COMBINADO: Filtros = {
  resolucao: "resolvidos",
  status: "classificado",
  categoria: "financeiro",
  prioridade: "alta",
}

describe("filtros na URL", () => {
  it("usa Abertos e nenhum recorte quando a URL vem vazia", () => {
    expect(filtrosDaUrl(new URLSearchParams())).toEqual(FILTROS_PADRAO)
  })

  it("lê os quatro filtros da URL", () => {
    const parametros = new URLSearchParams(
      "resolucao=resolvidos&status=classificado&categoria=financeiro&prioridade=alta"
    )

    expect(filtrosDaUrl(parametros)).toEqual(COMBINADO)
  })

  it("ignora um valor desconhecido em vez de quebrar a tela", () => {
    const parametros = new URLSearchParams(
      "resolucao=abertas&status=arquivado&categoria=suporte&prioridade=urgente"
    )

    expect(filtrosDaUrl(parametros)).toEqual(FILTROS_PADRAO)
  })

  it("deixa fora da URL o que está no padrão", () => {
    expect(urlDosFiltros(FILTROS_PADRAO).toString()).toBe("")
    expect(
      urlDosFiltros({ ...FILTROS_PADRAO, prioridade: "alta" }).toString()
    ).toBe("prioridade=alta")
  })

  it("vai e volta sem perder o recorte", () => {
    expect(filtrosDaUrl(urlDosFiltros(COMBINADO))).toEqual(COMBINADO)
  })

  it("reconhece quando há filtro além do padrão", () => {
    expect(temFiltroAlemDoPadrao(FILTROS_PADRAO)).toBe(false)
    expect(
      temFiltroAlemDoPadrao({ ...FILTROS_PADRAO, status: "pendente" })
    ).toBe(true)
    expect(
      temFiltroAlemDoPadrao({ ...FILTROS_PADRAO, resolucao: "todos" })
    ).toBe(true)
  })
})

describe("consulta enviada à API", () => {
  it("sempre leva a resolução, inclusive o padrão", () => {
    expect(consultaDaApi(FILTROS_PADRAO)).toBe("resolucao=abertos")
  })

  it("leva só os filtros com recorte", () => {
    expect(consultaDaApi(COMBINADO)).toBe(
      "resolucao=resolvidos&status=classificado&categoria=financeiro&prioridade=alta"
    )
  })

  it("omite o filtro em todos", () => {
    expect(
      consultaDaApi({ ...COMBINADO, categoria: TODOS, prioridade: TODOS })
    ).toBe("resolucao=resolvidos&status=classificado")
  })
})
