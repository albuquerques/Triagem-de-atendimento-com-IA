/** A demonstração vista da tela: a faixa aparece e os botões que gravam saem.
 *
 * A recusa de verdade é do servidor — ele responde 403 a toda escrita. O que
 * estes testes cobram é a outra metade: que o visitante saiba, antes de clicar,
 * que nada será gravado. Sem isso ele clicaria em "Resolver" e veria um erro,
 * achando que quebrou o sistema em vez de ter esbarrado no desenho dele.
 */

import { act, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { MemoryRouter, RouterProvider, createMemoryRouter } from "react-router"
import { afterEach, describe, expect, it, vi } from "vitest"

import { ROTAS } from "@/App"
import type { MensagemDaConversa, TicketDetalhado } from "@/api/detalhe"
import type { TicketDaLista } from "@/api/painel"
import { ENDERECO_DA_ENTRADA } from "@/api/sessao"
import type { Artigo } from "@/api/artigos"
import {
  AVISO_DA_DEMONSTRACAO,
  MOTIVO_DO_BOTAO,
  ProvedorDaDemonstracao,
  VARIAVEL_DA_ALTURA,
} from "@/componentes/demonstracao"
import { FormularioPublico } from "@/paginas/formulario-publico"
import {
  servirApiFalsa,
  ARTIGO_FALSO,
  type ApiFalsa,
  type OpcoesDaApiFalsa,
} from "@/testes/sessao-falsa"

afterEach(() => {
  vi.unstubAllGlobals()
})

function abrir(caminho: string, opcoes: OpcoesDaApiFalsa = {}): ApiFalsa {
  const api = servirApiFalsa(opcoes)
  render(
    <RouterProvider
      router={createMemoryRouter(ROTAS, { initialEntries: [caminho] })}
    />
  )
  return api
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
    // Na demonstração "/" leva ao painel, então o formulário não aparece por
    // ali. O botão continua desligado assim mesmo: a recusa é da tela, e não do
    // endereço que a mostrou.
    servirApiFalsa({ demonstracao: true })
    render(
      <MemoryRouter>
        <ProvedorDaDemonstracao>
          <FormularioPublico />
        </ProvedorDaDemonstracao>
      </MemoryRouter>
    )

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

/* --- A varredura: nenhuma escrita sai de tela nenhuma ---------------------
 *
 * Desligar botão a botão é o tipo de coisa que se esquece: três deles ficaram
 * ligados na primeira entrega, e quem clicava via um 403 sem entender por quê.
 * Este teste não confere uma lista de botões — ele abre cada tela da
 * demonstração, clica em **tudo o que estiver habilitado** e cobra que nenhuma
 * requisição de escrita tenha saído. Um botão novo que nasça gravando cai aqui
 * sem ninguém precisar lembrar de acrescentá-lo.
 */

const MENSAGEM_QUE_FALHOU: MensagemDaConversa = {
  id: 2,
  autor: "atendente",
  texto: "Já estamos verificando a cobrança.",
  criado_em: "2026-12-01T12:10:00Z",
  // Falhou: é o estado que faz aparecer o "Reenviar", e `tentativas > 1` é o
  // que faz aparecer o "Reenviar mesmo assim" atrás dele.
  envio: { estado: "falhou", tentativas: 2, erro: "A entrega falhou." },
}

const TICKET_NO_TELEGRAM: TicketDetalhado = {
  id: 7,
  nome: "Ana Souza",
  email: null,
  mensagem: "Minha fatura veio com valor errado.",
  canal: "telegram",
  status: "classificado",
  criado_em: "2026-12-01T12:00:00Z",
  resolvido_em: null,
  conversa: [
    {
      id: 1,
      autor: "cliente",
      texto: "Minha fatura veio com valor errado.",
      criado_em: "2026-12-01T12:00:00Z",
      envio: null,
    },
    MENSAGEM_QUE_FALHOU,
  ],
  classificacao: {
    origem: "ia",
    categoria: "financeiro",
    prioridade: "alta",
    assunto: "Cobrança em duplicidade",
    resposta_sugerida: "Vamos verificar a cobrança ainda hoje.",
    criado_em: "2026-12-01T12:05:00Z",
    regras: [],
  },
}

const TICKET_DA_LISTA: TicketDaLista = {
  id: 7,
  nome: "Ana Souza",
  status: "classificado",
  criado_em: "2026-12-01T12:00:00Z",
  resolvido_em: null,
  categoria: "financeiro",
  prioridade: "alta",
  assunto: "Cobrança em duplicidade",
  resumo: "Minha fatura veio com valor errado.",
  canal: "telegram",
  aguardando_resposta: true,
}

/** Uma ativa e uma inativa: a base mostra "Desativar" em uma e "Ativar" na
 * outra, e só com as duas na mesma lista a varredura alcança os dois botões. */
const REGRAS: Artigo[] = [
  ARTIGO_FALSO,
  { ...ARTIGO_FALSO, id: 5, titulo: "Prazo de entrega", ativo: false },
]

/** Respostas de leitura fartas o bastante para a tela desenhar todos os botões.
 * Com as listas vazias do padrão, metade deles nem apareceria e a varredura
 * passaria sem ter olhado nada. */
function painelCheio(url: string): Response | undefined {
  if (/^\/api\/tickets\/[^/?]+/.test(url)) {
    return Response.json(TICKET_NO_TELEGRAM)
  }
  if (url.startsWith("/api/tickets")) return Response.json([TICKET_DA_LISTA])
  if (/^\/api\/artigos\/[^/?]+/.test(url)) return Response.json(ARTIGO_FALSO)
  if (url.startsWith("/api/artigos")) return Response.json(REGRAS)
  return undefined
}

/** As telas da demonstração, pelo endereço, com o título que prova que cada uma
 * terminou de carregar. Sem a espera, a varredura clicaria no esqueleto. */
const TELAS = [
  { nome: "o painel", caminho: "/painel", titulo: "Abertos" },
  {
    nome: "o detalhe",
    caminho: "/painel/7",
    titulo: "Cobrança em duplicidade",
  },
  {
    nome: "a base de conhecimento",
    caminho: "/painel/base",
    titulo: "Base de conhecimento",
  },
  { nome: "a regra", caminho: "/painel/base/4", titulo: "Editar regra" },
  { nome: "a regra nova", caminho: "/painel/base/novo", titulo: "Nova regra" },
  {
    nome: "os indicadores",
    caminho: "/painel/indicadores",
    titulo: "Indicadores",
  },
  {
    nome: "a entrada",
    caminho: ENDERECO_DA_ENTRADA,
    titulo: "Entrar no painel",
  },
] as const

const METODOS_QUE_ESCREVEM = ["POST", "PUT", "PATCH", "DELETE"]

const TEXTO_DA_VARREDURA = "Texto escrito pela varredura das telas."

/** Escreve em todo campo que ainda aceita texto.
 *
 * Sem isto a varredura passaria por cima de metade do que interessa: "Enviar
 * pelo Telegram" e "Salvar" conferem o campo antes de chamar a API, então um
 * clique com a caixa vazia não chega a escrever e passaria por bom.
 */
async function escreverNoQueAceitar() {
  const campos = Array.from(
    document.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>(
      "input:not([type='hidden']), textarea"
    )
  ).filter((campo) => !campo.disabled && !campo.readOnly)

  for (const campo of campos) {
    if (campo.value === TEXTO_DA_VARREDURA) continue
    await act(async () => {
      fireEvent.change(campo, { target: { value: TEXTO_DA_VARREDURA } })
    })
  }
}

/** Clica em tudo o que estiver habilitado, inclusive no que aparecer por causa
 * de um clique anterior — é assim que as confirmações ("Desativar mesmo
 * assim", "Reenviar mesmo assim") entram na conta. Para quando nada novo
 * aparece. */
async function clicarNoQueEstiverLigado(): Promise<string[]> {
  const clicados: string[] = []

  for (let volta = 0; volta < 6; volta += 1) {
    await escreverNoQueAceitar()

    const ligados = screen
      .queryAllByRole("button")
      .filter((botao) => !(botao as HTMLButtonElement).disabled)
      .filter((botao) => !clicados.includes(rotulo(botao)))

    if (ligados.length === 0) break

    for (const botao of ligados) {
      clicados.push(rotulo(botao))
      if (!botao.isConnected) continue
      // Clique direto, e não `userEvent`: um botão que some depois do clique
      // deixaria o `userEvent` esperando por um ponteiro que já não existe, e o
      // que interessa aqui é só o que a tela manda para a rede.
      await act(async () => {
        botao.click()
      })
    }
  }

  return clicados
}

function rotulo(elemento: Element): string {
  const texto = (elemento.textContent ?? "").trim()
  return texto || (elemento.getAttribute("aria-label") ?? "")
}

describe("a varredura das telas", () => {
  it.each(TELAS)(
    "em $nome, nada do que ainda clica escreve",
    async ({ caminho, titulo }) => {
      const api = abrir(caminho, { demonstracao: true, painel: painelCheio })

      await screen.findByRole("heading", { name: titulo, level: 1 })
      await waitFor(() => expect(faixa()).toBeInTheDocument())

      const clicados = await clicarNoQueEstiverLigado()

      const escritas = api.chamadas.filter((chamada) =>
        METODOS_QUE_ESCREVEM.includes(chamada.metodo)
      )
      expect(
        escritas,
        `estes cliques escreveram: ${JSON.stringify(escritas)} (clicados: ${clicados.join(", ")})`
      ).toEqual([])
    }
  )

  it("no sistema de verdade os mesmos botões continuam escrevendo", async () => {
    // O contraponto: sem ele, uma tela que tivesse perdido os botões por
    // engano passaria na varredura acima por não ter o que clicar.
    const api = abrir("/painel/base", {
      demonstracao: false,
      painel: painelCheio,
    })

    // A base desenha duas vezes — a lista de cartões do celular e a tabela do
    // computador convivem no DOM —, então o teste pega o primeiro dos dois.
    const [desativar] = await screen.findAllByRole("button", {
      name: "Desativar",
    })
    expect(desativar).toBeEnabled()
    desativar.click()

    const [confirmar] = await screen.findAllByRole("button", {
      name: "Desativar mesmo assim",
    })
    expect(confirmar).toBeEnabled()
    confirmar.click()

    await waitFor(() =>
      expect(
        api.chamadas.filter((chamada) => chamada.metodo === "DELETE")
      ).not.toEqual([])
    )
  })
})

describe('"/" na demonstração', () => {
  it("leva direto ao painel, que é o que há para olhar", async () => {
    abrir("/", { demonstracao: true, painel: painelCheio })

    expect(
      await screen.findByRole("heading", { name: "Abertos", level: 1 })
    ).toBeInTheDocument()
  })

  it("no sistema de verdade continua sendo o formulário público", async () => {
    abrir("/", { demonstracao: false })

    expect(
      await screen.findByRole("button", { name: /enviar mensagem/i })
    ).toBeInTheDocument()
  })

  it("não pisca o formulário enquanto a resposta não chega", async () => {
    // Sem a espera, "/" mostraria o formulário e trocaria para o painel um
    // instante depois, justamente para quem acabou de abrir o endereço.
    abrir("/", { demonstracao: true, painel: painelCheio })

    expect(
      screen.queryByRole("button", { name: /enviar mensagem/i })
    ).not.toBeInTheDocument()
  })
})

describe("a altura da faixa", () => {
  it("é gravada na variável que as telas descontam de 100dvh", async () => {
    // Sem o desconto, o painel fica mais alto que a janela e o rodapé do menu
    // — onde está o "Sair" — some abaixo da borda. O valor em si é medido pelo
    // navegador; no jsdom todo elemento tem altura zero, então o que dá para
    // cobrar aqui é que a variável exista enquanto a faixa existe.
    abrir("/painel", { demonstracao: true })

    await waitFor(() => expect(faixa()).toBeInTheDocument())
    expect(
      document.documentElement.style.getPropertyValue(VARIAVEL_DA_ALTURA)
    ).not.toBe("")
  })

  it("não existe fora da demonstração, e a tela volta a ocupar a janela", async () => {
    abrir("/painel", { demonstracao: false })

    await screen.findByRole("heading", { name: "Abertos", level: 1 })
    expect(
      document.documentElement.style.getPropertyValue(VARIAVEL_DA_ALTURA)
    ).toBe("")
  })
})

describe("o nome de quem está olhando", () => {
  it("o menu mostra o visitante que a API devolve", async () => {
    abrir("/painel", { demonstracao: true, usuario: "Visitante" })

    expect(await screen.findByText("Visitante")).toBeInTheDocument()
  })
})

describe("os botões nomeados, um a um", () => {
  const DESLIGADOS = [
    {
      caminho: "/painel/base",
      titulo: "Base de conhecimento",
      nome: "Desativar",
    },
    { caminho: "/painel/base", titulo: "Base de conhecimento", nome: "Ativar" },
    {
      caminho: "/painel/7",
      titulo: "Cobrança em duplicidade",
      nome: "Enviar pelo Telegram",
    },
    {
      caminho: "/painel/7",
      titulo: "Cobrança em duplicidade",
      nome: "Reenviar",
    },
    {
      caminho: "/painel/7",
      titulo: "Cobrança em duplicidade",
      nome: "Marcar como resolvido",
    },
  ] as const

  it.each(DESLIGADOS)(
    '"$nome" sai desligado e diz por quê',
    async ({ caminho, titulo, nome }) => {
      abrir(caminho, { demonstracao: true, painel: painelCheio })
      await screen.findByRole("heading", { name: titulo, level: 1 })

      const botoes = await screen.findAllByRole("button", { name: nome })
      for (const botao of botoes) {
        expect(botao).toBeDisabled()
        expect(botao).toHaveAttribute("title", MOTIVO_DO_BOTAO)
      }
    }
  )

  it("as confirmações nem chegam a abrir, porque o botão que as abre está desligado", async () => {
    // "Desativar mesmo assim" e "Reenviar mesmo assim" também estão desligados
    // no código, mas o caminho até eles já está fechado: é o que este teste
    // prende, para a confirmação não voltar a ser a única tranca.
    abrir("/painel/base", { demonstracao: true, painel: painelCheio })
    await screen.findByRole("heading", {
      name: "Base de conhecimento",
      level: 1,
    })

    const [desativar] = await screen.findAllByRole("button", {
      name: "Desativar",
    })
    desativar.click()

    expect(
      screen.queryByRole("button", { name: "Desativar mesmo assim" })
    ).not.toBeInTheDocument()
  })
})
