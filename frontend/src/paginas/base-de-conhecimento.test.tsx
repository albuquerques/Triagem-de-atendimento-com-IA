import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter, Route, Routes, useLocation } from "react-router"
import { afterEach, describe, expect, it, vi } from "vitest"

import type { Artigo } from "@/api/artigos"
import type { Contagens } from "@/api/painel"

import {
  BaseDeConhecimento,
  SUBTITULO_DA_FALHA,
  avisoDaDesativacao,
} from "./base-de-conhecimento"

const CONTAGENS: Contagens = { abertos: 3, revisao_manual: 1, resolvidos: 2 }

function artigo(mudancas: Partial<Artigo> = {}): Artigo {
  return {
    id: 1,
    chave: null,
    titulo: "Prazo de reembolso",
    conteudo: "O reembolso integral vale por sete dias.",
    categoria: "financeiro",
    ativo: true,
    criado_em: "2026-12-01T12:00:00Z",
    atualizado_em: "2026-12-01T12:00:00Z",
    ...mudancas,
  }
}

const SENHA = artigo({
  id: 2,
  titulo: "Senha esquecida",
  conteudo: "Oriente o cliente a usar o link de recuperação.",
  categoria: "acesso_conta",
})
const HORARIO = artigo({
  id: 3,
  titulo: "Horário de atendimento",
  conteudo: "Das 9h às 18h, de segunda a sexta.",
  categoria: null,
  ativo: false,
  chave: "horario_atendimento",
})

type Chamada = { url: string; metodo: string }

/** Serve a lista e as ações da base. As contagens do menu respondem à parte:
 * são de outra rota, e as chamadas delas não entram na conta do teste. */
function servir(lista: Artigo[], mudado?: Artigo) {
  const chamadas: Chamada[] = []

  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(async (entrada, init) => {
      const url = String(entrada)
      if (url.startsWith("/api/contagens")) return Response.json(CONTAGENS)

      chamadas.push({ url, metodo: init?.method ?? "GET" })
      if (url.includes("/ativacao")) {
        return Response.json(mudado ?? lista[0])
      }
      return Response.json(lista)
    })
  )

  return chamadas
}

function falharNaLista() {
  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(async (entrada) => {
      const url = String(entrada)
      if (url.startsWith("/api/contagens")) return Response.json(CONTAGENS)
      return new Response("{}", { status: 500 })
    })
  )
}

afterEach(() => {
  vi.unstubAllGlobals()
})

/** O endereço atual, na tela, como no teste do detalhe: ler o `output` evita
 * guardar estado fora do componente durante a renderização. */
function Endereco() {
  const { pathname, search } = useLocation()
  return <output aria-label="endereço">{`${pathname}${search}`}</output>
}

function endereco() {
  return screen.getByLabelText("endereço").textContent
}

function abrir(caminho = "/painel/base") {
  render(
    <MemoryRouter initialEntries={[caminho]}>
      <Endereco />
      <Routes>
        <Route path="/painel/base" element={<BaseDeConhecimento />} />
      </Routes>
    </MemoryRouter>
  )
}

/** A tabela do computador. A mesma lista aparece em blocos no celular, e sem
 * CSS as duas estão no documento: os testes falam com a tabela. */
function tabela() {
  return within(screen.getByRole("table"))
}

async function aguardarLista() {
  await waitFor(() =>
    expect(screen.queryByTestId("esqueleto-da-base")).toBeNull()
  )
}

function linhaDe(titulo: string) {
  const linhas = tabela().getAllByRole("row")
  const achada = linhas.find((linha) =>
    within(linha).queryByRole("link", { name: titulo })
  )
  if (!achada) throw new Error(`Regra "${titulo}" não está na tabela.`)
  return within(achada)
}

describe("listagem da base de conhecimento", () => {
  it("pede a base inteira e mostra as regras", async () => {
    const chamadas = servir([artigo(), SENHA, HORARIO])
    abrir()
    await aguardarLista()

    expect(chamadas[0]).toMatchObject({ url: "/api/artigos", metodo: "GET" })
    expect(
      screen.getByRole("heading", { name: "Base de conhecimento", level: 1 })
    ).toBeInTheDocument()
    expect(screen.getByText("3 regras, 2 ativas")).toBeInTheDocument()
    expect(
      tabela().getAllByRole("link", { name: /Prazo|Senha|Horário/ })
    ).toHaveLength(3)
  })

  it("mostra a categoria, o estado e a marca da regra inicial", async () => {
    servir([artigo(), HORARIO])
    abrir()
    await aguardarLista()

    expect(
      linhaDe("Prazo de reembolso").getByText("Financeiro")
    ).toBeInTheDocument()
    expect(linhaDe("Prazo de reembolso").getByText("Ativa")).toBeInTheDocument()

    const horario = linhaDe("Horário de atendimento")
    expect(horario.getByText("Inativa")).toBeInTheDocument()
    expect(horario.getByText("Qualquer")).toBeInTheDocument()
    expect(horario.getByText("Inicial")).toBeInTheDocument()
  })

  it("o título leva ao formulário de edição", async () => {
    servir([artigo()])
    abrir()
    await aguardarLista()

    expect(
      tabela().getByRole("link", { name: "Prazo de reembolso" })
    ).toHaveAttribute("href", "/painel/base/1")
  })

  it("a base vazia explica para que ela serve", async () => {
    servir([])
    abrir()
    await aguardarLista()

    expect(screen.getByText("Nenhuma regra aqui")).toBeInTheDocument()
    expect(
      screen.getAllByRole("link", { name: "Nova regra" })[0]
    ).toHaveAttribute("href", "/painel/base/novo")
  })

  it("a falha na lista oferece tentar de novo", async () => {
    falharNaLista()
    abrir()

    expect(
      await screen.findByText("Não foi possível carregar")
    ).toBeInTheDocument()
    expect(
      screen.getByRole("button", { name: "Tentar novamente" })
    ).toBeInTheDocument()
  })

  it("a falha na lista também aparece no subtítulo", async () => {
    falharNaLista()
    abrir()

    expect(await screen.findByText(SUBTITULO_DA_FALHA)).toBeInTheDocument()
    // O subtítulo não pode ficar preso em "Carregando…" depois da falha.
    expect(screen.queryByText("Carregando…")).toBeNull()
  })
})

describe("recorte da base", () => {
  it("a busca filtra a lista já carregada e fica na URL", async () => {
    const usuario = userEvent.setup()
    const chamadas = servir([artigo(), SENHA])
    abrir()
    await aguardarLista()

    await usuario.type(screen.getByLabelText("Buscar"), "senha")

    await waitFor(() =>
      expect(
        tabela().queryByRole("link", { name: "Prazo de reembolso" })
      ).toBeNull()
    )
    expect(
      tabela().getByRole("link", { name: "Senha esquecida" })
    ).toBeInTheDocument()
    expect(endereco()).toBe("/painel/base?q=senha")
    // A busca não gera viagem nova: ela percorre o que já está na tela.
    expect(chamadas).toHaveLength(1)
  })

  it("o filtro de categoria recorta sem ir à API", async () => {
    const usuario = userEvent.setup()
    const chamadas = servir([artigo(), SENHA])
    abrir()
    await aguardarLista()

    await usuario.selectOptions(
      screen.getByLabelText("Categoria"),
      "acesso_conta"
    )

    await waitFor(() =>
      expect(
        tabela().queryByRole("link", { name: "Prazo de reembolso" })
      ).toBeNull()
    )
    expect(endereco()).toBe("/painel/base?categoria=acesso_conta")
    expect(chamadas).toHaveLength(1)
  })

  it("o filtro de estado é o recorte que a API faz", async () => {
    const usuario = userEvent.setup()
    const chamadas = servir([artigo()])
    abrir()
    await aguardarLista()

    await usuario.selectOptions(screen.getByLabelText("Estado"), "inativos")

    await waitFor(() => expect(chamadas).toHaveLength(2))
    expect(chamadas[1].url).toBe("/api/artigos?ativo=false")
    expect(endereco()).toBe("/painel/base?estado=inativos")
  })

  it("o recorte sem resultado oferece limpar", async () => {
    const usuario = userEvent.setup()
    servir([artigo()])
    abrir("/painel/base?q=inexistente")
    await aguardarLista()

    expect(screen.getByText("Nenhuma regra aqui")).toBeInTheDocument()
    await usuario.click(screen.getAllByRole("button", { name: "Limpar" })[0])

    expect(endereco()).toBe("/painel/base")
  })
})

describe("ativação e desativação", () => {
  it("desativar pede confirmação antes de chamar a API", async () => {
    const usuario = userEvent.setup()
    const chamadas = servir([artigo()], artigo({ ativo: false }))
    abrir()
    await aguardarLista()

    await usuario.click(
      linhaDe("Prazo de reembolso").getByRole("button", { name: "Desativar" })
    )

    expect(
      screen.getAllByText(avisoDaDesativacao(artigo()))[0]
    ).toBeInTheDocument()
    expect(chamadas).toHaveLength(1)
  })

  it("cancelar a confirmação deixa a regra como estava", async () => {
    const usuario = userEvent.setup()
    const chamadas = servir([artigo()])
    abrir()
    await aguardarLista()

    await usuario.click(
      linhaDe("Prazo de reembolso").getByRole("button", { name: "Desativar" })
    )
    await usuario.click(screen.getAllByRole("button", { name: "Cancelar" })[0])

    expect(screen.queryAllByText(avisoDaDesativacao(artigo()))).toHaveLength(0)
    expect(linhaDe("Prazo de reembolso").getByText("Ativa")).toBeInTheDocument()
    expect(chamadas).toHaveLength(1)
  })

  it("confirmar desativa e a regra continua na lista, agora inativa", async () => {
    const usuario = userEvent.setup()
    const chamadas = servir([artigo()], artigo({ ativo: false }))
    abrir()
    await aguardarLista()

    await usuario.click(
      linhaDe("Prazo de reembolso").getByRole("button", { name: "Desativar" })
    )
    await usuario.click(
      screen.getAllByRole("button", { name: "Desativar mesmo assim" })[0]
    )

    await waitFor(() =>
      expect(
        linhaDe("Prazo de reembolso").getByText("Inativa")
      ).toBeInTheDocument()
    )
    expect(chamadas[1]).toMatchObject({
      url: "/api/artigos/1/ativacao",
      metodo: "DELETE",
    })
    expect(screen.queryAllByText(avisoDaDesativacao(artigo()))).toHaveLength(0)
  })

  it("reativar não pergunta nada", async () => {
    const usuario = userEvent.setup()
    const inativa = artigo({ ativo: false })
    const chamadas = servir([inativa], artigo())
    abrir()
    await aguardarLista()

    await usuario.click(
      linhaDe("Prazo de reembolso").getByRole("button", { name: "Ativar" })
    )

    await waitFor(() =>
      expect(
        linhaDe("Prazo de reembolso").getByText("Ativa")
      ).toBeInTheDocument()
    )
    expect(chamadas[1]).toMatchObject({
      url: "/api/artigos/1/ativacao",
      metodo: "POST",
    })
  })

  it("a falha na ação avisa e mantém a regra como estava", async () => {
    const usuario = userEvent.setup()
    vi.stubGlobal(
      "fetch",
      vi.fn<typeof fetch>(async (entrada) => {
        const url = String(entrada)
        if (url.startsWith("/api/contagens")) return Response.json(CONTAGENS)
        if (url.includes("/ativacao"))
          return new Response("{}", { status: 500 })
        return Response.json([artigo()])
      })
    )
    abrir()
    await aguardarLista()

    await usuario.click(
      linhaDe("Prazo de reembolso").getByRole("button", { name: "Desativar" })
    )
    await usuario.click(
      screen.getAllByRole("button", { name: "Desativar mesmo assim" })[0]
    )

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Não foi possível mudar a regra agora."
    )
    expect(linhaDe("Prazo de reembolso").getByText("Ativa")).toBeInTheDocument()
  })
})
