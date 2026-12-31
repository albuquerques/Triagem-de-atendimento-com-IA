/** Se este servidor é a demonstração para recrutadores.
 *
 * A pergunta é feita ao servidor, e não deduzida do endereço: a mesma imagem
 * sobe como sistema e como demonstração, e é a configuração do processo que
 * decide. A rota é aberta porque o aviso precisa aparecer no formulário público
 * e na tela de entrada, que existem antes de haver sessão.
 */

import { pedirJson } from "@/api/cliente"

export type Ambiente = { demonstracao: boolean }

export async function buscarAmbiente(sinal?: AbortSignal): Promise<Ambiente> {
  return pedirJson<Ambiente>("/ambiente", { signal: sinal, semAvisoDeSessao: true })
}
