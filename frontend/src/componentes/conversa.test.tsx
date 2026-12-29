import { fireEvent, render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import type { MensagemDaConversa } from "@/api/detalhe"

import { Conversa } from "./conversa"

const ALTURA_DA_COLUNA = 400
const ALTURA_DO_CONTEUDO = 1000
/** Onde a coluna fica quando está rolada até o fim. */
const FIM = ALTURA_DO_CONTEUDO - ALTURA_DA_COLUNA

function mensagem(
  mudancas: Partial<MensagemDaConversa> = {}
): MensagemDaConversa {
  return {
    id: 1,
    autor: "cliente",
    texto: "Minha fatura veio com valor errado.",
    criado_em: "2026-12-01T12:00:00Z",
    envio: null,
    ...mudancas,
  }
}

/** O jsdom não faz layout: `scrollHeight` e `clientHeight` vêm zerados e
 * `scrollTop` não guarda o que recebe. Estas medidas fingidas são o que permite
 * provar a regra da rolagem, que é toda baseada nelas. */
function medir(elemento: HTMLElement, inicio: number) {
  let posicao = inicio

  Object.defineProperty(elemento, "scrollHeight", {
    configurable: true,
    get: () => ALTURA_DO_CONTEUDO,
  })
  Object.defineProperty(elemento, "clientHeight", {
    configurable: true,
    get: () => ALTURA_DA_COLUNA,
  })
  Object.defineProperty(elemento, "scrollTop", {
    configurable: true,
    get: () => posicao,
    set: (valor: number) => {
      posicao = valor
    },
  })

  return () => posicao
}

function montar(mensagens: MensagemDaConversa[]) {
  return render(
    <Conversa
      mensagens={mensagens}
      nomeDoCliente="Ana Souza"
      aoReenviar={() => {}}
    />
  )
}

const PRIMEIRA = [mensagem()]
const SEGUNDA = [
  mensagem(),
  mensagem({
    id: 2,
    texto: "Tem alguma novidade?",
    criado_em: "2026-12-01T12:30:00Z",
  }),
]

describe("rolagem da conversa", () => {
  it("acompanha a mensagem nova de quem já estava no fim", () => {
    const { rerender } = montar(PRIMEIRA)
    const coluna = screen.getByTestId("conversa")
    const onde = medir(coluna, FIM)

    // A rolagem é o que diz onde a pessoa está lendo.
    fireEvent.scroll(coluna)
    rerender(
      <Conversa
        mensagens={SEGUNDA}
        nomeDoCliente="Ana Souza"
        aoReenviar={() => {}}
      />
    )

    expect(onde()).toBe(ALTURA_DO_CONTEUDO)
  })

  it("deixa onde estava quem está lendo mais acima", () => {
    const { rerender } = montar(PRIMEIRA)
    const coluna = screen.getByTestId("conversa")
    const onde = medir(coluna, 120)

    fireEvent.scroll(coluna)
    rerender(
      <Conversa
        mensagens={SEGUNDA}
        nomeDoCliente="Ana Souza"
        aoReenviar={() => {}}
      />
    )

    expect(onde()).toBe(120)
    // A mensagem nova está na tela, só não puxou a leitura.
    expect(screen.getByText("Tem alguma novidade?")).toBeInTheDocument()
  })

  it("quem parou a um fio do fim ainda acompanha", () => {
    const { rerender } = montar(PRIMEIRA)
    const coluna = screen.getByTestId("conversa")
    // Vinte pixels do fim: menos que a folga, então ainda conta como no fim.
    const onde = medir(coluna, FIM - 20)

    fireEvent.scroll(coluna)
    rerender(
      <Conversa
        mensagens={SEGUNDA}
        nomeDoCliente="Ana Souza"
        aoReenviar={() => {}}
      />
    )

    expect(onde()).toBe(ALTURA_DO_CONTEUDO)
  })
})
