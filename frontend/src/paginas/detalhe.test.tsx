import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter, Route, Routes, useLocation } from "react-router"
import { afterEach, describe, expect, it, vi } from "vitest"

import type { TicketDetalhado } from "@/api/detalhe"
import type { Contagens } from "@/api/painel"
import { formatarChegada } from "@/lib/datas"

import { Detalhe } from "./detalhe"

const SUGESTAO = "Vamos verificar a cobrança e responder ainda hoje."
const CONTAGENS: Contagens = { abertos: 3, revisao_manual: 1, resolvidos: 2 }

function ticket(mudancas: Partial<TicketDetalhado> = {}): TicketDetalhado {
  return {
    id: 7,
    nome: "Ana Souza",
    email: "ana@exemplo.com",
    mensagem: "Minha fatura veio com valor errado.",
    status: "classificado",
    criado_em: "2026-12-01T12:00:00Z",
    resolvido_em: null,
    classificacao: {
      origem: "ia",
      categoria: "financeiro",
      prioridade: "alta",
      assunto: "Cobrança em duplicidade",
      resposta_sugerida: SUGESTAO,
      criado_em: "2026-12-01T12:05:00Z",
    },
    ...mudancas,
  }
}

function pendente(mudancas: Partial<TicketDetalhado> = {}): TicketDetalhado {
  return ticket({ status: "pendente", classificacao: null, ...mudancas })
}

type Chamada = { url: string; metodo: string; corpo: unknown }

/** Serve as respostas do detalhe na ordem em que forem pedidas e guarda as
 * chamadas; a última resposta vale para os pedidos seguintes.
 *
 * A lista da visão e as contagens do menu respondem à parte: são outras rotas,
 * e as chamadas delas não entram na conta do teste.
 */
function servir(...respostas: TicketDetalhado[]) {
  const chamadas: Chamada[] = []
  let posicao = 0

  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(async (entrada, init) => {
      const url = String(entrada)
      if (url.startsWith("/api/contagens")) return Response.json(CONTAGENS)
      if (url.startsWith("/api/tickets?")) return Response.json([])

      chamadas.push({
        url,
        metodo: init?.method ?? "GET",
        corpo: init?.body ? JSON.parse(String(init.body)) : null,
      })
      const resposta = respostas[Math.min(posicao, respostas.length - 1)]
      posicao += 1
      return Response.json(resposta)
    })
  )

  return chamadas
}

type Cenario = {
  /** Detalhe de cada ticket, por id. */
  detalhes: TicketDetalhado[]
  /** O que a lista lateral devolve; por padrão, os mesmos tickets. */
  lista?: TicketDetalhado[]
}

/** Serve vários tickets por id, mais a lista lateral e as contagens.
 *
 * Guarda as chamadas de detalhe e de lista em separado, porque os testes de
 * recarga precisam contar as da lista.
 */
function servirVarios({ detalhes, lista = detalhes }: Cenario) {
  const chamadas: Chamada[] = []
  const listas: string[] = []
  const contagens: string[] = []

  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(async (entrada, init) => {
      const url = String(entrada)
      if (url.startsWith("/api/contagens")) {
        contagens.push(url)
        return Response.json(CONTAGENS)
      }
      if (url.startsWith("/api/tickets?")) {
        listas.push(url)
        return Response.json(
          lista.map((item) => ({
            id: item.id,
            nome: item.nome,
            status: item.status,
            criado_em: item.criado_em,
            resolvido_em: item.resolvido_em,
            categoria: item.classificacao?.categoria ?? null,
            prioridade: item.classificacao?.prioridade ?? null,
            assunto: item.classificacao?.assunto ?? null,
            resumo: item.mensagem,
          }))
        )
      }

      chamadas.push({
        url,
        metodo: init?.method ?? "GET",
        corpo: init?.body ? JSON.parse(String(init.body)) : null,
      })
      const pedido = Number(url.match(/\/api\/tickets\/(\d+)/)?.[1])
      const achado = detalhes.find((item) => item.id === pedido)
      return achado
        ? Response.json(achado)
        : new Response(JSON.stringify({ detail: "Ticket não encontrado." }), {
            status: 404,
          })
    })
  )

  return { chamadas, listas, contagens }
}

/** O link do ticket na lista lateral. */
function naLista(nome: string) {
  return screen.getByRole("link", { name: new RegExp(nome) })
}

function falhar(status: number, detalhe = "Erro") {
  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(async (entrada) => {
      const url = String(entrada)
      if (url.startsWith("/api/contagens")) return Response.json(CONTAGENS)
      if (url.startsWith("/api/tickets?")) return Response.json([])
      return new Response(JSON.stringify({ detail: detalhe }), { status })
    })
  )
}

/** A primeira leitura funciona; a ação seguinte falha com o status pedido. */
function falharNaAcao(
  inicial: TicketDetalhado,
  status: number,
  detalhe: string
) {
  let primeira = true

  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(async (entrada) => {
      const url = String(entrada)
      if (url.startsWith("/api/contagens")) return Response.json(CONTAGENS)
      if (url.startsWith("/api/tickets?")) return Response.json([])

      if (primeira) {
        primeira = false
        return Response.json(inicial)
      }
      return new Response(JSON.stringify({ detail: detalhe }), { status })
    })
  )
}

function Endereco() {
  const { pathname, search } = useLocation()
  return <output aria-label="endereço">{`${pathname}${search}`}</output>
}

function abrir(caminho = "/painel/7") {
  return render(
    <MemoryRouter initialEntries={[caminho]}>
      <Routes>
        <Route path="/painel/:id" element={<Detalhe />} />
        <Route
          path="/painel"
          element={
            <>
              <h2>Painel aberto</h2>
              <Endereco />
            </>
          }
        />
      </Routes>
    </MemoryRouter>
  )
}

async function aguardarDetalhe() {
  await waitFor(() =>
    expect(screen.queryByTestId("esqueleto-do-detalhe")).not.toBeInTheDocument()
  )
}

/** A coluna da direita, onde ficam a classificação e os dados do cliente. */
function lado() {
  return within(screen.getByRole("complementary"))
}

function caixaDeResposta() {
  return screen.getByLabelText("Resposta ao cliente")
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("detalhe do ticket", () => {
  it("busca o ticket do endereço", async () => {
    const chamadas = servir(ticket())
    abrir("/painel/7")
    await aguardarDetalhe()

    expect(chamadas).toEqual([
      { url: "/api/tickets/7", metodo: "GET", corpo: null },
    ])
  })

  it("mostra o assunto, o número e a mensagem em balão", async () => {
    servir(
      ticket({
        mensagem: "Primeira linha.\n\nSegunda linha.",
        nome: "Bruno Lima",
      })
    )
    abrir()
    await aguardarDetalhe()

    expect(
      screen.getByRole("heading", { name: "Cobrança em duplicidade", level: 1 })
    ).toBeInTheDocument()
    expect(screen.getByText("Ticket 7")).toBeInTheDocument()
    // O texto cru, porque o que importa é a quebra de linha ter sobrevivido.
    expect(screen.getByTestId("mensagem-do-ticket").textContent).toBe(
      "Primeira linha.\n\nSegunda linha."
    )
    expect(
      screen.getByText(
        `Bruno Lima, ${formatarChegada("2026-12-01T12:00:00Z")} pelo formulário`
      )
    ).toBeInTheDocument()
  })

  it("avisa no título quando o ticket ainda não tem classificação", async () => {
    servir(pendente())
    abrir()
    await aguardarDetalhe()

    expect(
      screen.getByRole("heading", {
        name: "Ticket sem classificação",
        level: 1,
      })
    ).toBeInTheDocument()
  })

  it("mostra a classificação vigente e quem classificou", async () => {
    servir(ticket())
    abrir()
    await aguardarDetalhe()

    const direita = lado()
    expect(direita.getByText("Classificado")).toBeInTheDocument()
    expect(direita.getByText("Alta")).toBeInTheDocument()
    expect(direita.getByText("Financeiro")).toBeInTheDocument()
    expect(direita.getByText("Classificado pela IA")).toBeInTheDocument()
  })

  it("indica a classificação manual", async () => {
    servir(
      ticket({
        classificacao: { ...ticket().classificacao!, origem: "manual" },
      })
    )
    abrir()
    await aguardarDetalhe()

    expect(lado().getByText("Classificado manualmente")).toBeInTheDocument()
  })

  it("mostra os dados do cliente", async () => {
    servir(ticket())
    abrir()
    await aguardarDetalhe()

    const direita = lado()
    expect(direita.getByText("Ana Souza")).toBeInTheDocument()
    expect(direita.getByText("ana@exemplo.com")).toBeInTheDocument()
    expect(direita.getByText("Formulário")).toBeInTheDocument()
  })

  it("volta ao painel preservando o recorte", async () => {
    const usuario = userEvent.setup()
    servir(ticket())
    abrir("/painel/7?visao=resolvidos&prioridade=alta")
    await aguardarDetalhe()

    const volta = screen.getByRole("link", { name: "Voltar ao painel" })
    expect(volta).toHaveAttribute(
      "href",
      "/painel?visao=resolvidos&prioridade=alta"
    )

    await usuario.click(volta)
    expect(screen.getByLabelText("endereço")).toHaveTextContent(
      "/painel?visao=resolvidos&prioridade=alta"
    )
  })
})

describe("caixa de resposta", () => {
  it("começa com a sugestão da IA e pode ser editada", async () => {
    const usuario = userEvent.setup()
    servir(ticket())
    abrir()
    await aguardarDetalhe()

    expect(screen.getByText("Sugestão da IA")).toBeInTheDocument()
    expect(caixaDeResposta()).toHaveValue(SUGESTAO)

    await usuario.clear(caixaDeResposta())
    await usuario.type(caixaDeResposta(), "Outro texto.")

    expect(caixaDeResposta()).toHaveValue("Outro texto.")
  })

  it("chama de sugestão de resposta quando a classificação é manual", async () => {
    servir(
      ticket({
        classificacao: { ...ticket().classificacao!, origem: "manual" },
      })
    )
    abrir()
    await aguardarDetalhe()

    expect(screen.getByText("Sugestão de resposta")).toBeInTheDocument()
    expect(screen.queryByText("Sugestão da IA")).toBeNull()
  })

  it("sem sugestão, a caixa fica vazia e sem a faixa", async () => {
    servir(pendente())
    abrir()
    await aguardarDetalhe()

    expect(screen.queryByText("Sugestão da IA")).toBeNull()
    expect(caixaDeResposta()).toHaveValue("")
    expect(caixaDeResposta()).toHaveAttribute(
      "placeholder",
      "Sem sugestão da IA. Escreva a resposta."
    )
  })

  it("copia o texto que está na caixa, não a sugestão gravada", async () => {
    const usuario = userEvent.setup()
    servir(ticket())
    abrir()
    await aguardarDetalhe()

    await usuario.clear(caixaDeResposta())
    await usuario.type(caixaDeResposta(), "Resposta revisada.")
    await usuario.click(screen.getByRole("button", { name: "Copiar" }))

    expect(await navigator.clipboard.readText()).toBe("Resposta revisada.")
    expect(
      await screen.findByRole("button", { name: "Copiado" })
    ).toBeInTheDocument()
  })

  it("o e-mail leva o texto editado da caixa", async () => {
    const usuario = userEvent.setup()
    servir(ticket())
    abrir()
    await aguardarDetalhe()

    await usuario.clear(caixaDeResposta())
    await usuario.type(caixaDeResposta(), "Resposta revisada.")

    const link = screen.getByRole("link", { name: /Responder por e-mail/ })
    const endereco = new URL(link.getAttribute("href")!)
    expect(endereco.protocol).toBe("mailto:")
    expect(endereco.pathname).toBe("ana@exemplo.com")
    expect(new URLSearchParams(endereco.search).get("body")).toBe(
      "Resposta revisada."
    )
  })

  it("não existe botão de enviar", async () => {
    servir(ticket())
    abrir()
    await aguardarDetalhe()

    expect(screen.queryByRole("button", { name: /Enviar/ })).toBeNull()
  })
})

describe("classificação manual e correção", () => {
  it("oferece Corrigir quando já há classificação", async () => {
    servir(ticket())
    abrir()
    await aguardarDetalhe()

    expect(lado().getByRole("button", { name: "Corrigir" })).toBeInTheDocument()
  })

  it("oferece Classificar quando ainda não há", async () => {
    servir(pendente())
    abrir()
    await aguardarDetalhe()

    expect(
      lado().getByRole("button", { name: "Classificar" })
    ).toBeInTheDocument()
  })

  it("abre os campos na própria coluna, com a sugestão de resposta", async () => {
    const usuario = userEvent.setup()
    servir(ticket())
    abrir()
    await aguardarDetalhe()

    await usuario.click(lado().getByRole("button", { name: "Corrigir" }))

    const direita = lado()
    expect(direita.getByLabelText("Categoria")).toHaveValue("financeiro")
    expect(direita.getByLabelText("Prioridade")).toHaveValue("alta")
    expect(direita.getByLabelText("Assunto")).toHaveValue(
      "Cobrança em duplicidade"
    )
    expect(direita.getByLabelText("Sugestão de resposta")).toHaveValue(SUGESTAO)
  })

  it("Cancelar fecha os campos sem gravar", async () => {
    const usuario = userEvent.setup()
    const chamadas = servir(ticket())
    abrir()
    await aguardarDetalhe()

    await usuario.click(lado().getByRole("button", { name: "Corrigir" }))
    await usuario.click(lado().getByRole("button", { name: "Cancelar" }))

    expect(lado().queryByLabelText("Assunto")).toBeNull()
    expect(lado().getByRole("button", { name: "Corrigir" })).toBeInTheDocument()
    expect(chamadas).toHaveLength(1)
  })

  it("Salvar envia a correção e fecha os campos", async () => {
    const usuario = userEvent.setup()
    const corrigido = ticket({
      classificacao: {
        origem: "manual",
        categoria: "cancelamento",
        prioridade: "alta",
        assunto: "Pedido de cancelamento",
        resposta_sugerida: null,
        criado_em: "2026-12-01T13:00:00Z",
      },
    })
    const chamadas = servir(ticket(), corrigido)
    abrir()
    await aguardarDetalhe()

    await usuario.click(lado().getByRole("button", { name: "Corrigir" }))
    const assunto = lado().getByLabelText("Assunto")
    await usuario.clear(assunto)
    await usuario.type(assunto, "Pedido de cancelamento")
    await usuario.selectOptions(
      lado().getByLabelText("Categoria"),
      "cancelamento"
    )
    await usuario.clear(lado().getByLabelText("Sugestão de resposta"))
    await usuario.click(lado().getByRole("button", { name: "Salvar" }))

    await waitFor(() =>
      expect(lado().getByText("Classificado manualmente")).toBeInTheDocument()
    )
    expect(chamadas[1]).toMatchObject({
      url: "/api/tickets/7/classificacao",
      metodo: "POST",
      corpo: {
        categoria: "cancelamento",
        prioridade: "alta",
        assunto: "Pedido de cancelamento",
        resposta_sugerida: null,
      },
    })
    expect(lado().queryByLabelText("Assunto")).toBeNull()
  })

  it("a correção salva atualiza a caixa de resposta", async () => {
    const usuario = userEvent.setup()
    const corrigido = ticket({
      classificacao: {
        ...ticket().classificacao!,
        origem: "manual",
        resposta_sugerida: "Resposta nova gravada.",
        criado_em: "2026-12-01T13:00:00Z",
      },
    })
    servir(ticket(), corrigido)
    abrir()
    await aguardarDetalhe()

    await usuario.click(lado().getByRole("button", { name: "Corrigir" }))
    const sugestao = lado().getByLabelText("Sugestão de resposta")
    await usuario.clear(sugestao)
    await usuario.type(sugestao, "Resposta nova gravada.")
    await usuario.click(lado().getByRole("button", { name: "Salvar" }))

    await waitFor(() =>
      expect(caixaDeResposta()).toHaveValue("Resposta nova gravada.")
    )
  })

  it("pede o assunto antes de enviar", async () => {
    const usuario = userEvent.setup()
    const chamadas = servir(pendente())
    abrir()
    await aguardarDetalhe()

    await usuario.click(lado().getByRole("button", { name: "Classificar" }))
    await usuario.click(lado().getByRole("button", { name: "Salvar" }))

    expect(
      await screen.findByText("Escreva o assunto do ticket.")
    ).toBeInTheDocument()
    expect(chamadas).toHaveLength(1)
  })

  it("mostra o erro que a API aponta no campo", async () => {
    const usuario = userEvent.setup()
    let primeira = true
    vi.stubGlobal(
      "fetch",
      vi.fn<typeof fetch>(async (entrada) => {
        const url = String(entrada)
        if (url.startsWith("/api/contagens")) return Response.json(CONTAGENS)
        if (url.startsWith("/api/tickets?")) return Response.json([])
        if (primeira) {
          primeira = false
          return Response.json(pendente())
        }
        return new Response(
          JSON.stringify({
            detail: "Confira os dados do formulário.",
            erros: [
              {
                campo: "assunto",
                mensagem:
                  "Esse texto tem um caractere inválido. Apague e digite de novo.",
              },
            ],
          }),
          { status: 422 }
        )
      })
    )
    abrir()
    await aguardarDetalhe()

    await usuario.click(lado().getByRole("button", { name: "Classificar" }))
    await usuario.type(lado().getByLabelText("Assunto"), "Cobrança")
    await usuario.click(lado().getByRole("button", { name: "Salvar" }))

    expect(
      await screen.findByText(
        "Esse texto tem um caractere inválido. Apague e digite de novo."
      )
    ).toBeInTheDocument()
    // O texto digitado continua na tela: nada se perde na recusa.
    expect(lado().getByLabelText("Assunto")).toHaveValue("Cobrança")
  })
})

describe("resolução e reabertura", () => {
  it("resolve um ticket classificado em aberto", async () => {
    const usuario = userEvent.setup()
    const resolvido = ticket({ resolvido_em: "2026-12-02T09:00:00Z" })
    const chamadas = servir(ticket(), resolvido)
    abrir()
    await aguardarDetalhe()

    await usuario.click(
      screen.getByRole("button", { name: "Marcar como resolvido" })
    )

    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Reabrir" })
      ).toBeInTheDocument()
    )
    expect(chamadas[1]).toMatchObject({
      url: "/api/tickets/7/resolucao",
      metodo: "POST",
    })
    expect(lado().getByText("Resolvido")).toBeInTheDocument()
    expect(
      screen.queryByRole("button", { name: "Marcar como resolvido" })
    ).toBeNull()
  })

  it("reabre um ticket resolvido e mantém o status da triagem", async () => {
    const usuario = userEvent.setup()
    const chamadas = servir(
      ticket({ resolvido_em: "2026-12-02T09:00:00Z" }),
      ticket()
    )
    abrir()
    await aguardarDetalhe()

    await usuario.click(screen.getByRole("button", { name: "Reabrir" }))

    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Marcar como resolvido" })
      ).toBeInTheDocument()
    )
    expect(chamadas[1]).toMatchObject({
      url: "/api/tickets/7/resolucao",
      metodo: "DELETE",
    })
    expect(lado().getByText("Classificado")).toBeInTheDocument()
  })

  it("não oferece resolver um ticket que não está classificado", async () => {
    servir(pendente())
    abrir()
    await aguardarDetalhe()

    expect(
      screen.queryByRole("button", { name: "Marcar como resolvido" })
    ).toBeNull()
    expect(screen.queryByRole("button", { name: "Reabrir" })).toBeNull()
  })

  it("mostra o motivo quando a API recusa a resolução", async () => {
    const usuario = userEvent.setup()
    const recusa = "Só um ticket classificado pode ser marcado como resolvido."
    falharNaAcao(ticket(), 409, recusa)
    abrir()
    await aguardarDetalhe()

    await usuario.click(
      screen.getByRole("button", { name: "Marcar como resolvido" })
    )

    expect(await screen.findByText(recusa)).toBeInTheDocument()
  })
})

describe("estados de falha", () => {
  it("mostra a falha com Tentar novamente e refaz a busca", async () => {
    const usuario = userEvent.setup()
    falhar(500)
    abrir()

    expect(
      await screen.findByText("Não foi possível carregar")
    ).toBeInTheDocument()

    servir(ticket())
    await usuario.click(
      screen.getByRole("button", { name: "Tentar novamente" })
    )

    await waitFor(() =>
      expect(
        screen.getByRole("heading", {
          name: "Cobrança em duplicidade",
          level: 1,
        })
      ).toBeInTheDocument()
    )
  })

  it("explica o ticket que não existe, sem oferecer nova tentativa", async () => {
    falhar(404, "Ticket não encontrado.")
    abrir("/painel/9999")

    expect(await screen.findByText("Ticket não encontrado")).toBeInTheDocument()
    expect(
      screen.queryByRole("button", { name: "Tentar novamente" })
    ).toBeNull()
    expect(
      screen.getByRole("link", { name: "Voltar ao painel" })
    ).toBeInTheDocument()
  })
})

describe("troca de ticket pela lista lateral", () => {
  const MESMA = "Olá! Vamos verificar e responder ainda hoje."

  function doisTickets(sugestao: string | null) {
    const base = (id: number, nome: string) =>
      ticket({
        id,
        nome,
        email: `${nome.split(" ")[0].toLowerCase()}@exemplo.com`,
        classificacao:
          sugestao === null
            ? null
            : {
                ...ticket().classificacao!,
                assunto: `Assunto ${id}`,
                resposta_sugerida: sugestao,
              },
        status: sugestao === null ? "pendente" : "classificado",
      })
    return [base(7, "Ana Souza"), base(8, "Bruno Lima")]
  }

  it("(a) com a mesma sugestão, o texto digitado não passa para o outro ticket", async () => {
    const usuario = userEvent.setup()
    servirVarios({ detalhes: doisTickets(MESMA) })
    abrir("/painel/7")
    await aguardarDetalhe()

    await usuario.clear(caixaDeResposta())
    await usuario.type(caixaDeResposta(), "Rascunho para a Ana.")

    await usuario.click(naLista("Bruno Lima"))

    await waitFor(() =>
      expect(screen.getByText("Ticket 8")).toBeInTheDocument()
    )
    expect(caixaDeResposta()).toHaveValue(MESMA)
  })

  it("(a) sem sugestão nenhuma, o texto digitado não passa para o outro ticket", async () => {
    const usuario = userEvent.setup()
    servirVarios({ detalhes: doisTickets(null) })
    abrir("/painel/7")
    await aguardarDetalhe()

    await usuario.type(caixaDeResposta(), "Rascunho para a Ana.")

    await usuario.click(naLista("Bruno Lima"))

    await waitFor(() =>
      expect(screen.getByText("Ticket 8")).toBeInTheDocument()
    )
    expect(caixaDeResposta()).toHaveValue("")
  })

  it("(a) o e-mail do novo ticket não leva o texto do anterior", async () => {
    const usuario = userEvent.setup()
    servirVarios({ detalhes: doisTickets(null) })
    abrir("/painel/7")
    await aguardarDetalhe()

    await usuario.type(caixaDeResposta(), "Rascunho para a Ana.")
    await usuario.click(naLista("Bruno Lima"))
    await waitFor(() =>
      expect(screen.getByText("Ticket 8")).toBeInTheDocument()
    )

    const endereco = new URL(
      screen
        .getByRole("link", { name: /Responder por e-mail/ })
        .getAttribute("href")!
    )
    expect(endereco.pathname).toBe("bruno@exemplo.com")
    expect(new URLSearchParams(endereco.search).get("body")).toBe("")
  })

  it("(b) o formulário de correção fecha ao trocar de ticket", async () => {
    const usuario = userEvent.setup()
    servirVarios({ detalhes: doisTickets(MESMA) })
    abrir("/painel/7")
    await aguardarDetalhe()

    await usuario.click(lado().getByRole("button", { name: "Corrigir" }))
    expect(lado().getByLabelText("Assunto")).toBeInTheDocument()

    await usuario.click(naLista("Bruno Lima"))

    await waitFor(() =>
      expect(screen.getByText("Ticket 8")).toBeInTheDocument()
    )
    expect(lado().queryByLabelText("Assunto")).toBeNull()
    expect(lado().getByRole("button", { name: "Corrigir" })).toBeInTheDocument()
  })
})

describe("menu e lista acompanham o ticket", () => {
  it("(d) resolver recarrega a lista lateral sem apagar a resposta", async () => {
    const usuario = userEvent.setup()
    const { listas } = servirVarios({ detalhes: [ticket()] })
    abrir("/painel/7")
    await aguardarDetalhe()
    const antes = listas.length

    await usuario.clear(caixaDeResposta())
    await usuario.type(caixaDeResposta(), "Rascunho que não pode sumir.")
    await usuario.click(
      screen.getByRole("button", { name: "Marcar como resolvido" })
    )

    await waitFor(() => expect(listas.length).toBeGreaterThan(antes))
    expect(caixaDeResposta()).toHaveValue("Rascunho que não pode sumir.")
  })

  it("(d) corrigir recarrega a lista lateral", async () => {
    const usuario = userEvent.setup()
    const { listas } = servirVarios({ detalhes: [ticket()] })
    abrir("/painel/7")
    await aguardarDetalhe()
    const antes = listas.length

    await usuario.click(lado().getByRole("button", { name: "Corrigir" }))
    await usuario.click(lado().getByRole("button", { name: "Salvar" }))

    await waitFor(() => expect(listas.length).toBeGreaterThan(antes))
  })
})
