/** A demonstração vista da tela: a faixa aparece e os botões que gravam saem.
 *
 * A recusa de verdade é do servidor — ele responde 403 a toda escrita. O que
 * estes testes cobram é a outra metade: que o visitante saiba, antes de clicar,
 * que nada será gravado. Sem isso ele clicaria em "Resolver" e veria um erro,
 * achando que quebrou o sistema em vez de ter esbarrado no desenho dele.
 */

import { render, screen, waitFor } from "@testing-library/react"
import { RouterProvider, createMemoryRouter } from "react-router"
import { afterEach, describe, expect, it, vi } from "vitest"

import { ROTAS } from "@/App"
import { AVISO_DA_DEMONSTRACAO } from "@/componentes/demonstracao"
import { servirApiFalsa, type OpcoesDaApiFalsa } from "@/testes/sessao-falsa"

afterEach(() => {
  vi.unstubAllGlobals()
})

function abrir(caminho: string, opcoes: OpcoesDaApiFalsa = {}) {
  servirApiFalsa(opcoes)
  render(
    <RouterProvider
      router={createMemoryRouter(ROTAS, { initialEntries: [caminho] })}
    />
  )
}

const faixa = () => screen.queryByTestId("faixa-da-demonstracao")

describe("a faixa de aviso", () => {
  it("aparece no painel quando o servidor diz que é demonstração", async () => {
    abrir("/painel", { demonstracao: true })

    await waitFor(() => expect(faixa()).toBeInTheDocument())
    expect(faixa()).toHaveTextContent(AVISO_DA_DEMONSTRACAO)
  })

  it("aparece também no formulário público, que é aberto", async () => {
    // É justamente onde um visitante tentaria escrever, e onde o dado dele
    // entraria se a demonstração gravasse.
    abrir("/", { demonstracao: true })

    await waitFor(() => expect(faixa()).toBeInTheDocument())
  })

  it("não aparece no sistema de verdade", async () => {
    abrir("/painel", { demonstracao: false })

    await screen.findByRole("heading", { name: "Abertos", level: 1 })
    expect(faixa()).not.toBeInTheDocument()
  })

  it("não aparece quando a pergunta ao servidor falha", async () => {
    // O lado seguro é seguir como sistema normal: desligar o painel de verdade
    // por causa de uma chamada que caiu seria pior que não avisar.
    abrir("/painel", { ambienteFalha: true })

    await screen.findByRole("heading", { name: "Abertos", level: 1 })
    expect(faixa()).not.toBeInTheDocument()
  })
})

describe("o menu", () => {
  it("não mostra o Sair, porque não há sessão para largar", async () => {
    abrir("/painel", { demonstracao: true })

    await waitFor(() => expect(faixa()).toBeInTheDocument())
    expect(
      screen.queryByRole("button", { name: /^sair$/i })
    ).not.toBeInTheDocument()
  })

  it("no sistema de verdade o Sair continua lá", async () => {
    abrir("/painel", { demonstracao: false })

    expect(
      await screen.findByRole("button", { name: /^sair$/i })
    ).toBeInTheDocument()
  })
})

describe("os botões que gravam", () => {
  it("o envio do formulário público fica desligado", async () => {
    abrir("/", { demonstracao: true })

    const botao = await screen.findByRole("button", {
      name: /enviar mensagem/i,
    })
    await waitFor(() => expect(botao).toBeDisabled())
  })

  it("no sistema de verdade ele continua ligado", async () => {
    abrir("/", { demonstracao: false })

    const botao = await screen.findByRole("button", {
      name: /enviar mensagem/i,
    })
    expect(botao).toBeEnabled()
  })
})
