/** Chamadas à API JSON. O Vite encaminha /api ao FastAPI em desenvolvimento e,
 * no Docker, as telas são servidas pelo mesmo endereço da API.
 *
 * Desde a v1.4 o painel exige sessão, então qualquer rota dele pode responder
 * 401 — inclusive no meio da atualização automática, que não tem ninguém
 * esperando a resposta. O aviso de sessão perdida nasce aqui, no único lugar
 * por onde todas as chamadas passam: repetido em cada chamada, bastaria uma
 * esquecida para o painel continuar mostrando dado de quem já saiu.
 */

export const BASE_DA_API = "/api"

/** Erro de validação de um campo, como a API o descreve. */
export type ErroDeCampo = { campo: string; mensagem: string }

export class ErroDaApi extends Error {
  status: number
  /** Vazio quando a resposta não trouxe erros por campo. */
  erros: ErroDeCampo[]
  /** Segundos pedidos no `Retry-After`, quando houver. O 429 do limite de
   * tentativas e o 503 do semáforo de senhas trazem esse cabeçalho, e é dele
   * que a tela de entrada tira quanto esperar. */
  espera: number | null

  constructor(
    status: number,
    mensagem: string,
    erros: ErroDeCampo[] = [],
    espera: number | null = null
  ) {
    super(mensagem)
    this.name = "ErroDaApi"
    this.status = status
    this.erros = erros
    this.espera = espera
  }
}

/** Opções de um pedido: as do `fetch`, mais a decisão sobre o aviso de sessão. */
export type OpcoesDoPedido = RequestInit & {
  /** Não avisa a perda de sessão neste pedido. A tela de entrada precisa
   * disso: o 401 dela é senha recusada, e avisar mandaria quem errou a senha
   * para a própria tela em que já está. */
  semAvisoDeSessao?: boolean
}

type Ouvinte = () => void

let aoPerderSessao: Ouvinte | null = null

/** Registra quem é avisado quando a API recusa por falta de sessão. Um ouvinte
 * por vez: quem manda na tela é o provedor da sessão, que é único. */
export function observarPerdaDeSessao(ouvinte: Ouvinte | null): void {
  aoPerderSessao = ouvinte
}

/** Preserva os cabeçalhos recebidos, inclusive como Headers ou lista de pares,
 * e só completa o tipo de conteúdo quando ele não veio. */
function montarCabecalhos(recebidos: HeadersInit | undefined): Headers {
  const cabecalhos = new Headers(recebidos)

  if (!cabecalhos.has("Content-Type")) {
    cabecalhos.set("Content-Type", "application/json")
  }

  return cabecalhos
}

function ehErroDeCampo(valor: unknown): valor is ErroDeCampo {
  const erro = valor as ErroDeCampo | null
  return typeof erro?.campo === "string" && typeof erro?.mensagem === "string"
}

/** Quantos segundos a API pediu para esperar.
 *
 * O `Retry-After` aceita duas formas, segundos ou data HTTP, e as duas chegam
 * aqui como segundos a partir de agora. O que não se entende vira `null`:
 * dizer um tempo errado na tela é pior do que não dizer nenhum.
 */
export function esperaDoCabecalho(cabecalhos: Headers): number | null {
  const bruto = cabecalhos.get("Retry-After")?.trim()
  if (!bruto) return null

  const segundos = Number(bruto)
  if (Number.isFinite(segundos)) return Math.max(0, Math.round(segundos))

  const quando = Date.parse(bruto)
  if (Number.isNaN(quando)) return null
  return Math.max(0, Math.round((quando - Date.now()) / 1000))
}

/** Lê o corpo de uma resposta de erro sem deixar a leitura mascarar o status:
 * um corpo vazio ou fora do formato esperado vira a mensagem padrão. */
async function descreverFalha(resposta: Response): Promise<ErroDaApi> {
  const padrao = `A API respondeu ${resposta.status}.`
  const espera = esperaDoCabecalho(resposta.headers)

  try {
    const corpo: unknown = await resposta.json()
    const { detail, erros } = (corpo ?? {}) as {
      detail?: unknown
      erros?: unknown
    }

    return new ErroDaApi(
      resposta.status,
      typeof detail === "string" ? detail : padrao,
      Array.isArray(erros) ? erros.filter(ehErroDeCampo) : [],
      espera
    )
  } catch {
    return new ErroDaApi(resposta.status, padrao, [], espera)
  }
}

async function enviar(
  caminho: string,
  init?: OpcoesDoPedido
): Promise<Response> {
  const { semAvisoDeSessao, ...resto } = init ?? {}

  const resposta = await fetch(`${BASE_DA_API}${caminho}`, {
    ...resto,
    headers: montarCabecalhos(resto.headers),
  })

  if (resposta.status === 401 && !semAvisoDeSessao) aoPerderSessao?.()

  return resposta
}

export async function pedirJson<T>(
  caminho: string,
  init?: OpcoesDoPedido
): Promise<T> {
  const resposta = await enviar(caminho, init)

  if (!resposta.ok) {
    throw await descreverFalha(resposta)
  }

  return (await resposta.json()) as T
}

/** Como `pedirJson`, para a rota que responde sem corpo. O `DELETE` da sessão
 * pode voltar 204, e aí ler o corpo como JSON estouraria sozinho. */
export async function pedirSemCorpo(
  caminho: string,
  init?: OpcoesDoPedido
): Promise<void> {
  const resposta = await enviar(caminho, init)

  if (!resposta.ok) {
    throw await descreverFalha(resposta)
  }
}
