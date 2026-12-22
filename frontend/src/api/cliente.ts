/** Chamadas à API JSON. O Vite encaminha /api ao FastAPI em desenvolvimento e,
 * no Docker, as telas são servidas pelo mesmo endereço da API. */

export const BASE_DA_API = "/api"

/** Erro de validação de um campo, como a API o descreve. */
export type ErroDeCampo = { campo: string; mensagem: string }

export class ErroDaApi extends Error {
  status: number
  /** Vazio quando a resposta não trouxe erros por campo. */
  erros: ErroDeCampo[]

  constructor(status: number, mensagem: string, erros: ErroDeCampo[] = []) {
    super(mensagem)
    this.name = "ErroDaApi"
    this.status = status
    this.erros = erros
  }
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

/** Lê o corpo de uma resposta de erro sem deixar a leitura mascarar o status:
 * um corpo vazio ou fora do formato esperado vira a mensagem padrão. */
async function descreverFalha(resposta: Response): Promise<ErroDaApi> {
  const padrao = `A API respondeu ${resposta.status}.`

  try {
    const corpo: unknown = await resposta.json()
    const { detail, erros } = (corpo ?? {}) as {
      detail?: unknown
      erros?: unknown
    }

    return new ErroDaApi(
      resposta.status,
      typeof detail === "string" ? detail : padrao,
      Array.isArray(erros) ? erros.filter(ehErroDeCampo) : []
    )
  } catch {
    return new ErroDaApi(resposta.status, padrao)
  }
}

export async function pedirJson<T>(
  caminho: string,
  init?: RequestInit
): Promise<T> {
  const resposta = await fetch(`${BASE_DA_API}${caminho}`, {
    ...init,
    headers: montarCabecalhos(init?.headers),
  })

  if (!resposta.ok) {
    throw await descreverFalha(resposta)
  }

  return (await resposta.json()) as T
}
