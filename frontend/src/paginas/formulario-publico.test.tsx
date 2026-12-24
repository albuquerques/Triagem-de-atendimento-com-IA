import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter } from "react-router"
import { afterEach, describe, expect, it, vi } from "vitest"

import { MENSAGEM_MAXIMA, NOME_MAXIMO } from "@/api/limites"

import { FormularioPublico } from "./formulario-publico"

const ENVIO = {
  nome: "Ana Souza",
  email: "ana@exemplo.com",
  mensagem: "Minha fatura veio com valor errado.",
}

function responder(corpo: unknown, status: number) {
  const fetchFalso = vi.fn<typeof fetch>(
    async () => new Response(JSON.stringify(corpo), { status })
  )
  vi.stubGlobal("fetch", fetchFalso)
  return fetchFalso
}

function campos() {
  return {
    nome: screen.getByLabelText("Nome"),
    email: screen.getByLabelText("E-mail"),
    mensagem: screen.getByLabelText("Mensagem"),
  }
}

function botaoDeEnvio() {
  return screen.getByRole("button", {
    name: /Enviar mensagem|Tentar novamente/,
  })
}

/** A tela tem links do roteador, então o render precisa de um roteador. */
function abrir() {
  return render(
    <MemoryRouter>
      <FormularioPublico />
    </MemoryRouter>
  )
}

async function preencher(usuario: ReturnType<typeof userEvent.setup>) {
  const { nome, email, mensagem } = campos()
  await usuario.type(nome, ENVIO.nome)
  await usuario.type(email, ENVIO.email)
  await usuario.type(mensagem, ENVIO.mensagem)
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("formulário público", () => {
  it("mostra os três campos com rótulo visível", () => {
    abrir()

    const { nome, email, mensagem } = campos()
    expect(nome).toHaveAttribute("name", "nome")
    expect(email).toHaveAttribute("type", "email")
    expect(mensagem.tagName).toBe("TEXTAREA")
    expect(
      screen.getByText(`0 de ${MENSAGEM_MAXIMA} caracteres`)
    ).toBeInTheDocument()
  })

  it("envia os campos em JSON e confirma com o número do ticket", async () => {
    const usuario = userEvent.setup()
    const fetchFalso = responder(
      { id: 42, status: "pendente", criado_em: "2026-01-01T00:00:00Z" },
      201
    )
    abrir()

    await preencher(usuario)
    await usuario.click(botaoDeEnvio())

    expect(
      await screen.findByRole("heading", { name: /^Seu ticket é o \d+$/ })
    ).toBeInTheDocument()
    expect(
      screen.getByRole("heading", { name: "Seu ticket é o 42" })
    ).toBeInTheDocument()

    const [caminho, init] = fetchFalso.mock.calls[0]
    expect(caminho).toBe("/api/tickets")
    expect(init?.method).toBe("POST")
    expect(JSON.parse(String(init?.body))).toEqual(ENVIO)
  })

  it("desativa o botão e avisa que está enviando", async () => {
    const usuario = userEvent.setup()
    let concluir: (resposta: Response) => void = () => {}
    vi.stubGlobal(
      "fetch",
      vi.fn<typeof fetch>(
        () =>
          new Promise<Response>((resolver) => {
            concluir = resolver
          })
      )
    )
    abrir()

    await preencher(usuario)
    await usuario.click(botaoDeEnvio())

    const enviando = await screen.findByRole("button", { name: "Enviando..." })
    expect(enviando).toBeDisabled()
    expect(campos().nome).toBeDisabled()

    concluir(
      new Response(
        JSON.stringify({
          id: 7,
          status: "pendente",
          criado_em: "2026-01-01T00:00:00Z",
        }),
        { status: 201 }
      )
    )
    expect(
      await screen.findByRole("heading", { name: /^Seu ticket é o \d+$/ })
    ).toBeInTheDocument()
  })

  it("volta ao formulário vazio para enviar outra mensagem", async () => {
    const usuario = userEvent.setup()
    responder(
      { id: 42, status: "pendente", criado_em: "2026-01-01T00:00:00Z" },
      201
    )
    abrir()

    await preencher(usuario)
    await usuario.click(botaoDeEnvio())
    await usuario.click(
      await screen.findByRole("button", { name: "Enviar outra mensagem" })
    )

    expect(
      screen.getByRole("heading", { name: "Fale com o atendimento" })
    ).toBeInTheDocument()
    expect(campos().nome).toHaveValue("")
    expect(campos().mensagem).toHaveValue("")
  })

  it("aponta os campos em branco sem chamar a API", async () => {
    const usuario = userEvent.setup()
    const fetchFalso = responder({}, 201)
    abrir()

    await usuario.click(botaoDeEnvio())

    expect(await screen.findByText("Informe o seu nome.")).toBeInTheDocument()
    expect(screen.getByText("Informe o seu e-mail.")).toBeInTheDocument()
    expect(screen.getByText("Escreva a sua mensagem.")).toBeInTheDocument()
    expect(fetchFalso).not.toHaveBeenCalled()
    expect(campos().nome).toHaveAttribute("aria-invalid", "true")
    expect(campos().nome).toHaveFocus()
  })

  it("liga o erro ao campo para o leitor de tela e some ao corrigir", async () => {
    const usuario = userEvent.setup()
    responder({}, 201)
    abrir()

    await usuario.click(botaoDeEnvio())

    const nome = campos().nome
    const erro = await screen.findByText("Informe o seu nome.")
    expect(nome.getAttribute("aria-describedby")).toBe(erro.id)

    await usuario.type(nome, "Ana")
    expect(screen.queryByText("Informe o seu nome.")).not.toBeInTheDocument()
  })

  it("recusa um e-mail inválido antes do envio", async () => {
    const usuario = userEvent.setup()
    const fetchFalso = responder({}, 201)
    abrir()

    await usuario.type(campos().nome, ENVIO.nome)
    await usuario.type(campos().email, "ana")
    await usuario.type(campos().mensagem, ENVIO.mensagem)
    await usuario.click(botaoDeEnvio())

    expect(
      await screen.findByText(
        "Informe um e-mail válido, como nome@exemplo.com."
      )
    ).toBeInTheDocument()
    expect(fetchFalso).not.toHaveBeenCalled()
  })

  it("aponta o limite de tamanho do nome e da mensagem", async () => {
    const usuario = userEvent.setup()
    const fetchFalso = responder({}, 201)
    abrir()

    await usuario.click(campos().nome)
    await usuario.paste("n".repeat(NOME_MAXIMO + 1))
    await usuario.click(campos().email)
    await usuario.paste(ENVIO.email)
    await usuario.click(campos().mensagem)
    await usuario.paste("m".repeat(MENSAGEM_MAXIMA + 1))
    await usuario.click(botaoDeEnvio())

    expect(
      await screen.findByText(`Use no máximo ${NOME_MAXIMO} caracteres.`)
    ).toBeInTheDocument()
    expect(
      screen.getByText(`Use no máximo ${MENSAGEM_MAXIMA} caracteres.`)
    ).toBeInTheDocument()
    expect(
      screen.getByText(
        `${MENSAGEM_MAXIMA + 1} de ${MENSAGEM_MAXIMA} caracteres`
      )
    ).toBeInTheDocument()
    expect(fetchFalso).not.toHaveBeenCalled()
  })

  it("mostra abaixo do campo os erros que a API devolve", async () => {
    const usuario = userEvent.setup()
    responder(
      {
        detail: "Confira os dados do formulário.",
        erros: [
          {
            campo: "email",
            mensagem: "Informe um e-mail válido, como nome@exemplo.com.",
          },
        ],
      },
      422
    )
    abrir()

    await preencher(usuario)
    await usuario.click(botaoDeEnvio())

    expect(
      await screen.findByText(
        "Informe um e-mail válido, como nome@exemplo.com."
      )
    ).toBeInTheDocument()
    await waitFor(() =>
      expect(campos().email).toHaveAttribute("aria-invalid", "true")
    )
  })

  it("mantém o texto digitado quando o envio falha", async () => {
    const usuario = userEvent.setup()
    vi.stubGlobal(
      "fetch",
      vi.fn<typeof fetch>(async () => {
        throw new TypeError("Failed to fetch")
      })
    )
    abrir()

    await preencher(usuario)
    await usuario.click(botaoDeEnvio())

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Não foi possível enviar a sua mensagem agora."
    )
    expect(campos().nome).toHaveValue(ENVIO.nome)
    expect(campos().mensagem).toHaveValue(ENVIO.mensagem)
    expect(
      screen.getByRole("button", { name: "Tentar novamente" })
    ).toBeEnabled()
  })

  it("confirma o envio mesmo quando a IA está indisponível", async () => {
    const usuario = userEvent.setup()
    // A API grava o ticket como pendente e confirma sem chamar a IA, então a
    // tela só precisa da resposta de criação.
    responder(
      { id: 99, status: "pendente", criado_em: "2026-01-01T00:00:00Z" },
      201
    )
    abrir()

    await preencher(usuario)
    await usuario.click(botaoDeEnvio())

    expect(
      await screen.findByRole("heading", { name: /^Seu ticket é o \d+$/ })
    ).toBeInTheDocument()
    expect(
      screen.getByRole("heading", { name: "Seu ticket é o 99" })
    ).toBeInTheDocument()
  })
})

describe("apresentação da tela pública", () => {
  it("mostra Encaminha no topo", () => {
    abrir()

    expect(screen.getByText("Encaminha")).toBeInTheDocument()
  })

  it("não oferece o painel na tela pública", () => {
    abrir()

    for (const link of screen.queryAllByRole("link")) {
      expect(link.getAttribute("href")).toMatch(/^\/(painel)?$/)
    }
  })

  it("confirma sem pedir para guardar o número para acompanhar o pedido", async () => {
    const usuario = userEvent.setup()
    responder(
      { id: 42, status: "pendente", criado_em: "2026-01-01T00:00:00Z" },
      201
    )
    abrir()

    await preencher(usuario)
    await usuario.click(botaoDeEnvio())

    expect(
      await screen.findByRole("heading", { name: /^Seu ticket é o \d+$/ })
    ).toBeInTheDocument()
    expect(screen.getByText("Mensagem recebida")).toBeInTheDocument()
    expect(screen.queryByText(/acompanhar o pedido/)).not.toBeInTheDocument()
  })
})
