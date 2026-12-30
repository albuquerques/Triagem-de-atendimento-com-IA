import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter, Route, Routes, useLocation } from "react-router"
import { afterEach, describe, expect, it, vi } from "vitest"

import {
  SENHA_FALSA,
  USUARIO_FALSO,
  servirApiFalsa,
  type DesfechoDaEntrada,
} from "@/testes/sessao-falsa"

import {
  AVISO_DE_CREDENCIAL,
  AVISO_DE_OCUPADO,
  AVISO_DE_REDE,
  AVISO_DE_TENTATIVAS,
  Entrada,
} from "./entrada"

afterEach(() => {
  vi.unstubAllGlobals()
})

/** Mostra onde a navegação parou, para o teste ver que a entrada levou ao
 * painel sem precisar montar o painel inteiro. */
function Destino() {
  const { pathname } = useLocation()
  return <p>destino: {pathname}</p>
}

function abrir(desfecho: DesfechoDaEntrada = { tipo: "aceita" }) {
  const api = servirApiFalsa({ comSessao: false, entrada: desfecho })

  render(
    <MemoryRouter initialEntries={["/entrar"]}>
      <Routes>
        <Route path="/entrar" element={<Entrada />} />
        <Route path="/painel" element={<Destino />} />
      </Routes>
    </MemoryRouter>
  )

  return api
}

function usuario() {
  return screen.getByLabelText("Usuário")
}

function senha() {
  return screen.getByLabelText("Senha")
}

function botao() {
  return screen.getByRole("button", {
    name: /Entrar|Entrando|Tentar novamente/,
  })
}

async function tentar(
  pessoa: ReturnType<typeof userEvent.setup>,
  nome = USUARIO_FALSO,
  chave = SENHA_FALSA
) {
  await pessoa.clear(usuario())
  await pessoa.type(usuario(), nome)
  await pessoa.clear(senha())
  await pessoa.type(senha(), chave)
  await pessoa.click(botao())
}

describe("entrada bem-sucedida", () => {
  it("envia o formulário e vai para o painel", async () => {
    const api = abrir()
    const pessoa = userEvent.setup()

    await tentar(pessoa)

    expect(await screen.findByText("destino: /painel")).toBeInTheDocument()
    expect(api.chamadasDe("/api/sessao")).toEqual([
      {
        url: "/api/sessao",
        metodo: "POST",
        corpo: { usuario: USUARIO_FALSO, senha: SENHA_FALSA },
      },
    ])
  })

  it("não deixa o token aparecer na tela nem no armazenamento do navegador", async () => {
    // A falsa manda um `token` no corpo de propósito, porque o contrato diz que
    // o de verdade não vem. Se um dia vier, esta tela continua não tendo o que
    // fazer com ele: o token mora no cookie HttpOnly.
    abrir()
    const pessoa = userEvent.setup()

    await tentar(pessoa)
    await screen.findByText("destino: /painel")

    expect(document.body.textContent).not.toContain("token-que-nao-deveria-vir")
    expect(JSON.stringify({ ...localStorage })).not.toContain("token")
    expect(JSON.stringify({ ...sessionStorage })).not.toContain("token")
  })

  it("manda a senha no corpo e nunca na URL", async () => {
    const api = abrir()
    const pessoa = userEvent.setup()

    await tentar(pessoa)
    await screen.findByText("destino: /painel")

    for (const { url } of api.chamadas) {
      expect(url).not.toContain(SENHA_FALSA)
    }
  })
})

describe("senha errada", () => {
  it("mostra um aviso que não diz se o usuário existe", async () => {
    abrir({ tipo: "credencial" })
    const pessoa = userEvent.setup()

    await tentar(pessoa, USUARIO_FALSO, "senha-errada-aqui")

    const aviso = await screen.findByTestId("aviso-de-credencial")
    expect(aviso).toHaveTextContent(AVISO_DE_CREDENCIAL)
    // Nada no texto separa "esse nome não existe" de "essa senha está errada".
    expect(aviso.textContent?.toLowerCase()).not.toMatch(
      /não existe|inexistente|não encontrad|não cadastr|desconhecid/
    )
  })

  it("responde igual para usuário inexistente e para senha errada", async () => {
    // A API devolve o mesmo 401 nos dois casos, e a tela não pode inventar uma
    // diferença que o servidor tomou o cuidado de não ter.
    abrir({ tipo: "credencial" })
    const pessoa = userEvent.setup()

    await tentar(pessoa, "ninguem-com-esse-nome", SENHA_FALSA)
    const comNomeEstranho = (await screen.findByTestId("aviso-de-credencial"))
      .textContent

    await tentar(pessoa, USUARIO_FALSO, "senha-errada-aqui")
    const comSenhaErrada = (await screen.findByTestId("aviso-de-credencial"))
      .textContent

    expect(comNomeEstranho).toBe(comSenhaErrada)
  })

  it("limpa a senha e devolve o foco a ela, sem apagar o usuário", async () => {
    abrir({ tipo: "credencial" })
    const pessoa = userEvent.setup()

    await tentar(pessoa, USUARIO_FALSO, "senha-errada-aqui")
    await screen.findByTestId("aviso-de-credencial")

    expect(senha()).toHaveValue("")
    expect(usuario()).toHaveValue(USUARIO_FALSO)
    expect(senha()).toHaveFocus()
  })

  it("deixa tentar de novo: o botão continua ligado", async () => {
    abrir({ tipo: "credencial" })
    const pessoa = userEvent.setup()

    await tentar(pessoa, USUARIO_FALSO, "senha-errada-aqui")
    await screen.findByTestId("aviso-de-credencial")

    expect(botao()).toBeEnabled()
    expect(screen.queryByTestId("aviso-de-espera")).not.toBeInTheDocument()
  })
})

describe("limite de tentativas", () => {
  it("mostra quanto esperar e desliga o botão", async () => {
    abrir({ tipo: "limite", segundos: 900 })
    const pessoa = userEvent.setup()

    await tentar(pessoa)

    const espera = await screen.findByTestId("aviso-de-espera")
    expect(espera).toHaveTextContent(AVISO_DE_TENTATIVAS)
    expect(espera).toHaveTextContent("Tente de novo em 15 min")
    expect(botao()).toBeDisabled()
  })

  it("não se confunde com senha errada", async () => {
    abrir({ tipo: "limite", segundos: 900 })
    const pessoa = userEvent.setup()

    await tentar(pessoa)
    await screen.findByTestId("aviso-de-espera")

    // Nem o aviso de credencial na tela, nem a palavra "senha" no bloco: quem
    // leu "senha incorreta" digita de novo e gasta o que resta do limite.
    expect(screen.queryByTestId("aviso-de-credencial")).not.toBeInTheDocument()
    expect(screen.getByTestId("aviso-de-espera").textContent).not.toContain(
      AVISO_DE_CREDENCIAL
    )
  })

  it("usa a janela do contrato quando o Retry-After não vem", async () => {
    abrir({ tipo: "limite", segundos: undefined })
    const pessoa = userEvent.setup()

    await tentar(pessoa)

    expect(await screen.findByTestId("aviso-de-espera")).toHaveTextContent(
      "Tente de novo em 15 min"
    )
  })

  it("religa o botão quando a espera acaba", async () => {
    // Um segundo de espera, com o relógio de verdade: a contagem é um
    // `setInterval` comum, e trocar o relógio por um falso aqui só testaria o
    // relógio falso. O tempo curto deixa o teste rápido.
    abrir({ tipo: "limite", segundos: 1 })
    const pessoa = userEvent.setup()

    await tentar(pessoa)
    expect(await screen.findByTestId("aviso-de-espera")).toHaveTextContent(
      "Tente de novo em 1 s"
    )
    expect(botao()).toBeDisabled()

    await waitFor(() => expect(botao()).toBeEnabled(), { timeout: 3000 })
    expect(screen.queryByTestId("aviso-de-espera")).not.toBeInTheDocument()
  })
})

describe("servidor ocupado", () => {
  it("diz que é o servidor, e não a senha, e também mostra a espera", async () => {
    // O 503 do semáforo das duas verificações de senha. É espera, como o 429,
    // mas por outro motivo, e o texto precisa dizer qual.
    abrir({ tipo: "ocupado", segundos: 3 })
    const pessoa = userEvent.setup()

    await tentar(pessoa)

    const espera = await screen.findByTestId("aviso-de-espera")
    expect(espera).toHaveTextContent(AVISO_DE_OCUPADO)
    expect(espera).toHaveTextContent("Tente de novo em 3 s")
    expect(espera).not.toHaveTextContent(AVISO_DE_TENTATIVAS)
  })
})

describe("os três estados são distintos", () => {
  it("enviando: o botão diz Entrando… e os campos travam", async () => {
    abrir({ tipo: "pendura" })
    const pessoa = userEvent.setup()

    await tentar(pessoa)

    await waitFor(() => expect(botao()).toHaveTextContent("Entrando…"))
    expect(botao()).toBeDisabled()
    expect(usuario()).toBeDisabled()
    expect(screen.queryByTestId("aviso-de-credencial")).not.toBeInTheDocument()
    expect(screen.queryByTestId("aviso-de-espera")).not.toBeInTheDocument()
  })

  it("erro de credencial: aviso próprio, botão ainda diz Entrar", async () => {
    abrir({ tipo: "credencial" })
    const pessoa = userEvent.setup()

    await tentar(pessoa)

    expect(await screen.findByTestId("aviso-de-credencial")).toHaveTextContent(
      AVISO_DE_CREDENCIAL
    )
    expect(botao()).toHaveTextContent("Entrar")
    expect(botao()).not.toHaveTextContent("Entrando…")
  })

  it("erro de rede: outro texto e o botão vira Tentar novamente", async () => {
    abrir({ tipo: "rede" })
    const pessoa = userEvent.setup()

    await tentar(pessoa)

    const aviso = await screen.findByTestId("aviso-de-credencial")
    expect(aviso).toHaveTextContent(AVISO_DE_REDE)
    expect(aviso).not.toHaveTextContent(AVISO_DE_CREDENCIAL)
    expect(botao()).toHaveTextContent("Tentar novamente")
    expect(botao()).toBeEnabled()
  })
})

describe("campos em branco", () => {
  it("não gasta uma tentativa do limite com campo vazio", async () => {
    // Cada falha conta no limite de 5 em 15 minutos. Um envio que a pessoa nem
    // completou não pode comer uma delas.
    const api = abrir()
    const pessoa = userEvent.setup()

    await pessoa.click(botao())

    expect(await screen.findByText("Preencha usuário.")).toBeInTheDocument()
    expect(api.chamadasDe("/api/sessao")).toEqual([])
    expect(usuario()).toHaveFocus()
  })

  it("cobra a senha quando só ela falta", async () => {
    const api = abrir()
    const pessoa = userEvent.setup()

    await pessoa.type(usuario(), USUARIO_FALSO)
    await pessoa.click(botao())

    expect(await screen.findByText("Preencha senha.")).toBeInTheDocument()
    expect(api.chamadasDe("/api/sessao")).toEqual([])
    expect(senha()).toHaveFocus()
  })
})

describe("acabamento da tela", () => {
  it("esconde a senha e deixa o gerenciador de senhas preencher", () => {
    abrir()

    expect(senha()).toHaveAttribute("type", "password")
    expect(senha()).toHaveAttribute("autocomplete", "current-password")
    expect(usuario()).toHaveAttribute("autocomplete", "username")
  })

  it("não oferece criar conta nem recuperar senha, que não existem", () => {
    abrir()

    expect(
      screen.queryByRole("link", { name: /criar conta|cadastr|esqueci/i })
    ).not.toBeInTheDocument()
    // O cartão diz a quem a tela se destina e nada mais: por que não há cadastro
    // é assunto do contrato, não de quem está do lado de fora.
    expect(
      screen.getByText("Acesso restrito à equipe de atendimento.")
    ).toBeInTheDocument()
  })

  it("leva ao formulário público, que não pede login", () => {
    abrir()

    expect(
      screen.getByRole("link", { name: "Use o formulário público" })
    ).toHaveAttribute("href", "/")
  })
})
