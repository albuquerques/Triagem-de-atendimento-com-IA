import { describe, expect, it } from "vitest"

import {
  PERIODO_PADRAO,
  cidadeDoFuso,
  formatarDiaDoFuso,
  formatarDuracao,
  intervaloDoPeriodo,
  periodoDaUrl,
  ultimoDiaIncluido,
  urlDoPeriodo,
} from "@/api/indicadores"
import { INDICADORES_DO_CONTRATO } from "@/testes/indicadores-falsos"

describe("período na URL", () => {
  it.each([
    ["7", 7],
    ["30", 30],
    ["90", 90],
  ])("aceita o período %s", (texto, esperado) => {
    expect(periodoDaUrl(new URLSearchParams({ periodo: texto }))).toBe(esperado)
  })

  it.each([["15"], ["abc"], [""], ["0"]])(
    "um valor desconhecido (%s) cai no padrão",
    (texto) => {
      expect(periodoDaUrl(new URLSearchParams({ periodo: texto }))).toBe(
        PERIODO_PADRAO
      )
    }
  )

  it("sem parâmetro nenhum vale o padrão", () => {
    expect(periodoDaUrl(new URLSearchParams())).toBe(PERIODO_PADRAO)
  })

  it("só o que difere do padrão entra na URL", () => {
    expect(urlDoPeriodo(PERIODO_PADRAO).toString()).toBe("")
    expect(urlDoPeriodo(7).toString()).toBe("periodo=7")
    expect(urlDoPeriodo(90).toString()).toBe("periodo=90")
  })
})

describe("duração por extenso", () => {
  it.each([
    [0, "menos de 1 min"],
    [59, "menos de 1 min"],
    [60, "1 min"],
    [3540, "59 min"],
    [3600, "1 h"],
    // O exemplo do contrato.
    [7380, "2 h 3 min"],
    [86_400, "1 dia"],
    [90_000, "1 dia 1 h"],
    [259_200, "3 dias"],
  ])("%i segundos viram %s", (segundos, esperado) => {
    expect(formatarDuracao(segundos)).toBe(esperado)
  })
})

describe("intervalo do período", () => {
  it("formata o dia no fuso em que a rota contou, e não no de quem olha", () => {
    // 22h de 29/12 em Fortaleza ainda é dia 29, embora já seja dia 30 em UTC.
    expect(formatarDiaDoFuso("2026-12-30T01:00:00Z", "America/Fortaleza")).toBe(
      "29/12"
    )
  })

  it("um fuso que o navegador não conhece não quebra a tela", () => {
    expect(formatarDiaDoFuso("2026-12-29T15:00:00Z", "Marte/Olympus")).toMatch(
      /^\d{2}\/\d{2}$/
    )
  })

  it("o fim é exclusivo, então o último dia incluído é o anterior", () => {
    expect(
      formatarDiaDoFuso(
        ultimoDiaIncluido("2026-12-30T00:00:00-03:00"),
        "America/Fortaleza"
      )
    ).toBe("29/12")
  })

  it.each([
    ["America/Fortaleza", "Fortaleza"],
    ["America/Sao_Paulo", "Sao Paulo"],
    // Sem barra não há o que recortar: fica como veio.
    ["UTC", "UTC"],
  ])("a cidade de %s é %s", (fuso, esperada) => {
    expect(cidadeDoFuso(fuso)).toBe(esperada)
  })

  it("monta o intervalo do subtítulo", () => {
    expect(intervaloDoPeriodo(INDICADORES_DO_CONTRATO)).toBe("de 30/11 a 29/12")
  })
})
