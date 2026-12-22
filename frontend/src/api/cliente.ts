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

export async function pedirJson<T>(
  caminho: string,
  init?: RequestInit
): Promise<T> {
  const resposta = await fetch(`${BASE_DA_API}${caminho}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  })

  if (!resposta.ok) {
    throw new ErroDaApi(resposta.status, `A API respondeu ${resposta.status}.`)
  }

  return (await resposta.json()) as T
}
