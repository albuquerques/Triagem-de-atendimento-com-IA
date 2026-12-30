import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter, Route, Routes, useLocation } from "react-router"
import { afterEach, describe, expect, it, vi } from "vitest"

import type { Indicadores } from "@/api/indicadores"
import type { Contagens } from "@/api/painel"
import {
  INDICADORES_DO_CONTRATO,
  INDICADORES_VAZIOS,
  indicadoresFalsos,
} from "@/testes/indicadores-falsos"

import {
  PaginaDeIndicadores,
  RESSALVA_DA_REABERTURA,
  SEM_BASE_DE_COMPARACAO,
  SEM_MEDIANA,
} from "./indicadores"

const CONTAGENS: Contagens = { abertos: 3, revisao_manual: 1, resolvidos: 2 }

/** A API falsa dos indicadores, no formato do contrato. A rota de verdade é da
 * T26 e corre em paralelo: a tela não pode ficar esperando por ela. As
 * contagens do menu respondem à parte, porque são de outra rota e não entram na
 * conta do teste. */
function servir(resposta: Indicadores = INDICADORES_DO_CONTRATO) {
  const pedidos: string[] = []

  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(async (entrada) => {
      const url = String(entrada)
      if (url.startsWith("/api/contagens")) return Response.json(CONTAGENS)

      pedidos.push(url)
      return Response.json(resposta)
    })
  )

  return pedidos
}

function falhar(status = 500) {
  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(async (entrada) => {
      const url = String(entrada)
      if (url.startsWith("/api/contagens")) return Response.json(CONTAGENS)
      return new Response("{}", { status })
    })
  )
}

/** Uma leitura que não termina, para a tela ficar no estado de carregamento. */
function demorar() {
  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(async (entrada) => {
      const url = String(entrada)
      if (url.startsWith("/api/contagens")) return Response.json(CONTAGENS)
      return new Promise<Response>(() => {})
    })
  )
}

afterEach(() => {
  vi.unstubAllGlobals()
})

/** O endereço atual, na tela, como nos outros testes: ler o `output` evita
 * guardar estado fora do componente durante a renderização. */
function Endereco() {
  const { pathname, search } = useLocation()
  return <output aria-label="endereço">{`${pathname}${search}`}</output>
}

function endereco() {
  return screen.getByLabelText("endereço").textContent
}

function abrir(caminho = "/painel/indicadores") {
  render(
    <MemoryRouter initialEntries={[caminho]}>
      <Endereco />
      <Routes>
        <Route path="/painel/indicadores" element={<PaginaDeIndicadores />} />
      </Routes>
    </MemoryRouter>
  )
}

async function aguardarNumeros() {
  await waitFor(() =>
    expect(screen.queryByTestId("esqueleto-dos-indicadores")).toBeNull()
  )
}

/** O painel de um indicador, achado pelo título. */
function painel(titulo: string) {
  const cabecalho = screen.getByRole("heading", { name: titulo, level: 2 })
  const secao = cabecalho.closest("section")
  if (!secao) throw new Error(`O painel "${titulo}" não está na tela.`)
  return within(secao)
}

describe("leitura dos indicadores", () => {
  it("pede o período padrão de 30 dias e mostra os números do contrato", async () => {
    const pedidos = servir()
    abrir()
    await aguardarNumeros()

    expect(pedidos).toEqual(["/api/indicadores?periodo=30"])
    expect(
      screen.getByRole("heading", { name: "Indicadores", level: 1 })
    ).toBeInTheDocument()
    // 7380 segundos são 2 h 3 min: o número cru não se lê de relance.
    expect(painel("Tempo até resolver").getByText("2 h 3 min")).toBeVisible()
    expect(
      painel("Tempo até resolver").getByText(/48 tickets resolvidos/)
    ).toBeVisible()
  })

  it("mostra os corrigidos pela equipe como “9 de 54”", async () => {
    servir()
    abrir()
    await aguardarNumeros()

    expect(painel("Corrigidos pela equipe").getByText("9 de 54")).toBeVisible()
  })

  it("nunca chama o número de acerto nem de erro da IA", async () => {
    servir()
    abrir()
    await aguardarNumeros()

    // Um ticket sem correção pode só não ter sido conferido por ninguém.
    expect(document.body.textContent).not.toMatch(/acerto da IA|erro da IA/i)
    expect(document.body.textContent).toContain("Corrigidos pela equipe")
  })

  it("separa pendentes de não classificados pela IA", async () => {
    servir()
    abrir()
    await aguardarNumeros()

    const fila = painel("Sem classificação da IA")
    expect(fila.getByText("Pendentes").nextElementSibling).toHaveTextContent(
      "8"
    )
    expect(
      fila.getByText("Não classificados pela IA").nextElementSibling
    ).toHaveTextContent("6")
  })

  it("mostra os dois volumes com todas as faixas, inclusive as zeradas", async () => {
    servir()
    abrir()
    await aguardarNumeros()

    const categorias = painel("Volume por categoria").getAllByRole("listitem")
    expect(categorias).toHaveLength(5)
    // A ordem é a que a rota mandou: o desempate é do contrato, e reordenar
    // aqui criaria uma segunda definição para o mesmo número.
    expect(categorias.map((linha) => linha.textContent)).toEqual([
      "Financeiro31",
      "Acesso à conta12",
      "Cancelamento7",
      "Problema técnico4",
      "Outros0",
    ])

    const prioridades = painel("Volume por prioridade").getAllByRole("listitem")
    expect(prioridades.map((linha) => linha.textContent)).toEqual([
      "Alta18",
      "Média24",
      "Baixa12",
    ])
  })

  it("diz em que horário está contando e qual intervalo usou", async () => {
    servir()
    abrir()
    await aguardarNumeros()

    // O fim do contrato é exclusivo, a meia-noite do dia 30: o período vai até
    // o dia 29, e é esse que a tela mostra. O fuso aparece pela cidade, não
    // pelo identificador técnico que a rota manda.
    expect(
      screen.getByText(
        "68 tickets criados de 30/11 a 29/12 · horário de Fortaleza"
      )
    ).toBeVisible()
    expect(document.body.textContent).not.toContain("America/Fortaleza")
  })

  it("não promete que a classificação da IA ainda vai acontecer", async () => {
    servir()
    abrir()
    await aguardarNumeros()

    // O grupo inclui o que a equipe já classificou à mão: esses não esperam
    // mais nada da IA.
    expect(document.body.textContent).not.toContain(
      "Ainda sem classificação da IA"
    )
  })

  it("mostra a ressalva da reabertura", async () => {
    servir()
    abrir()
    await aguardarNumeros()

    expect(
      painel("Tempo até resolver").getByText(RESSALVA_DA_REABERTURA)
    ).toBeVisible()
  })
})

describe("período", () => {
  it("troca o período, guarda na URL e pede de novo", async () => {
    const usuario = userEvent.setup()
    const pedidos = servir()
    abrir()
    await aguardarNumeros()

    await usuario.click(screen.getByRole("button", { name: "90 dias" }))

    await waitFor(() =>
      expect(pedidos).toEqual([
        "/api/indicadores?periodo=30",
        "/api/indicadores?periodo=90",
      ])
    )
    expect(endereco()).toBe("/painel/indicadores?periodo=90")
    expect(screen.getByRole("button", { name: "90 dias" })).toHaveAttribute(
      "aria-pressed",
      "true"
    )
  })

  it("abre no período que veio na URL", async () => {
    const pedidos = servir(indicadoresFalsos({ periodo_dias: 7 }))
    abrir("/painel/indicadores?periodo=7")
    await aguardarNumeros()

    expect(pedidos).toEqual(["/api/indicadores?periodo=7"])
    expect(screen.getByRole("button", { name: "7 dias" })).toHaveAttribute(
      "aria-pressed",
      "true"
    )
  })

  it("um período desconhecido na URL cai no padrão, sem quebrar a tela", async () => {
    const pedidos = servir()
    abrir("/painel/indicadores?periodo=15")
    await aguardarNumeros()

    expect(pedidos).toEqual(["/api/indicadores?periodo=30"])
    expect(screen.getByRole("button", { name: "30 dias" })).toHaveAttribute(
      "aria-pressed",
      "true"
    )
  })
})

describe("os três estados", () => {
  it("carregando mostra o esqueleto, e nada de vazio nem de falha", () => {
    demorar()
    abrir()

    expect(screen.getByTestId("esqueleto-dos-indicadores")).toHaveAttribute(
      "aria-busy",
      "true"
    )
    expect(screen.getByText("Carregando…")).toBeVisible()
    expect(screen.queryByRole("alert")).toBeNull()
    expect(screen.queryByText(/Nenhum ticket nos últimos/)).toBeNull()
  })

  it("vazio diz que não houve atendimento, sem parecer falha", async () => {
    servir(INDICADORES_VAZIOS)
    abrir()
    await aguardarNumeros()

    expect(screen.getByText("Nenhum ticket nos últimos 30 dias")).toBeVisible()
    // Nada da linguagem do erro: a rota respondeu, e a resposta é que não houve
    // atendimento no período.
    expect(screen.queryByRole("alert")).toBeNull()
    expect(
      screen.queryByRole("button", { name: "Tentar novamente" })
    ).toBeNull()
    expect(document.body.textContent).not.toContain("Não foi possível carregar")
  })

  it("erro avisa e oferece tentar de novo, sem parecer período vazio", async () => {
    falhar()
    abrir()

    expect(
      await screen.findByText("Não foi possível carregar")
    ).toBeInTheDocument()
    expect(screen.getByRole("alert")).toBeInTheDocument()
    expect(
      screen.getByRole("button", { name: "Tentar novamente" })
    ).toBeInTheDocument()
    expect(screen.queryByText(/Nenhum ticket nos últimos/)).toBeNull()
    expect(
      screen.getByText("Não foi possível carregar os números.")
    ).toBeVisible()
  })

  it("tentar de novo recarrega os números", async () => {
    const usuario = userEvent.setup()
    falhar()
    abrir()
    await screen.findByRole("alert")

    servir()
    await usuario.click(
      screen.getByRole("button", { name: "Tentar novamente" })
    )

    expect(await screen.findByText("2 h 3 min")).toBeVisible()
    expect(screen.queryByRole("alert")).toBeNull()
  })
})

describe("ausência de dado", () => {
  it("mediana nula não vira zero minuto", async () => {
    servir(
      indicadoresFalsos({
        tempo_ate_resolver: { mediana_segundos: null, tickets: 0 },
      })
    )
    abrir()
    await aguardarNumeros()

    const tempo = painel("Tempo até resolver")
    expect(tempo.getByText(SEM_MEDIANA)).toBeVisible()
    expect(tempo.queryByText(/^0 min$/)).toBeNull()
    expect(tempo.getByText(/0 tickets resolvidos/)).toBeVisible()
  })

  it("sem classificação da IA, “0 de 0” vem com a explicação", async () => {
    servir(
      indicadoresFalsos({
        corrigidos_pela_equipe: { tickets: 0, classificados_pela_ia: 0 },
      })
    )
    abrir()
    await aguardarNumeros()

    const corrigidos = painel("Corrigidos pela equipe")
    expect(corrigidos.getByText("0 de 0")).toBeVisible()
    expect(corrigidos.getByText(SEM_BASE_DE_COMPARACAO)).toBeVisible()
  })
})
