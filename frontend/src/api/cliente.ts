/** Chamadas à API JSON. O Vite encaminha /api ao FastAPI em desenvolvimento e,
 * no Docker, as telas são servidas pelo mesmo endereço da API. */

export const BASE_DA_API = "/api"

export class ErroDaApi extends Error {
  status: number

  constructor(status: number, mensagem: string) {
    super(mensagem)
    this.name = "ErroDaApi"
    this.status = status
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

export async function pedirJson<T>(
  caminho: string,
  init?: RequestInit
): Promise<T> {
  const resposta = await fetch(`${BASE_DA_API}${caminho}`, {
    ...init,
    headers: montarCabecalhos(init?.headers),
  })

  if (!resposta.ok) {
    throw new ErroDaApi(resposta.status, `A API respondeu ${resposta.status}.`)
  }

  return (await resposta.json()) as T
}
