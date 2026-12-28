/** Listagem do painel: formatos da API, visões, filtros e a URL.
 *
 * O menu tem três visões, e cada uma é um recorte que a API já sabe fazer:
 * Abertos são os tickets sem data de resolução, Revisão manual são os abertos
 * nesse status de triagem e Resolvidos são os que têm data. Visão, filtros e
 * busca ficam na URL, para o recorte poder ser compartilhado e para voltar do
 * detalhe trazer a mesma lista.
 */

import { pedirJson } from "@/api/cliente"

export const VISOES = ["abertos", "revisao_manual", "resolvidos"] as const
export const STATUS = ["pendente", "classificado", "revisao_manual"] as const
export const CATEGORIAS = [
  "financeiro",
  "acesso_conta",
  "cancelamento",
  "problema_tecnico",
  "outros",
] as const
export const PRIORIDADES = ["alta", "media", "baixa"] as const
export const CANAIS = ["formulario", "telegram"] as const

export type Visao = (typeof VISOES)[number]
export type StatusTicket = (typeof STATUS)[number]
export type Categoria = (typeof CATEGORIAS)[number]
export type Prioridade = (typeof PRIORIDADES)[number]
export type Canal = (typeof CANAIS)[number]

/** Nenhuma categoria ou prioridade coincide com este valor, então ele serve de
 * "sem recorte" nos dois filtros sem se confundir com um recorte de verdade. */
export const TODOS = "todos"

export type Filtros = {
  visao: Visao
  categoria: Categoria | typeof TODOS
  prioridade: Prioridade | typeof TODOS
  /** Busca por assunto, resumo ou cliente, feita sobre a lista já carregada. */
  q: string
}

export const FILTROS_PADRAO: Filtros = {
  visao: "abertos",
  categoria: TODOS,
  prioridade: TODOS,
  q: "",
}

export type TicketDaLista = {
  id: number
  nome: string
  status: StatusTicket
  criado_em: string
  resolvido_em: string | null
  categoria: Categoria | null
  prioridade: Prioridade | null
  assunto: string | null
  /** Começo da mensagem, que a tabela mostra enquanto não há assunto. */
  resumo: string
  /** Por onde o ticket chegou, que é o que decide como ele pode ser respondido. */
  canal: Canal
  /** A última fala do atendimento é do cliente. A API só marca no Telegram e só
   * enquanto o ticket está aberto: no formulário a resposta sai por e-mail,
   * fora do sistema, então não há como saber se o cliente já foi atendido. */
  aguardando_resposta: boolean
}

/** Quantos tickets há em cada visão, para os números do menu. */
export type Contagens = Record<Visao, number>

export const ROTULOS_DE_VISAO: Record<Visao, string> = {
  abertos: "Abertos",
  revisao_manual: "Revisão manual",
  resolvidos: "Resolvidos",
}

export const ROTULOS_DE_STATUS: Record<StatusTicket, string> = {
  pendente: "Pendente",
  classificado: "Classificado",
  revisao_manual: "Revisão manual",
}

export const ROTULOS_DE_CATEGORIA: Record<Categoria, string> = {
  financeiro: "Financeiro",
  acesso_conta: "Acesso à conta",
  cancelamento: "Cancelamento",
  problema_tecnico: "Problema técnico",
  outros: "Outros",
}

export const ROTULOS_DE_CANAL: Record<Canal, string> = {
  formulario: "Formulário",
  telegram: "Telegram",
}

export const ROTULOS_DE_PRIORIDADE: Record<Prioridade, string> = {
  alta: "Alta",
  media: "Média",
  baixa: "Baixa",
}

function escolhido<T extends string>(
  aceitos: readonly T[],
  valor: string | null
): T | typeof TODOS {
  return aceitos.includes(valor as T) ? (valor as T) : TODOS
}

/** Lê visão, filtros e busca da URL. Um valor desconhecido cai no padrão em vez
 * de virar erro: a tela continua utilizável com um endereço digitado à mão, e
 * quem chama a API direto continua recebendo 422. */
export function filtrosDaUrl(parametros: URLSearchParams): Filtros {
  const visao = parametros.get("visao")

  return {
    visao: VISOES.includes(visao as Visao)
      ? (visao as Visao)
      : FILTROS_PADRAO.visao,
    categoria: escolhido(CATEGORIAS, parametros.get("categoria")),
    prioridade: escolhido(PRIORIDADES, parametros.get("prioridade")),
    q: parametros.get("q") ?? "",
  }
}

/** Só o que difere do padrão entra na URL, para o endereço do recorte inicial
 * ficar limpo. */
export function urlDosFiltros(filtros: Filtros): URLSearchParams {
  const parametros = new URLSearchParams()

  if (filtros.visao !== FILTROS_PADRAO.visao) {
    parametros.set("visao", filtros.visao)
  }
  for (const campo of ["prioridade", "categoria"] as const) {
    if (filtros[campo] !== TODOS) parametros.set(campo, filtros[campo])
  }
  if (filtros.q.trim()) parametros.set("q", filtros.q)

  return parametros
}

/** O recorte que a visão representa na API.
 *
 * Revisão manual é um recorte de abertos, não uma terceira resolução: um ticket
 * resolvido que passou por revisão pertence a Resolvidos.
 */
export function recorteDaVisao(visao: Visao): {
  resolucao: string
  status?: StatusTicket
} {
  if (visao === "resolvidos") return { resolucao: "resolvidos" }
  if (visao === "revisao_manual") {
    return { resolucao: "abertos", status: "revisao_manual" }
  }
  return { resolucao: "abertos" }
}

/** A consulta enviada à API. A busca não entra: ela é feita sobre a lista já
 * carregada, então mudar o texto não gera uma viagem nova. */
export function consultaDaApi(filtros: Filtros): string {
  const { resolucao, status } = recorteDaVisao(filtros.visao)
  const parametros = new URLSearchParams({ resolucao })

  if (status) parametros.set("status", status)
  for (const campo of ["categoria", "prioridade"] as const) {
    if (filtros[campo] !== TODOS) parametros.set(campo, filtros[campo])
  }

  return parametros.toString()
}

/** Há filtro ou busca além do padrão da visão? É o que decide o "Limpar". */
export function temRecorte(filtros: Filtros): boolean {
  return (
    filtros.categoria !== TODOS ||
    filtros.prioridade !== TODOS ||
    filtros.q.trim() !== ""
  )
}

/** Texto do ticket na lista: o assunto, ou o começo da mensagem enquanto não há
 * classificação. */
export function tituloDoTicket(ticket: TicketDaLista): string {
  return ticket.assunto ?? ticket.resumo
}

/** Aplica a busca sobre a lista já carregada, por assunto, resumo ou cliente.
 *
 * Compara sem acento e sem caixa, porque quem digita "duplicidade" espera achar
 * "Duplicidade" e quem digita "Julia" espera achar "Júlia".
 */
export function filtrarPorBusca(
  tickets: TicketDaLista[],
  busca: string
): TicketDaLista[] {
  const procurado = normalizar(busca)
  if (!procurado) return tickets

  return tickets.filter((ticket) =>
    normalizar(`${tituloDoTicket(ticket)} ${ticket.nome}`).includes(procurado)
  )
}

function normalizar(texto: string): string {
  return texto
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase()
    .trim()
}

export async function listarTickets(
  filtros: Filtros,
  sinal?: AbortSignal
): Promise<TicketDaLista[]> {
  return pedirJson<TicketDaLista[]>(`/tickets?${consultaDaApi(filtros)}`, {
    signal: sinal,
  })
}

export async function buscarContagens(sinal?: AbortSignal): Promise<Contagens> {
  return pedirJson<Contagens>("/contagens", { signal: sinal })
}
