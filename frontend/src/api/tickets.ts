/** Envio do formulário público. A API grava o ticket como pendente e confirma
 * sem depender da IA, que classifica depois pelo worker. */

import { pedirJson, type ErroDeCampo } from "@/api/cliente"
import { EMAIL_MAXIMO, MENSAGEM_MAXIMA, NOME_MAXIMO } from "@/api/limites"

export type EnvioDeTicket = { nome: string; email: string; mensagem: string }
export type CampoDoEnvio = keyof EnvioDeTicket
export type ErrosPorCampo = Partial<Record<CampoDoEnvio, string>>

export type TicketCriado = { id: number; status: string; criado_em: string }

export const CAMPOS: CampoDoEnvio[] = ["nome", "email", "mensagem"]

export const LIMITES: Record<CampoDoEnvio, number> = {
  nome: NOME_MAXIMO,
  email: EMAIL_MAXIMO,
  mensagem: MENSAGEM_MAXIMA,
}

/** Mesmas mensagens da API, para o aviso não mudar de texto quando a validação
 * acontece no servidor. */
const PEDIDOS: Record<CampoDoEnvio, string> = {
  nome: "Informe o seu nome.",
  email: "Informe o seu e-mail.",
  mensagem: "Escreva a sua mensagem.",
}
const EMAIL_INVALIDO = "Informe um e-mail válido, como nome@exemplo.com."

/** Conferência simples: separa um endereço com uma arroba e um domínio com
 * ponto. Quem decide se o endereço vale é a API. */
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export function limiteDoCampo(campo: CampoDoEnvio): string {
  return `Use no máximo ${LIMITES[campo]} caracteres.`
}

/** Conta pontos de código, como o `len` do Python que a API usa. O `.length`
 * conta unidades UTF-16 e cobraria dois caracteres por emoji, bloqueando na
 * tela uma mensagem que a API aceita. */
export function contarCaracteres(texto: string): number {
  return [...texto].length
}

/** O envio manda o texto sem o espaço das extremidades, então a contagem e o
 * limite valem sobre o texto já normalizado. */
export function textoEnviado(valor: string): string {
  return valor.trim()
}

export function validarEnvio(valores: EnvioDeTicket): ErrosPorCampo {
  const erros: ErrosPorCampo = {}

  for (const campo of CAMPOS) {
    const valor = textoEnviado(valores[campo])

    if (!valor) erros[campo] = PEDIDOS[campo]
    else if (contarCaracteres(valor) > LIMITES[campo])
      erros[campo] = limiteDoCampo(campo)
    else if (campo === "email" && !EMAIL.test(valor))
      erros.email = EMAIL_INVALIDO
  }

  return erros
}

function ehCampoDoEnvio(campo: string): campo is CampoDoEnvio {
  return (CAMPOS as string[]).includes(campo)
}

/** Separa o que a tela mostra abaixo de cada campo do que não tem campo na tela,
 * como um erro de corpo inválido, que vai para o aviso geral. */
export function separarErrosDaApi(erros: ErroDeCampo[]): {
  campos: ErrosPorCampo
  gerais: string[]
} {
  const campos: ErrosPorCampo = {}
  const gerais: string[] = []

  for (const { campo, mensagem } of erros) {
    if (ehCampoDoEnvio(campo)) campos[campo] = mensagem
    else gerais.push(mensagem)
  }

  return { campos, gerais }
}

export async function criarTicket(envio: EnvioDeTicket): Promise<TicketCriado> {
  return pedirJson<TicketCriado>("/tickets", {
    method: "POST",
    body: JSON.stringify({
      nome: textoEnviado(envio.nome),
      email: textoEnviado(envio.email),
      mensagem: textoEnviado(envio.mensagem),
    }),
  })
}
