/** Listagem do painel: formatos da API, filtros e a tradução deles para a URL.
 *
 * Os filtros ficam na URL para que um recorte possa ser compartilhado e para
 * que voltar do detalhe traga a mesma lista. O valor `TODOS` representa "sem
 * recorte" nos filtros de status, categoria e prioridade; ele não some da tela,
 * só é omitido da URL e da consulta à API.
 */

import { pedirJson } from "@/api/cliente"

export const RESOLUCOES = ["abertos", "resolvidos", "todos"] as const
export const STATUS = ["pendente", "classificado", "revisao_manual"] as const
export const CATEGORIAS = [
  "financeiro",
  "acesso_conta",
  "cancelamento",
  "problema_tecnico",
  "outros",
] as const
export const PRIORIDADES = ["alta", "media", "baixa"] as const

export type Resolucao = (typeof RESOLUCOES)[number]
export type StatusTicket = (typeof STATUS)[number]
export type Categoria = (typeof CATEGORIAS)[number]
export type Prioridade = (typeof PRIORIDADES)[number]

/** Nenhum status, categoria ou prioridade coincide com este valor, então ele
 * serve de "todos" nos três filtros sem se confundir com um recorte de verdade. */
export const TODOS = "todos"

export type Filtros = {
  resolucao: Resolucao
  status: StatusTicket | typeof TODOS
  categoria: Categoria | typeof TODOS
  prioridade: Prioridade | typeof TODOS
}

export const FILTROS_PADRAO: Filtros = {
  resolucao: "abertos",
  status: TODOS,
  categoria: TODOS,
  prioridade: TODOS,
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
}

export const ROTULOS_DE_RESOLUCAO: Record<Resolucao, string> = {
  abertos: "Abertos",
  resolvidos: "Resolvidos",
  todos: "Todos",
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

/** Lê os filtros da URL. Um valor desconhecido cai no padrão em vez de virar
 * erro: a tela continua utilizável mesmo com um endereço digitado à mão, e quem
 * chama a API direto continua recebendo 422. */
export function filtrosDaUrl(parametros: URLSearchParams): Filtros {
  const resolucao = parametros.get("resolucao")

  return {
    resolucao: RESOLUCOES.includes(resolucao as Resolucao)
      ? (resolucao as Resolucao)
      : FILTROS_PADRAO.resolucao,
    status: escolhido(STATUS, parametros.get("status")),
    categoria: escolhido(CATEGORIAS, parametros.get("categoria")),
    prioridade: escolhido(PRIORIDADES, parametros.get("prioridade")),
  }
}

/** Só o que difere do padrão entra na URL, para o endereço do recorte inicial
 * ficar limpo. */
export function urlDosFiltros(filtros: Filtros): URLSearchParams {
  const parametros = new URLSearchParams()

  if (filtros.resolucao !== FILTROS_PADRAO.resolucao) {
    parametros.set("resolucao", filtros.resolucao)
  }
  for (const campo of ["status", "categoria", "prioridade"] as const) {
    if (filtros[campo] !== TODOS) parametros.set(campo, filtros[campo])
  }

  return parametros
}

/** A consulta enviada à API sempre leva a resolução, porque o padrão dela é
 * recortar pelos abertos e um recorte precisa ser explícito no pedido. */
export function consultaDaApi(filtros: Filtros): string {
  const parametros = new URLSearchParams({ resolucao: filtros.resolucao })

  for (const campo of ["status", "categoria", "prioridade"] as const) {
    if (filtros[campo] !== TODOS) parametros.set(campo, filtros[campo])
  }

  return parametros.toString()
}

export function temFiltroAlemDoPadrao(filtros: Filtros): boolean {
  return urlDosFiltros(filtros).toString() !== ""
}

export async function listarTickets(
  filtros: Filtros,
  sinal?: AbortSignal
): Promise<TicketDaLista[]> {
  return pedirJson<TicketDaLista[]>(`/tickets?${consultaDaApi(filtros)}`, {
    signal: sinal,
  })
}
