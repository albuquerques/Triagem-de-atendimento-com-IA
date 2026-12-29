import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter, Route, Routes, useLocation } from "react-router"
import { afterEach, describe, expect, it, vi } from "vitest"

import type { MensagemDaConversa, TicketDetalhado } from "@/api/detalhe"
import type { Contagens } from "@/api/painel"
import { AVISO_DE_ENTREGA_INCERTA } from "@/componentes/conversa"
import { SEM_REGRA } from "@/componentes/regras-da-sugestao"
import { formatarChegada, formatarHora } from "@/lib/datas"
import { INTERVALO_DE_ATUALIZACAO } from "@/paginas/painel"

import { Detalhe } from "./detalhe"

const SUGESTAO = "Vamos verificar a cobrança e responder ainda hoje."
const CONTAGENS: Contagens = { abertos: 3, revisao_manual: 1, resolvidos: 2 }

function ticket(mudancas: Partial<TicketDetalhado> = {}): TicketDetalhado {
  return {
    id: 7,
    nome: "Ana Souza",
    email: "ana@exemplo.com",
    mensagem: "Minha fatura veio com valor errado.",
    canal: "formulario",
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
    ],
    classificacao: {
      origem: "ia",
      categoria: "financeiro",
      prioridade: "alta",
      assunto: "Cobrança em duplicidade",
      resposta_sugerida: SUGESTAO,
      criado_em: "2026-12-01T12:05:00Z",
      regras: [],
    },
    ...mudancas,
  }
}

function pendente(mudancas: Partial<TicketDetalhado> = {}): TicketDetalhado {
  return ticket({ status: "pendente", classificacao: null, ...mudancas })
}

/** Um UUID versão 4, que é o que a API exige na chave de envio. */
const CHAVE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i

function doCliente(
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

function doAtendente(
  mudancas: Partial<MensagemDaConversa> = {}
): MensagemDaConversa {
  return {
    id: 2,
    autor: "atendente",
    texto: "Já estamos verificando a cobrança.",
    criado_em: "2026-12-01T12:10:00Z",
    envio: { estado: "enviado", tentativas: 1, erro: null },
    ...mudancas,
  }
}

/** Ticket do Telegram: sem e-mail, como a maioria, e com a conversa. */
function noTelegram(mudancas: Partial<TicketDetalhado> = {}): TicketDetalhado {
  return ticket({
    canal: "telegram",
    email: null,
    conversa: [doCliente()],
    ...mudancas,
  })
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
      // A procedência da sugestão busca o artigo atual de cada regra usada.
      // Sem base respondendo, o bloco só deixa de avisar que a regra mudou:
      // o texto que ele mostra é sempre o da época, guardado no ticket.
      if (url.startsWith("/api/artigos")) {
        return new Response("{}", { status: 404 })
      }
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
/** O detalhe visto como linha do painel, que é o que a lista lateral mostra. */
function comoLinha(item: TicketDetalhado) {
  return {
    id: item.id,
    nome: item.nome,
    status: item.status,
    criado_em: item.criado_em,
    resolvido_em: item.resolvido_em,
    categoria: item.classificacao?.categoria ?? null,
    prioridade: item.classificacao?.prioridade ?? null,
    assunto: item.classificacao?.assunto ?? null,
    resumo: item.mensagem,
    canal: item.canal,
    aguardando_resposta: false,
  }
}

function servirVarios({ detalhes, lista = detalhes }: Cenario) {
  const chamadas: Chamada[] = []
  const listas: string[] = []
  const contagens: string[] = []

  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(async (entrada, init) => {
      const url = String(entrada)
      // A procedência da sugestão busca o artigo atual de cada regra usada.
      // Sem base respondendo, o bloco só deixa de avisar que a regra mudou:
      // o texto que ele mostra é sempre o da época, guardado no ticket.
      if (url.startsWith("/api/artigos")) {
        return new Response("{}", { status: 404 })
      }
      if (url.startsWith("/api/contagens")) {
        contagens.push(url)
        return Response.json(CONTAGENS)
      }
      if (url.startsWith("/api/tickets?")) {
        listas.push(url)
        return Response.json(lista.map(comoLinha))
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

/** Serve o detalhe de um ticket do Telegram.
 *
 * O GET devolve o ticket que estiver valendo, então o teste pode trocá-lo para
 * simular a atualização automática. O POST passa por `responderPost`, que o
 * teste troca para simular a recusa da API ou a chave repetida.
 */
function servirTelegram(...iniciais: TicketDetalhado[]) {
  const chamadas: Chamada[] = []
  const servico: {
    chamadas: Chamada[]
    /** O que o GET devolve; o teste troca para simular a atualização automática. */
    tickets: TicketDetalhado[]
    /** O que o POST responde. O teste troca para simular a recusa da API, a
     * chave repetida ou uma resposta que demora a chegar. */
    responderPost: (chamada: Chamada) => Response | Promise<Response>
  } = {
    chamadas,
    tickets: iniciais,
    responderPost: () => Response.json(doAtendente(), { status: 201 }),
  }

  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(async (entrada, init) => {
      const url = String(entrada)
      // A procedência da sugestão busca o artigo atual de cada regra usada.
      // Sem base respondendo, o bloco só deixa de avisar que a regra mudou:
      // o texto que ele mostra é sempre o da época, guardado no ticket.
      if (url.startsWith("/api/artigos")) {
        return new Response("{}", { status: 404 })
      }
      if (url.startsWith("/api/contagens")) return Response.json(CONTAGENS)
      if (url.startsWith("/api/tickets?")) {
        return Response.json(servico.tickets.map(comoLinha))
      }

      const chamada: Chamada = {
        url,
        metodo: init?.method ?? "GET",
        corpo: init?.body ? JSON.parse(String(init.body)) : null,
      }
      chamadas.push(chamada)

      if (chamada.metodo !== "GET") return servico.responderPost(chamada)

      const pedido = Number(url.match(/\/api\/tickets\/(\d+)/)?.[1])
      const achado = servico.tickets.find((item) => item.id === pedido)
      return Response.json(achado ?? servico.tickets[0])
    })
  )

  return servico
}

/** Uma resposta que só chega quando o teste mandar, para provar o que acontece
 * enquanto o pedido está em voo. */
function demorada(resposta: () => Response) {
  let liberar: () => void = () => {}
  const responder = () =>
    new Promise<Response>((ok) => {
      liberar = () => ok(resposta())
    })

  return { responder, liberar: () => liberar() }
}

/** Só as chamadas de escrita, que são as que cada teste de envio confere. */
function postagens(chamadas: Chamada[]) {
  return chamadas.filter((chamada) => chamada.metodo === "POST")
}

function botaoDeEnvio() {
  return screen.getByRole("button", { name: "Enviar pelo Telegram" })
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
      // A procedência da sugestão busca o artigo atual de cada regra usada.
      // Sem base respondendo, o bloco só deixa de avisar que a regra mudou:
      // o texto que ele mostra é sempre o da época, guardado no ticket.
      if (url.startsWith("/api/artigos")) {
        return new Response("{}", { status: 404 })
      }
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
      // A procedência da sugestão busca o artigo atual de cada regra usada.
      // Sem base respondendo, o bloco só deixa de avisar que a regra mudou:
      // o texto que ele mostra é sempre o da época, guardado no ticket.
      if (url.startsWith("/api/artigos")) {
        return new Response("{}", { status: 404 })
      }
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

describe("procedência da sugestão", () => {
  const REGRA = {
    artigo_id: 4,
    titulo: "Prazo de reembolso",
    conteudo: "O reembolso integral vale por sete dias.",
  }

  it("mostra as regras da empresa que a classificação usou", async () => {
    servir(
      ticket({
        classificacao: { ...ticket().classificacao!, regras: [REGRA] },
      })
    )
    abrir()
    await aguardarDetalhe()

    expect(screen.getByText("Baseada em")).toBeInTheDocument()
    expect(
      screen.getByRole("button", { name: /Prazo de reembolso/ })
    ).toBeInTheDocument()
    expect(screen.queryByText(SEM_REGRA)).toBeNull()
  })

  it("a regra abre e mostra o texto da época", async () => {
    const usuario = userEvent.setup()
    servir(
      ticket({
        classificacao: { ...ticket().classificacao!, regras: [REGRA] },
      })
    )
    abrir()
    await aguardarDetalhe()

    await usuario.click(screen.getByRole("button", { name: /Prazo/ }))

    expect(screen.getByText(REGRA.conteudo)).toBeInTheDocument()
    expect(
      screen.getByRole("link", { name: "Ver a regra na base" })
    ).toHaveAttribute("href", "/painel/base/4")
  })

  it("a sugestão da IA sem regra diz que nenhuma foi usada", async () => {
    servir(ticket())
    abrir()
    await aguardarDetalhe()

    expect(screen.getByText(SEM_REGRA)).toBeInTheDocument()
    expect(screen.queryByText("Baseada em")).toBeNull()
  })

  it("a classificação manual não fala em regra da empresa", async () => {
    servir(
      ticket({
        classificacao: { ...ticket().classificacao!, origem: "manual" },
      })
    )
    abrir()
    await aguardarDetalhe()

    expect(screen.queryByText(SEM_REGRA)).toBeNull()
  })

  it("o ticket pendente não fala em regra: ainda não há sugestão", async () => {
    servir(pendente())
    abrir()
    await aguardarDetalhe()

    expect(screen.queryByText(SEM_REGRA)).toBeNull()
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

  it("no ticket pendente, a caixa diz que a IA ainda está analisando", async () => {
    servir(pendente())
    abrir()
    await aguardarDetalhe()

    expect(screen.queryByText("Sugestão da IA")).toBeNull()
    expect(caixaDeResposta()).toHaveValue("")
    expect(caixaDeResposta()).toHaveAttribute(
      "placeholder",
      "A IA ainda está analisando. Você já pode responder."
    )
  })

  it("com a análise terminada e sem sugestão, a caixa diz que não há", async () => {
    servir(
      ticket({
        classificacao: { ...ticket().classificacao!, resposta_sugerida: null },
      })
    )
    abrir()
    await aguardarDetalhe()

    expect(screen.queryByText("Sugestão da IA")).toBeNull()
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
        regras: [],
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

  it("a correção salva reinicia a caixa mesmo com rascunho", async () => {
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

    // Salvar é ação de uma pessoa, que acabou de escrever a sugestão: diferente
    // da atualização automática, ela manda mesmo havendo rascunho na caixa.
    await usuario.clear(caixaDeResposta())
    await usuario.type(caixaDeResposta(), "Rascunho que será trocado.")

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
        // A procedência da sugestão busca o artigo atual de cada regra usada.
        // Sem base respondendo, o bloco só deixa de avisar que a regra mudou:
        // o texto que ele mostra é sempre o da época, guardado no ticket.
        if (url.startsWith("/api/artigos")) {
          return new Response("{}", { status: 404 })
        }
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

describe("conversa do Telegram", () => {
  it("mostra as falas em ordem, com o autor de cada uma", async () => {
    servirTelegram(
      noTelegram({
        conversa: [
          doCliente(),
          doAtendente(),
          {
            id: 3,
            autor: "sistema",
            texto: "Só conseguimos ler mensagens de texto.",
            criado_em: "2026-12-01T12:20:00Z",
            envio: { estado: "enviado", tentativas: 1, erro: null },
          },
        ],
      })
    )
    abrir()
    await aguardarDetalhe()

    const falas = within(screen.getByTestId("conversa")).getAllByRole(
      "listitem"
    )
    expect(falas).toHaveLength(3)
    expect(falas[0]).toHaveTextContent("Minha fatura veio com valor errado.")
    // O nome do cliente acompanha a fala dele; o aviso automático não tem autor.
    expect(falas[0]).toHaveTextContent("Ana Souza")
    expect(falas[1]).toHaveTextContent("Já estamos verificando a cobrança.")
    expect(falas[2]).toHaveTextContent("Só conseguimos ler mensagens de texto.")
  })

  it("mostra a data e o estado do envio em cada mensagem enviada", async () => {
    servirTelegram(
      noTelegram({
        conversa: [
          doCliente(),
          doAtendente({
            envio: { estado: "pendente", tentativas: 0, erro: null },
          }),
        ],
      })
    )
    abrir()
    await aguardarDetalhe()

    const conversa = within(screen.getByTestId("conversa"))
    expect(conversa.getByText("Na fila")).toBeInTheDocument()
    expect(
      conversa.getByText(formatarHora("2026-12-01T12:10:00Z"))
    ).toBeInTheDocument()
    // A mensagem do cliente não tem envio para acompanhar.
    expect(conversa.queryByText("Enviado")).toBeNull()
  })

  it("o ticket do formulário mantém a tela de hoje", async () => {
    servir(ticket())
    abrir()
    await aguardarDetalhe()

    expect(screen.getByTestId("mensagem-do-ticket")).toBeInTheDocument()
    expect(screen.queryByTestId("conversa")).toBeNull()
    expect(
      screen.getByRole("link", { name: /Responder por e-mail/ })
    ).toBeInTheDocument()
    expect(
      screen.queryByRole("button", { name: "Enviar pelo Telegram" })
    ).toBeNull()
  })

  it("o ticket do Telegram responde pelo Telegram, e não por e-mail", async () => {
    servirTelegram(noTelegram())
    abrir()
    await aguardarDetalhe()

    expect(botaoDeEnvio()).toBeInTheDocument()
    expect(
      screen.queryByRole("link", { name: /Responder por e-mail/ })
    ).toBeNull()
    // Sem e-mail, a coluna de dados mostra o travessão no lugar do endereço.
    expect(lado().getByText("Telegram")).toBeInTheDocument()
    expect(lado().getAllByText("—").length).toBeGreaterThan(0)
  })

  it("o ticket do Telegram resolvido não oferece envio", async () => {
    servirTelegram(noTelegram({ resolvido_em: "2026-12-02T09:00:00Z" }))
    abrir()
    await aguardarDetalhe()

    expect(
      screen.queryByRole("button", { name: "Enviar pelo Telegram" })
    ).toBeNull()
    expect(
      screen.getByText(
        "Este ticket está resolvido. Reabra o ticket para responder pelo Telegram."
      )
    ).toBeInTheDocument()
  })
})

describe("envio da resposta pelo Telegram", () => {
  it("envia o texto da caixa com uma chave UUID e esvazia a caixa", async () => {
    const usuario = userEvent.setup()
    const servico = servirTelegram(noTelegram())
    abrir()
    await aguardarDetalhe()

    expect(caixaDeResposta()).toHaveValue(SUGESTAO)
    await usuario.click(botaoDeEnvio())

    await waitFor(() => expect(caixaDeResposta()).toHaveValue(""))
    const [envio] = postagens(servico.chamadas)
    expect(envio.url).toBe("/api/tickets/7/mensagens")
    expect(envio.corpo).toMatchObject({ texto: SUGESTAO })
    expect((envio.corpo as { chave: string }).chave).toMatch(CHAVE)
    // A mensagem gravada entra na conversa sem uma segunda viagem até a API.
    expect(
      screen.getByText("Já estamos verificando a cobrança.")
    ).toBeInTheDocument()
  })

  it("tentar de novo com o mesmo texto repete a chave; o texto alterado gera outra", async () => {
    const usuario = userEvent.setup()
    const servico = servirTelegram(noTelegram())
    servico.responderPost = () =>
      new Response(JSON.stringify({ detail: "A API respondeu 503." }), {
        status: 503,
      })
    abrir()
    await aguardarDetalhe()

    await usuario.click(botaoDeEnvio())
    expect(await screen.findByText("A API respondeu 503.")).toBeInTheDocument()
    // O texto continua na caixa para a nova tentativa.
    expect(caixaDeResposta()).toHaveValue(SUGESTAO)

    await usuario.click(botaoDeEnvio())
    await waitFor(() => expect(postagens(servico.chamadas)).toHaveLength(2))

    const chaves = postagens(servico.chamadas).map(
      (chamada) => (chamada.corpo as { chave: string }).chave
    )
    expect(chaves[1]).toBe(chaves[0])

    await usuario.type(caixaDeResposta(), " Obrigado pela paciência.")
    await usuario.click(botaoDeEnvio())
    await waitFor(() => expect(postagens(servico.chamadas)).toHaveLength(3))

    const terceira = (postagens(servico.chamadas)[2].corpo as { chave: string })
      .chave
    expect(terceira).not.toBe(chaves[0])
    expect(terceira).toMatch(CHAVE)
  })

  it("a chave repetida não acrescenta a mesma mensagem duas vezes", async () => {
    const usuario = userEvent.setup()
    const servico = servirTelegram(noTelegram())
    // O 200 da API devolve a mensagem que já estava gravada.
    servico.responderPost = () => Response.json(doAtendente(), { status: 200 })
    servico.tickets = [noTelegram({ conversa: [doCliente(), doAtendente()] })]
    abrir()
    await aguardarDetalhe()

    await usuario.click(botaoDeEnvio())

    await waitFor(() => expect(caixaDeResposta()).toHaveValue(""))
    expect(
      screen.getAllByText("Já estamos verificando a cobrança.")
    ).toHaveLength(1)
  })

  it("pede o texto antes de enviar", async () => {
    const usuario = userEvent.setup()
    const servico = servirTelegram(noTelegram())
    abrir()
    await aguardarDetalhe()

    await usuario.clear(caixaDeResposta())
    await usuario.click(botaoDeEnvio())

    expect(
      await screen.findByText("Escreva a resposta antes de enviar.")
    ).toBeInTheDocument()
    expect(postagens(servico.chamadas)).toHaveLength(0)
  })

  it("depois de enviar, a faixa da sugestão sai junto com o texto", async () => {
    const usuario = userEvent.setup()
    servirTelegram(noTelegram())
    abrir()
    await aguardarDetalhe()
    expect(screen.getByText("Sugestão da IA")).toBeInTheDocument()
    expect(caixaDeResposta()).toHaveValue(SUGESTAO)

    await usuario.click(botaoDeEnvio())

    await waitFor(() => expect(caixaDeResposta()).toHaveValue(""))
    // A faixa anuncia uma sugestão que está na caixa; com a caixa vazia, ela
    // anunciaria um texto que o atendente não tem mais diante de si.
    expect(screen.queryByText("Sugestão da IA")).toBeNull()
    expect(caixaDeResposta()).toHaveAttribute(
      "placeholder",
      "Escreva a resposta."
    )
  })

  it("a sugestão preenche a caixa só antes da primeira resposta do atendente", async () => {
    servirTelegram(noTelegram({ conversa: [doCliente(), doAtendente()] }))
    abrir()
    await aguardarDetalhe()

    expect(caixaDeResposta()).toHaveValue("")
    expect(screen.queryByText("Sugestão da IA")).toBeNull()
    expect(caixaDeResposta()).toHaveAttribute(
      "placeholder",
      "Escreva a resposta."
    )
  })
})

describe("reenvio de uma mensagem que falhou", () => {
  const BLOQUEADO = "O cliente bloqueou o bot."
  const INCERTO = "Resultado incerto: a mensagem pode ter sido entregue."

  function comFalha(erro: string) {
    return noTelegram({
      conversa: [
        doCliente(),
        doAtendente({
          id: 3,
          envio: { estado: "falhou", tentativas: 3, erro },
        }),
      ],
    })
  }

  it("mostra o motivo e reenvia pela rota da mensagem", async () => {
    const usuario = userEvent.setup()
    const servico = servirTelegram(comFalha(BLOQUEADO))
    servico.responderPost = () =>
      Response.json(
        doAtendente({
          id: 3,
          envio: { estado: "pendente", tentativas: 0, erro: null },
        })
      )
    abrir()
    await aguardarDetalhe()

    expect(screen.getByText(BLOQUEADO)).toBeInTheDocument()
    await usuario.click(screen.getByRole("button", { name: "Reenviar" }))

    await waitFor(() =>
      expect(postagens(servico.chamadas)[0]?.url).toBe(
        "/api/tickets/7/mensagens/3/reenvio"
      )
    )
    await waitFor(() => expect(screen.getByText("Na fila")).toBeInTheDocument())
    expect(screen.queryByText(BLOQUEADO)).toBeNull()
  })

  it("pede confirmação quando a mensagem pode ter sido entregue", async () => {
    const usuario = userEvent.setup()
    const servico = servirTelegram(comFalha(INCERTO))
    abrir()
    await aguardarDetalhe()

    await usuario.click(screen.getByRole("button", { name: "Reenviar" }))

    expect(screen.getByText(AVISO_DE_ENTREGA_INCERTA)).toBeInTheDocument()
    expect(postagens(servico.chamadas)).toHaveLength(0)

    await usuario.click(screen.getByRole("button", { name: "Cancelar" }))
    expect(screen.queryByText(AVISO_DE_ENTREGA_INCERTA)).toBeNull()
    expect(postagens(servico.chamadas)).toHaveLength(0)

    await usuario.click(screen.getByRole("button", { name: "Reenviar" }))
    await usuario.click(
      screen.getByRole("button", { name: "Reenviar mesmo assim" })
    )

    await waitFor(() => expect(postagens(servico.chamadas)).toHaveLength(1))
  })

  it("mostra o motivo quando a API recusa o reenvio", async () => {
    const usuario = userEvent.setup()
    const recusa = "Só uma mensagem que falhou pode ser reenviada."
    const servico = servirTelegram(comFalha(BLOQUEADO))
    servico.responderPost = () =>
      new Response(JSON.stringify({ detail: recusa }), { status: 409 })
    abrir()
    await aguardarDetalhe()

    await usuario.click(screen.getByRole("button", { name: "Reenviar" }))

    expect(await screen.findByText(recusa)).toBeInTheDocument()
  })
})

describe("atualização automática do detalhe", () => {
  it("traz a mensagem nova sem apagar o que está sendo escrito", async () => {
    vi.useFakeTimers()
    const servico = servirTelegram(noTelegram())
    abrir()
    await vi.waitFor(() =>
      expect(
        screen.queryByTestId("esqueleto-do-detalhe")
      ).not.toBeInTheDocument()
    )

    // Escrever com `fireEvent` em vez de `userEvent`: o relógio falso é o que
    // dispara a atualização, e a digitação com atraso não convive com ele.
    fireEvent.change(caixaDeResposta(), {
      target: { value: "Rascunho em andamento." },
    })

    servico.tickets = [
      noTelegram({
        conversa: [
          doCliente(),
          doCliente({
            id: 9,
            texto: "Tem alguma novidade?",
            criado_em: "2026-12-01T12:30:00Z",
          }),
        ],
      }),
    ]
    await vi.advanceTimersByTimeAsync(INTERVALO_DE_ATUALIZACAO)

    await vi.waitFor(() =>
      expect(screen.getByText("Tem alguma novidade?")).toBeInTheDocument()
    )
    expect(caixaDeResposta()).toHaveValue("Rascunho em andamento.")
    vi.useRealTimers()
  })

  it("a sugestão que chega da triagem não apaga o rascunho", async () => {
    vi.useFakeTimers()
    const servico = servirTelegram(
      noTelegram({ status: "pendente", classificacao: null })
    )
    abrir()
    await vi.waitFor(() =>
      expect(
        screen.queryByTestId("esqueleto-do-detalhe")
      ).not.toBeInTheDocument()
    )

    fireEvent.change(caixaDeResposta(), {
      target: { value: "Rascunho em andamento." },
    })

    // A triagem termina entre dois ciclos: o ticket volta classificado, com a
    // sugestão da IA, no mesmo ticket que está aberto.
    servico.tickets = [noTelegram()]
    await vi.advanceTimersByTimeAsync(INTERVALO_DE_ATUALIZACAO)

    await vi.waitFor(() =>
      expect(lado().getByText("Classificado pela IA")).toBeInTheDocument()
    )
    expect(caixaDeResposta()).toHaveValue("Rascunho em andamento.")
    vi.useRealTimers()
  })

  it("a sugestão que chega da triagem preenche a caixa intocada", async () => {
    vi.useFakeTimers()
    const servico = servirTelegram(
      noTelegram({ status: "pendente", classificacao: null })
    )
    abrir()
    await vi.waitFor(() =>
      expect(
        screen.queryByTestId("esqueleto-do-detalhe")
      ).not.toBeInTheDocument()
    )
    expect(caixaDeResposta()).toHaveValue("")

    servico.tickets = [noTelegram()]
    await vi.advanceTimersByTimeAsync(INTERVALO_DE_ATUALIZACAO)

    await vi.waitFor(() => expect(caixaDeResposta()).toHaveValue(SUGESTAO))
    expect(screen.getByText("Sugestão da IA")).toBeInTheDocument()
    vi.useRealTimers()
  })

  it("não busca de novo um ticket do formulário já classificado", async () => {
    vi.useFakeTimers()
    const chamadas = servir(ticket())
    abrir()
    await vi.waitFor(() =>
      expect(
        screen.queryByTestId("esqueleto-do-detalhe")
      ).not.toBeInTheDocument()
    )

    await vi.advanceTimersByTimeAsync(INTERVALO_DE_ATUALIZACAO * 3)

    expect(chamadas).toHaveLength(1)
    vi.useRealTimers()
  })
})

describe("ação que termina depois de a pessoa trocar de ticket", () => {
  /** Dois tickets do Telegram, para a troca acontecer pela lista lateral. */
  function doisTickets() {
    return [
      noTelegram({ id: 7, nome: "Ana Souza" }),
      noTelegram({
        id: 8,
        nome: "Bruno Lima",
        classificacao: null,
        status: "pendente",
      }),
    ]
  }

  async function irParaOBruno(usuario: ReturnType<typeof userEvent.setup>) {
    await usuario.click(naLista("Bruno Lima"))
    await waitFor(() =>
      expect(screen.getByText("Ticket 8")).toBeInTheDocument()
    )
  }

  it("(a) o envio que chega tarde não prende a tela nem apaga o outro rascunho", async () => {
    const usuario = userEvent.setup()
    const servico = servirTelegram(...doisTickets())
    const atrasada = demorada(() =>
      Response.json(doAtendente(), { status: 201 })
    )
    servico.responderPost = atrasada.responder
    abrir("/painel/7")
    await aguardarDetalhe()

    await usuario.click(botaoDeEnvio())
    await waitFor(() => expect(postagens(servico.chamadas)).toHaveLength(1))

    await irParaOBruno(usuario)
    fireEvent.change(caixaDeResposta(), {
      target: { value: "Rascunho do Bruno." },
    })

    // A resposta do envio da Ana chega agora, com o Bruno na tela.
    await act(async () => {
      atrasada.liberar()
    })

    expect(screen.queryByTestId("esqueleto-do-detalhe")).toBeNull()
    expect(screen.getByText("Ticket 8")).toBeInTheDocument()
    expect(caixaDeResposta()).toHaveValue("Rascunho do Bruno.")
    // A resposta da Ana não entrou na conversa do Bruno.
    expect(screen.queryByText("Já estamos verificando a cobrança.")).toBeNull()
  })

  it("(a) resolver que chega tarde não muda o ticket que está na tela", async () => {
    const usuario = userEvent.setup()
    const servico = servirTelegram(...doisTickets())
    const atrasada = demorada(() =>
      Response.json(noTelegram({ id: 7, resolvido_em: "2026-12-02T09:00:00Z" }))
    )
    servico.responderPost = atrasada.responder
    abrir("/painel/7")
    await aguardarDetalhe()

    await usuario.click(
      screen.getByRole("button", { name: "Marcar como resolvido" })
    )
    await waitFor(() => expect(postagens(servico.chamadas)).toHaveLength(1))

    await irParaOBruno(usuario)
    fireEvent.change(caixaDeResposta(), {
      target: { value: "Rascunho do Bruno." },
    })

    await act(async () => {
      atrasada.liberar()
    })

    expect(screen.queryByTestId("esqueleto-do-detalhe")).toBeNull()
    expect(screen.getByText("Ticket 8")).toBeInTheDocument()
    expect(caixaDeResposta()).toHaveValue("Rascunho do Bruno.")
    // O Bruno continua aberto: a resolução da Ana não o resolveu.
    expect(screen.queryByRole("button", { name: "Reabrir" })).toBeNull()
  })
})

describe("caixa travada durante o envio", () => {
  it("(b) o que se digita enquanto o envio está em voo não se perde", async () => {
    const usuario = userEvent.setup()
    const servico = servirTelegram(noTelegram())
    const atrasada = demorada(() =>
      Response.json(doAtendente(), { status: 201 })
    )
    servico.responderPost = atrasada.responder
    abrir()
    await aguardarDetalhe()

    await usuario.click(botaoDeEnvio())

    await waitFor(() => expect(caixaDeResposta()).toHaveAttribute("readonly"))
    // O aviso diz por que a caixa não aceita texto, em vez de só não responder.
    expect(
      screen.getByText(
        "Enviando pelo Telegram. A caixa fica travada até a resposta chegar."
      )
    ).toBeInTheDocument()

    await usuario.type(caixaDeResposta(), " e mais isto")
    expect(caixaDeResposta()).toHaveValue(SUGESTAO)

    await act(async () => {
      atrasada.liberar()
    })

    expect(caixaDeResposta()).toHaveValue("")
    expect(caixaDeResposta()).not.toHaveAttribute("readonly")
  })
})

describe("conversa que anda durante o envio", () => {
  it("(c) a mensagem do cliente que chega no meio do envio continua na tela", async () => {
    vi.useFakeTimers()
    const servico = servirTelegram(noTelegram())
    const atrasada = demorada(() =>
      Response.json(doAtendente(), { status: 201 })
    )
    servico.responderPost = atrasada.responder
    abrir()
    await vi.waitFor(() =>
      expect(
        screen.queryByTestId("esqueleto-do-detalhe")
      ).not.toBeInTheDocument()
    )

    fireEvent.click(botaoDeEnvio())
    await vi.waitFor(() => expect(postagens(servico.chamadas)).toHaveLength(1))

    // Com o envio em voo, a atualização automática traz uma fala nova do cliente.
    servico.tickets = [
      noTelegram({
        conversa: [
          doCliente(),
          doCliente({
            id: 9,
            texto: "Tem alguma novidade?",
            criado_em: "2026-12-01T12:30:00Z",
          }),
        ],
      }),
    ]
    await vi.advanceTimersByTimeAsync(INTERVALO_DE_ATUALIZACAO)
    await vi.waitFor(() =>
      expect(screen.getByText("Tem alguma novidade?")).toBeInTheDocument()
    )

    await act(async () => {
      atrasada.liberar()
    })

    expect(
      screen.getByText("Já estamos verificando a cobrança.")
    ).toBeInTheDocument()
    // A fala do cliente não pode sumir até o próximo ciclo.
    expect(screen.getByText("Tem alguma novidade?")).toBeInTheDocument()
    vi.useRealTimers()
  })
})
