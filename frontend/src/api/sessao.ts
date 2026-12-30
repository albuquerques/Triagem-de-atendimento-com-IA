/** A sessão do painel: entrar, sair e saber quem está dentro.
 *
 * O contrato está em `docs/LOGIN.md` e foi escrito antes das duas pontas. O que
 * mais importa aqui é o que esta camada **não** faz: ela nunca toca no token.
 * Ele viaja em cookie `HttpOnly`, o corpo da resposta não o traz e o JavaScript
 * não tem como lê-lo — então não há nada para guardar, nem em memória, nem no
 * `localStorage`, nem em cabeçalho de requisição. O cookie vai sozinho em cada
 * chamada, e a única coisa que esta camada lê da resposta é quem está na
 * sessão.
 *
 * As três chamadas pedem `semAvisoDeSessao` porque o 401 delas não é sessão
 * perdida: no `POST` é senha recusada, no `GET` é a própria pergunta sendo
 * respondida e no `DELETE` é a sessão que já não existia. Mandar esse 401 ao
 * aviso global faria a tela de entrada pedir a si mesma de novo.
 *
 * A rota de verdade é da T32 e vem depois desta tela, então os testes falam com
 * uma API falsa no formato do contrato — `src/testes/sessao-falsa.ts`.
 */

import { ErroDaApi, pedirJson, pedirSemCorpo } from "@/api/cliente"

/** Endereço da tela de entrada. Todo 401 do painel termina aqui. */
export const ENDERECO_DA_ENTRADA = "/entrar"

/** Para onde vai quem entra sem ter sido mandado de outro lugar. */
export const ENDERECO_DO_PAINEL = "/painel"

const CAMINHO = "/sessao"

/** Quem está na sessão. Sem token, por contrato. */
export type Sessao = { usuario: string }

export type Credenciais = { usuario: string; senha: string }

/** Lê o corpo da sessão sem depender de ele estar completo.
 *
 * O que o 200 afirma é que **existe** sessão, e é disso que o painel precisa.
 * O nome é um conforto da tela — aparece no rodapé do menu —, então um corpo
 * sem ele deixa o painel abrir mesmo assim, em vez de derrubar a tela por um
 * campo que não decide nada.
 */
function lerSessao(corpo: unknown): Sessao {
  const { usuario } = (corpo ?? {}) as { usuario?: unknown }
  return { usuario: typeof usuario === "string" ? usuario : "" }
}

/** Quem está na sessão. Responde 401 quando não há nenhuma, e é esse 401 que a
 * tela trata — não um 200 de corpo vazio. */
export async function buscarSessao(sinal?: AbortSignal): Promise<Sessao> {
  return lerSessao(
    await pedirJson<unknown>(CAMINHO, {
      signal: sinal,
      semAvisoDeSessao: true,
    })
  )
}

export async function entrar(credenciais: Credenciais): Promise<Sessao> {
  return lerSessao(
    await pedirJson<unknown>(CAMINHO, {
      method: "POST",
      body: JSON.stringify(credenciais),
      semAvisoDeSessao: true,
    })
  )
}

/** Sair apaga a linha no servidor. A resposta pode vir sem corpo. */
export async function sair(): Promise<void> {
  await pedirSemCorpo(CAMINHO, { method: "DELETE", semAvisoDeSessao: true })
}

/** Se este erro é a API dizendo que não há sessão.
 *
 * **Só o 401 significa isso.** Uma falha de rede ou um 500 dizem outra coisa: a
 * API está fora do ar. Tratar os dois como falta de sessão mandaria para a
 * entrada quem não perdeu sessão nenhuma — a pessoa redigitaria a senha à toa, e
 * o login tropeçaria na mesma API que acabou de falhar.
 *
 * No `DELETE`, o 401 é o contrário: a linha já não vale, então quem pediu para
 * sair está de fato fora, e insistir seria prender no painel justamente ela.
 */
export function ehFaltaDeSessao(erro: unknown): boolean {
  return erro instanceof ErroDaApi && erro.status === 401
}

/** Por que a entrada falhou.
 *
 * São quatro causas que a tela mostra de quatro jeitos, porque pedem quatro
 * coisas diferentes de quem está olhando: conferir o que digitou, esperar o
 * tempo do limite, esperar alguns segundos pelo servidor ou tentar de novo.
 * Confundi-las é o que o contrato proíbe — "senha errada" no lugar de "espere
 * 15 minutos" faz a pessoa digitar de novo e gastar o que resta do limite.
 */
export type FalhaDaEntrada =
  /** 401: usuário inexistente e senha errada chegam aqui iguais, de propósito. */
  | { tipo: "credencial" }
  /** 429: passou do limite de tentativas. */
  | { tipo: "tentativas"; segundos: number | null }
  /** 503: o semáforo das duas verificações de senha está cheio. */
  | { tipo: "ocupado"; segundos: number | null }
  /** Falha de rede, ou qualquer outra resposta: nada a conferir na tela. */
  | { tipo: "rede" }

export function classificarFalhaDaEntrada(erro: unknown): FalhaDaEntrada {
  if (!(erro instanceof ErroDaApi)) return { tipo: "rede" }

  if (erro.status === 401) return { tipo: "credencial" }
  if (erro.status === 429) return { tipo: "tentativas", segundos: erro.espera }
  if (erro.status === 503) return { tipo: "ocupado", segundos: erro.espera }

  return { tipo: "rede" }
}

/** Quanto esperar quando o 429 não disse. A janela do contrato é de 15 minutos,
 * e é melhor mostrar o pior caso do que deixar a tela sem número nenhum. */
export const ESPERA_PADRAO_SEGUNDOS = 15 * 60

/** Quanto falta, por extenso, para a contagem regressiva da tela.
 *
 * Minutos e segundos, nessa ordem, porque a espera vai de poucos segundos (o
 * semáforo) a quinze minutos (o limite de tentativas) e os dois extremos
 * precisam ficar legíveis. Os segundos somem quando são zero: "15 min 0 s" só
 * gasta espaço.
 */
export function formatarEspera(segundos: number): string {
  const restante = Math.max(0, Math.ceil(segundos))
  if (restante < 60) return `${restante} s`

  const minutos = Math.floor(restante / 60)
  const sobra = restante % 60
  return sobra ? `${minutos} min ${sobra} s` : `${minutos} min`
}

/** Só caminho interno vale como destino depois da entrada.
 *
 * O destino chega pelo estado da navegação, que é dado do cliente: sem esta
 * conferência, um `//outro.site` ou um `https://outro.site` guardado ali viraria
 * um redirecionamento para fora logo depois do login, com a aparência de ter
 * partido do próprio sistema.
 */
export function destinoSeguro(destino: unknown): string {
  if (typeof destino !== "string") return ENDERECO_DO_PAINEL
  if (!destino.startsWith("/") || destino.startsWith("//")) {
    return ENDERECO_DO_PAINEL
  }
  // A entrada não é destino de si mesma: voltaria para esta tela em laço.
  if (destino === ENDERECO_DA_ENTRADA) return ENDERECO_DO_PAINEL
  return destino
}
