/** Base de conhecimento: formatos da API, recorte da lista e validação do artigo.
 *
 * As regras da empresa são a base que a IA consulta antes de sugerir a resposta.
 * Não existe exclusão: um artigo sai de circulação sendo desativado, porque
 * apagar quebraria as classificações que o usaram e quem tira uma regra do ar
 * hoje pode querer a redação dela de volta amanhã.
 *
 * Estado, categoria e busca ficam na URL, como no painel, para o recorte poder
 * ser compartilhado e para a volta do formulário cair na mesma lista. Só o
 * estado vira consulta à API, que é o único recorte que ela sabe fazer;
 * categoria e busca são aplicadas sobre a lista já carregada.
 */

import { pedirJson, type ErroDeCampo } from "@/api/cliente"
import {
  CONTEUDO_DE_ARTIGO_MAXIMO,
  TITULO_DE_ARTIGO_MAXIMO,
} from "@/api/limites"
import { CATEGORIAS, TODOS, type Categoria } from "@/api/painel"
import { contarCaracteres, normalizarBusca, textoEnviado } from "@/lib/texto"

/** Endereço da lista. O formulário fica em `/novo` e em `/{id}` abaixo dele. */
export const ENDERECO_DA_BASE = "/painel/base"

export type Artigo = {
  id: number
  /** Preenchida só nas regras que vieram do arquivo versionado. A regra escrita
   * pelo painel não tem chave. */
  chave: string | null
  titulo: string
  conteudo: string
  categoria: Categoria | null
  ativo: boolean
  criado_em: string
  atualizado_em: string
}

export const ESTADOS = ["ativos", "inativos"] as const
export type Estado = (typeof ESTADOS)[number]

export const ROTULOS_DE_ESTADO: Record<Estado, string> = {
  ativos: "Ativas",
  inativos: "Inativas",
}

/** Recorte de quem não tem categoria. A categoria é opcional na API, então a
 * lista precisa de um jeito de achar as regras que valem para qualquer uma.
 * Nenhuma categoria coincide com este valor nem com `TODOS`. */
export const SEM_CATEGORIA = "sem_categoria"

export type CategoriaDoRecorte = Categoria | typeof SEM_CATEGORIA | typeof TODOS

export type FiltrosDaBase = {
  estado: Estado | typeof TODOS
  categoria: CategoriaDoRecorte
  /** Busca por título ou texto da regra, feita sobre a lista já carregada. */
  q: string
}

export const FILTROS_DA_BASE_PADRAO: FiltrosDaBase = {
  estado: TODOS,
  categoria: TODOS,
  q: "",
}

/** Lê o recorte da URL. Um valor desconhecido cai no padrão em vez de virar
 * erro, como no painel: a tela continua utilizável com um endereço digitado à
 * mão. */
export function filtrosDaBaseDaUrl(parametros: URLSearchParams): FiltrosDaBase {
  const estado = parametros.get("estado")
  const categoria = parametros.get("categoria")
  const aceitas: string[] = [...CATEGORIAS, SEM_CATEGORIA]

  return {
    estado: ESTADOS.includes(estado as Estado) ? (estado as Estado) : TODOS,
    categoria: aceitas.includes(categoria as string)
      ? (categoria as CategoriaDoRecorte)
      : TODOS,
    q: parametros.get("q") ?? "",
  }
}

/** Só o que difere do padrão entra na URL, para o endereço da lista inteira
 * ficar limpo. */
export function urlDaBase(filtros: FiltrosDaBase): URLSearchParams {
  const parametros = new URLSearchParams()

  if (filtros.estado !== TODOS) parametros.set("estado", filtros.estado)
  if (filtros.categoria !== TODOS)
    parametros.set("categoria", filtros.categoria)
  if (filtros.q.trim()) parametros.set("q", filtros.q)

  return parametros
}

/** Há recorte além da base inteira? É o que decide o "Limpar". */
export function temRecorteDaBase(filtros: FiltrosDaBase): boolean {
  return (
    filtros.estado !== TODOS ||
    filtros.categoria !== TODOS ||
    filtros.q.trim() !== ""
  )
}

/** A consulta enviada à API: só o estado, que é o recorte que ela sabe fazer. */
export function consultaDaBase(filtros: FiltrosDaBase): string {
  if (filtros.estado === TODOS) return ""
  return new URLSearchParams({
    ativo: String(filtros.estado === "ativos"),
  }).toString()
}

/** Aplica categoria e busca sobre a lista já carregada.
 *
 * A busca compara sem acento e sem caixa, e percorre também o texto da regra:
 * quem procura "reembolso" quer a regra que fala de reembolso, mesmo que o
 * título dela seja "Prazo para devolução".
 */
export function filtrarArtigos(
  artigos: Artigo[],
  filtros: FiltrosDaBase
): Artigo[] {
  const procurado = normalizarBusca(filtros.q)

  return artigos.filter((artigo) => {
    if (filtros.categoria === SEM_CATEGORIA) {
      if (artigo.categoria !== null) return false
    } else if (filtros.categoria !== TODOS) {
      if (artigo.categoria !== filtros.categoria) return false
    }

    if (!procurado) return true
    return normalizarBusca(`${artigo.titulo} ${artigo.conteudo}`).includes(
      procurado
    )
  })
}

/** O que o formulário da base envia. A categoria é opcional porque uma regra
 * pode valer para mais de uma: o prazo de reembolso aparece em financeiro e em
 * cancelamento. `ativo` não entra, porque ativar e desativar são ações
 * próprias, e não uma edição do texto. */
export type EnvioDeArtigo = {
  titulo: string
  conteudo: string
  categoria: Categoria | null
}

export type CampoDoArtigo = keyof EnvioDeArtigo
export type ErrosDoArtigo = Partial<Record<CampoDoArtigo, string>>

export const CAMPOS_DO_ARTIGO: CampoDoArtigo[] = [
  "titulo",
  "conteudo",
  "categoria",
]

export const LIMITES: Partial<Record<CampoDoArtigo, number>> = {
  titulo: TITULO_DE_ARTIGO_MAXIMO,
  conteudo: CONTEUDO_DE_ARTIGO_MAXIMO,
}

const PEDIDOS: Partial<Record<CampoDoArtigo, string>> = {
  titulo: "Escreva o título da regra.",
  conteudo: "Escreva o texto da regra.",
}

export function limiteDoCampo(campo: CampoDoArtigo): string {
  return `Use no máximo ${LIMITES[campo]} caracteres.`
}

export function validarArtigo(envio: EnvioDeArtigo): ErrosDoArtigo {
  const erros: ErrosDoArtigo = {}

  for (const campo of ["titulo", "conteudo"] as const) {
    const valor = textoEnviado(envio[campo])

    if (!valor) erros[campo] = PEDIDOS[campo]
    else if (contarCaracteres(valor) > LIMITES[campo]!)
      erros[campo] = limiteDoCampo(campo)
  }

  return erros
}

function ehCampoDoArtigo(campo: string): campo is CampoDoArtigo {
  return (CAMPOS_DO_ARTIGO as string[]).includes(campo)
}

/** Separa o que a tela mostra abaixo de cada campo do que não tem campo na
 * tela, como um erro de corpo inválido, que vai para o aviso geral. */
export function separarErrosDaApi(erros: ErroDeCampo[]): {
  campos: ErrosDoArtigo
  gerais: string[]
} {
  const campos: ErrosDoArtigo = {}
  const gerais: string[] = []

  for (const { campo, mensagem } of erros) {
    if (ehCampoDoArtigo(campo)) campos[campo] = mensagem
    else gerais.push(mensagem)
  }

  return { campos, gerais }
}

/** O corpo que a API aceita: texto já aparado e a categoria ausente como nulo. */
function corpoDoArtigo(envio: EnvioDeArtigo): string {
  return JSON.stringify({
    titulo: textoEnviado(envio.titulo),
    conteudo: textoEnviado(envio.conteudo),
    categoria: envio.categoria,
  })
}

export async function listarArtigos(
  filtros: FiltrosDaBase,
  sinal?: AbortSignal
): Promise<Artigo[]> {
  const consulta = consultaDaBase(filtros)

  return pedirJson<Artigo[]>(consulta ? `/artigos?${consulta}` : "/artigos", {
    signal: sinal,
  })
}

export async function buscarArtigo(
  id: number | string,
  sinal?: AbortSignal
): Promise<Artigo> {
  return pedirJson<Artigo>(`/artigos/${encodeURIComponent(String(id))}`, {
    signal: sinal,
  })
}

export async function criarArtigo(envio: EnvioDeArtigo): Promise<Artigo> {
  return pedirJson<Artigo>("/artigos", {
    method: "POST",
    body: corpoDoArtigo(envio),
  })
}

export async function editarArtigo(
  id: number | string,
  envio: EnvioDeArtigo
): Promise<Artigo> {
  return pedirJson<Artigo>(`/artigos/${encodeURIComponent(String(id))}`, {
    method: "PUT",
    body: corpoDoArtigo(envio),
  })
}

/** Devolve a regra à circulação, para a busca voltar a encontrá-la. Repetir a
 * ação não muda nada. */
export async function ativarArtigo(id: number | string): Promise<Artigo> {
  return pedirJson<Artigo>(
    `/artigos/${encodeURIComponent(String(id))}/ativacao`,
    { method: "POST" }
  )
}

/** Tira a regra de circulação, sem apagar nada. */
export async function desativarArtigo(id: number | string): Promise<Artigo> {
  return pedirJson<Artigo>(
    `/artigos/${encodeURIComponent(String(id))}/ativacao`,
    { method: "DELETE" }
  )
}
