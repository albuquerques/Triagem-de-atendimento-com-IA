import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter, Route, Routes, useLocation } from "react-router"
import { afterEach, describe, expect, it, vi } from "vitest"

import type { TicketDetalhado } from "@/api/detalhe"
import { formatarChegada } from "@/lib/datas"

import { Detalhe } from "./detalhe"

const SUGESTAO = "Vamos verificar a cobrança e responder ainda hoje."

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

/** Serve as respostas na ordem em que forem pedidas e guarda as chamadas; a
 * última resposta vale para os pedidos seguintes. */
function servir(...respostas: TicketDetalhado[]) {
  const chamadas: Chamada[] = []
  let posicao = 0

  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(async (entrada, init) => {
      chamadas.push({
        url: String(entrada),
        metodo: init?.method ?? "GET",
        corpo: init?.body ? JSON.parse(String(init.body)) : null,
      })
      const resposta = respostas[Math.min(posicao, respostas.length - 1)]
      posicao += 1
      return new Response(JSON.stringify(resposta), { status: 200 })
    })
  )

  return chamadas
}

function falhar(status: number, detalhe = "Erro") {
  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(
      async () => new Response(JSON.stringify({ detail: detalhe }), { status })
    )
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
    vi.fn<typeof fetch>(async () => {
      if (primeira) {
        primeira = false
        return new Response(JSON.stringify(inicial), { status: 200 })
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

/** As seções do detalhe têm nome acessível, então cada consulta fica dentro da
 * sua: a classificação vigente e o formulário ao lado mostram os mesmos valores. */
function secao(nome: string | RegExp) {
  return within(screen.getByRole("region", { name: nome }))
}

function formulario() {
  return secao(/^(Corrigir classificação|Classificar manualmente)$/)
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("detalhe do ticket", () => {
  it("mostra Encaminha no topo", async () => {
    servir(ticket())
    abrir()
    await aguardarDetalhe()

    expect(
      within(screen.getByRole("banner")).getByRole("link", {
        name: "Encaminha",
      })
    ).toBeInTheDocument()
  })

  it("mostra o esqueleto enquanto o ticket não chega", () => {
    servir(ticket())
    abrir()

    expect(screen.getByTestId("esqueleto-do-detalhe")).toBeInTheDocument()
  })

  it("busca o ticket do endereço", async () => {
    const chamadas = servir(ticket())
    abrir("/painel/7")
    await aguardarDetalhe()

    expect(chamadas).toEqual([
      { url: "/api/tickets/7", metodo: "GET", corpo: null },
    ])
  })

  it("mostra a mensagem, o cliente e a chegada", async () => {
    servir(
      ticket({
        mensagem: "Primeira linha.\n\nSegunda linha.",
        nome: "Bruno Lima",
        email: "bruno@exemplo.com",
      })
    )
    abrir()
    await aguardarDetalhe()

    expect(
      screen.getByRole("heading", { name: "Ticket 7", level: 1 })
    ).toBeInTheDocument()
    // O texto cru, porque o que importa é a quebra de linha ter sobrevivido.
    expect(screen.getByTestId("mensagem-do-ticket").textContent).toBe(
      "Primeira linha.\n\nSegunda linha."
    )
    expect(screen.getByText("Bruno Lima")).toBeInTheDocument()
    expect(screen.getByText("bruno@exemplo.com")).toBeInTheDocument()
    expect(
      screen.getByText(formatarChegada("2026-12-01T12:00:00Z"))
    ).toBeInTheDocument()
  })

  it("mostra a classificação vigente e quem classificou", async () => {
    servir(ticket())
    abrir()
    await aguardarDetalhe()

    const vigente = secao("Classificação")
    expect(vigente.getByText("Classificado pela IA")).toBeInTheDocument()
    expect(vigente.getByText("Financeiro")).toBeInTheDocument()
    expect(vigente.getByText("Alta")).toBeInTheDocument()
    expect(vigente.getByText("Cobrança em duplicidade")).toBeInTheDocument()
    expect(screen.getByText("Classificado")).toBeInTheDocument()
  })

  it("indica a classificação manual", async () => {
    servir(
      ticket({
        classificacao: { ...ticket().classificacao!, origem: "manual" },
      })
    )
    abrir()
    await aguardarDetalhe()

    expect(
      secao("Classificação").getByText("Classificado manualmente")
    ).toBeInTheDocument()
  })

  it("mostra a sugestão separada da mensagem, com botão de copiar", async () => {
    const usuario = userEvent.setup()
    servir(ticket())
    abrir()
    await aguardarDetalhe()

    const sugestao = secao("Sugestão da IA")
    expect(
      screen.getByRole("heading", { name: "Sugestão da IA", level: 2 })
    ).toBeInTheDocument()
    expect(sugestao.getByText(SUGESTAO)).toBeInTheDocument()
    // Não existe botão de enviar: a resposta sai pelo programa de e-mail.
    expect(screen.queryByRole("button", { name: "Enviar" })).toBeNull()

    await usuario.click(sugestao.getByRole("button", { name: "Copiar" }))

    expect(await navigator.clipboard.readText()).toBe(SUGESTAO)
    expect(
      await screen.findByRole("button", { name: "Copiado" })
    ).toBeInTheDocument()
  })

  it("avisa quando não há sugestão da IA", async () => {
    servir(
      ticket({
        classificacao: {
          ...ticket().classificacao!,
          resposta_sugerida: null,
        },
      })
    )
    abrir()
    await aguardarDetalhe()

    expect(
      secao("Sugestão da IA").getByText("Sem sugestão da IA para este ticket.")
    ).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Copiar" })).toBeNull()
  })

  it("avisa quando o ticket ainda não tem classificação", async () => {
    servir(pendente())
    abrir()
    await aguardarDetalhe()

    expect(
      secao("Classificação").getByText(
        "Este ticket ainda não tem classificação."
      )
    ).toBeInTheDocument()
    expect(
      secao("Sugestão da IA").getByText("Sem sugestão da IA para este ticket.")
    ).toBeInTheDocument()
    expect(screen.getByText("Pendente")).toBeInTheDocument()
  })

  it("volta ao painel preservando os filtros", async () => {
    const usuario = userEvent.setup()
    servir(ticket())
    abrir("/painel/7?resolucao=todos&prioridade=alta")
    await aguardarDetalhe()

    const volta = screen.getByRole("link", { name: "Voltar ao painel" })
    expect(volta).toHaveAttribute(
      "href",
      "/painel?resolucao=todos&prioridade=alta"
    )

    await usuario.click(volta)
    expect(screen.getByLabelText("endereço")).toHaveTextContent(
      "/painel?resolucao=todos&prioridade=alta"
    )
  })
})

describe("responder por e-mail", () => {
  it("abre o programa com destinatário, assunto e sugestão", async () => {
    servir(ticket())
    abrir()
    await aguardarDetalhe()

    const botao = screen.getByRole("link", { name: /Responder por e-mail/ })
    const endereco = new URL(botao.getAttribute("href")!)
    const parametros = new URLSearchParams(endereco.search)

    expect(endereco.protocol).toBe("mailto:")
    expect(endereco.pathname).toBe("ana@exemplo.com")
    expect(parametros.get("subject")).toBe(
      "Atendimento 7 — Cobrança em duplicidade"
    )
    expect(parametros.get("body")).toBe(SUGESTAO)
  })

  it("continua disponível em um ticket sem classificação", async () => {
    servir(pendente())
    abrir()
    await aguardarDetalhe()

    const botao = screen.getByRole("link", { name: /Responder por e-mail/ })
    expect(botao.getAttribute("href")).toContain("mailto:ana@exemplo.com")
  })
})

describe("classificação manual e correção", () => {
  it("parte dos valores da classificação vigente para corrigir", async () => {
    servir(ticket())
    abrir()
    await aguardarDetalhe()

    expect(
      screen.getByRole("heading", { name: "Corrigir classificação" })
    ).toBeInTheDocument()
    expect(screen.getByLabelText("Assunto")).toHaveValue(
      "Cobrança em duplicidade"
    )
    expect(screen.getByLabelText(/Sugestão de resposta/)).toHaveValue(SUGESTAO)
    expect(
      formulario().getByRole("combobox", { name: "Categoria" })
    ).toHaveTextContent("Financeiro")
  })

  it("oferece classificar à mão quando ainda não há classificação", async () => {
    servir(pendente())
    abrir()
    await aguardarDetalhe()

    expect(
      screen.getByRole("heading", { name: "Classificar manualmente" })
    ).toBeInTheDocument()
    expect(screen.getByLabelText("Assunto")).toHaveValue("")
    expect(
      screen.getByRole("button", { name: "Salvar classificação" })
    ).toBeInTheDocument()
  })

  it("envia a correção e mostra o detalhe atualizado", async () => {
    const usuario = userEvent.setup()
    const corrigido = ticket({
      classificacao: {
        origem: "manual",
        categoria: "cancelamento",
        prioridade: "media",
        assunto: "Pedido de cancelamento",
        resposta_sugerida: null,
        criado_em: "2026-12-01T13:00:00Z",
      },
    })
    const chamadas = servir(ticket(), corrigido)
    abrir()
    await aguardarDetalhe()

    const assunto = screen.getByLabelText("Assunto")
    await usuario.clear(assunto)
    await usuario.type(assunto, "Pedido de cancelamento")
    await usuario.clear(screen.getByLabelText(/Sugestão de resposta/))
    await usuario.click(
      formulario().getByRole("combobox", { name: "Categoria" })
    )
    await usuario.click(
      await screen.findByRole("option", { name: "Cancelamento" })
    )

    await usuario.click(screen.getByRole("button", { name: "Salvar correção" }))

    await waitFor(() =>
      expect(
        secao("Classificação").getByText("Classificado manualmente")
      ).toBeInTheDocument()
    )
    const envio = chamadas[1]
    expect(envio.url).toBe("/api/tickets/7/classificacao")
    expect(envio.metodo).toBe("POST")
    expect(envio.corpo).toEqual({
      categoria: "cancelamento",
      prioridade: "alta",
      assunto: "Pedido de cancelamento",
      resposta_sugerida: null,
    })
    expect(
      secao("Sugestão da IA").getByText("Sem sugestão da IA para este ticket.")
    ).toBeInTheDocument()
  })

  it("confirma a gravação sem perder o aviso na troca da classificação", async () => {
    const usuario = userEvent.setup()
    const corrigido = ticket({
      classificacao: {
        origem: "manual",
        categoria: "cancelamento",
        prioridade: "media",
        assunto: "Pedido de cancelamento",
        resposta_sugerida: null,
        criado_em: "2026-12-01T13:00:00Z",
      },
    })
    servir(ticket(), corrigido)
    abrir()
    await aguardarDetalhe()

    // A região viva já está na árvore antes da gravação; o teste guarda esse
    // elemento para conferir que é o mesmo que recebe o texto depois.
    const aviso = screen.getByRole("status")
    expect(aviso).toHaveTextContent("")

    const assunto = screen.getByLabelText("Assunto")
    await usuario.clear(assunto)
    await usuario.type(assunto, "Pedido de cancelamento")
    await usuario.click(screen.getByRole("button", { name: "Salvar correção" }))

    // A classificação vigente muda junto, e o aviso tem de continuar na tela.
    await waitFor(() => expect(aviso).toHaveTextContent("Classificação salva."))
    expect(screen.getByRole("status")).toBe(aviso)
    expect(
      secao("Classificação").getByText("Classificado manualmente")
    ).toBeInTheDocument()
  })

  it("mostra nos campos o que a API gravou", async () => {
    const usuario = userEvent.setup()
    const corrigido = ticket({
      classificacao: {
        ...ticket().classificacao!,
        assunto: "Pedido de cancelamento",
        resposta_sugerida: null,
        criado_em: "2026-12-01T13:00:00Z",
      },
    })
    servir(ticket(), corrigido)
    abrir()
    await aguardarDetalhe()

    const assunto = screen.getByLabelText("Assunto")
    await usuario.clear(assunto)
    await usuario.type(assunto, "  Pedido de cancelamento  ")
    await usuario.click(screen.getByRole("button", { name: "Salvar correção" }))

    await waitFor(() =>
      expect(screen.getByRole("status")).toHaveTextContent(
        "Classificação salva."
      )
    )
    expect(screen.getByLabelText("Assunto")).toHaveValue(
      "Pedido de cancelamento"
    )
    expect(screen.getByLabelText(/Sugestão de resposta/)).toHaveValue("")
  })

  it("tira o aviso de gravação assim que um campo muda", async () => {
    const usuario = userEvent.setup()
    servir(pendente(), ticket())
    abrir()
    await aguardarDetalhe()

    await usuario.type(screen.getByLabelText("Assunto"), "Cobrança indevida")
    await usuario.click(
      screen.getByRole("button", { name: "Salvar classificação" })
    )
    expect(await screen.findByText("Classificação salva.")).toBeInTheDocument()

    await usuario.type(screen.getByLabelText("Assunto"), " urgente")

    expect(screen.queryByText("Classificação salva.")).toBeNull()
  })

  it("classifica um pendente e deixa o ticket classificado", async () => {
    const usuario = userEvent.setup()
    const chamadas = servir(pendente(), ticket())
    abrir()
    await aguardarDetalhe()

    await usuario.type(screen.getByLabelText("Assunto"), "Cobrança indevida")
    await usuario.click(
      screen.getByRole("button", { name: "Salvar classificação" })
    )

    await waitFor(() =>
      expect(
        secao("Classificação").getByText("Classificado pela IA")
      ).toBeInTheDocument()
    )
    expect(chamadas[1].corpo).toMatchObject({
      assunto: "Cobrança indevida",
      resposta_sugerida: null,
    })
  })

  it("pede o assunto antes de enviar", async () => {
    const usuario = userEvent.setup()
    const chamadas = servir(pendente())
    abrir()
    await aguardarDetalhe()

    await usuario.click(
      screen.getByRole("button", { name: "Salvar classificação" })
    )

    expect(
      await screen.findByText("Escreva o assunto do ticket.")
    ).toBeInTheDocument()
    expect(chamadas).toHaveLength(1)
    expect(screen.getByLabelText("Assunto")).toHaveFocus()
  })

  it("mostra o erro que a API aponta no campo", async () => {
    const usuario = userEvent.setup()
    let primeira = true
    vi.stubGlobal(
      "fetch",
      vi.fn<typeof fetch>(async () => {
        if (primeira) {
          primeira = false
          return new Response(JSON.stringify(pendente()), { status: 200 })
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

    await usuario.type(screen.getByLabelText("Assunto"), "Cobrança")
    await usuario.click(
      screen.getByRole("button", { name: "Salvar classificação" })
    )

    expect(
      await screen.findByText(
        "Esse texto tem um caractere inválido. Apague e digite de novo."
      )
    ).toBeInTheDocument()
    // O texto digitado continua na tela: nada se perde na recusa.
    expect(screen.getByLabelText("Assunto")).toHaveValue("Cobrança")
  })
})

describe("resolução e reabertura", () => {
  it("resolve um ticket classificado em aberto", async () => {
    const usuario = userEvent.setup()
    const resolvido = ticket({ resolvido_em: "2026-12-02T09:00:00Z" })
    const chamadas = servir(ticket(), resolvido)
    abrir()
    await aguardarDetalhe()

    expect(screen.getByText("Em aberto")).toBeInTheDocument()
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
    expect(
      screen.getByText(
        `Resolvido em ${formatarChegada("2026-12-02T09:00:00Z")}`
      )
    ).toBeInTheDocument()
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
      expect(screen.getByText("Em aberto")).toBeInTheDocument()
    )
    expect(chamadas[1]).toMatchObject({
      url: "/api/tickets/7/resolucao",
      metodo: "DELETE",
    })
    expect(screen.getByText("Classificado")).toBeInTheDocument()
    expect(
      screen.getByRole("button", { name: "Marcar como resolvido" })
    ).toBeInTheDocument()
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
        screen.getByRole("heading", { name: "Ticket 7", level: 1 })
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
