/** Indicadores do atendimento: formato da rota, período e leitura dos números.
 *
 * O contrato está em `docs/INDICADORES.md` e foi escrito antes das duas pontas:
 * a rota e esta tela implementam a mesma conta, e um rótulo que discorde do
 * número faz o indicador enganar quem lê. Por isso os tipos daqui copiam o
 * corpo da resposta campo a campo, sem reinterpretar nada.
 *
 * O período fica na URL, como o recorte do painel e o da base, para a leitura
 * poder ser compartilhada do jeito que está na tela.
 *
 * Duas contas que a rota não faz de propósito, e que são desta tela:
 * a divisão de "9 de 54", que precisa dos dois números para saber o que dizer
 * quando o total é zero, e a largura das barras, que é desenho.
 */

import { pedirJson } from "@/api/cliente"
import type { Categoria, Prioridade } from "@/api/painel"

/** Endereço da tela. */
export const ENDERECO_DOS_INDICADORES = "/painel/indicadores"

export const PERIODOS = [7, 30, 90] as const
export type Periodo = (typeof PERIODOS)[number]

/** O mesmo padrão da rota: quem abre a tela sem escolher nada vê 30 dias. */
export const PERIODO_PADRAO: Periodo = 30

export const ROTULOS_DE_PERIODO: Record<Periodo, string> = {
  7: "7 dias",
  30: "30 dias",
  90: "90 dias",
}

export type VolumeDeCategoria = { categoria: Categoria; tickets: number }
export type VolumeDePrioridade = { prioridade: Prioridade; tickets: number }

export type Indicadores = {
  periodo_dias: Periodo
  /** O fuso em que a rota cortou os dias. A tela mostra, para o número ser
   * auditável: um ticket das 22h cai em um dia diferente em UTC. */
  fuso: string
  /** Começo do período, inclusivo. */
  inicio: string
  /** Fim do período, exclusivo: é a meia-noite do dia seguinte ao último. */
  fim: string
  tickets_no_periodo: number
  tempo_ate_resolver: {
    /** `null` quando nada foi resolvido no período. Ausência de dado, não zero
     * minuto, e a tela precisa distinguir as duas coisas. */
    mediana_segundos: number | null
    tickets: number
  }
  volume_por_categoria: VolumeDeCategoria[]
  volume_por_prioridade: VolumeDePrioridade[]
  corrigidos_pela_equipe: {
    tickets: number
    /** O total contra o qual o anterior se lê. Zero significa sem base de
     * comparação, e não equipe que nunca corrige. */
    classificados_pela_ia: number
  }
  pendentes: number
  nao_classificados_pela_ia: number
}

/** Lê o período da URL. Um valor desconhecido cai no padrão em vez de virar
 * erro, como nas outras telas: o endereço digitado à mão continua abrindo a
 * página, e quem chama a rota direto continua recebendo 422. */
export function periodoDaUrl(parametros: URLSearchParams): Periodo {
  const periodo = Number(parametros.get("periodo"))
  return PERIODOS.includes(periodo as Periodo)
    ? (periodo as Periodo)
    : PERIODO_PADRAO
}

/** Só o que difere do padrão entra na URL, para o endereço inicial ficar
 * limpo. */
export function urlDoPeriodo(periodo: Periodo): URLSearchParams {
  const parametros = new URLSearchParams()
  if (periodo !== PERIODO_PADRAO) parametros.set("periodo", String(periodo))
  return parametros
}

export async function buscarIndicadores(
  periodo: Periodo,
  sinal?: AbortSignal
): Promise<Indicadores> {
  return pedirJson<Indicadores>(`/indicadores?periodo=${periodo}`, {
    signal: sinal,
  })
}

/** Duração por extenso, da maior unidade para a menor, com duas no máximo.
 *
 * A mediana vem em segundos e vai de minutos a dias. "7380" não se lê de
 * relance; "2 h 3 min" se lê. A unidade miúda é omitida quando é zero, porque
 * "2 h 0 min" só gasta espaço.
 */
export function formatarDuracao(segundos: number): string {
  // Abaixo de um minuto não há o que arredondar que ajude: "0 min" pareceria
  // ausência de dado, que nesta tela quer dizer outra coisa.
  if (segundos < 60) return "menos de 1 min"

  const minutos = Math.floor(segundos / 60)
  if (minutos < 60) return `${minutos} min`

  const horas = Math.floor(minutos / 60)
  const minutosRestantes = minutos % 60
  if (horas < 24) {
    return minutosRestantes
      ? `${horas} h ${minutosRestantes} min`
      : `${horas} h`
  }

  const dias = Math.floor(horas / 24)
  const horasRestantes = horas % 24
  const nomeDoDia = dias === 1 ? "dia" : "dias"
  return horasRestantes
    ? `${dias} ${nomeDoDia} ${horasRestantes} h`
    : `${dias} ${nomeDoDia}`
}

/** Dia e mês de uma data, no fuso em que a rota contou.
 *
 * Formatar no fuso de quem olha a tela mostraria um dia e o indicador contaria
 * outro, que é justamente o que o contrato evita ao fixar o fuso. Um fuso que
 * o navegador não conheça cai no fuso local, porque uma data aproximada é
 * melhor do que uma tela quebrada.
 */
export function formatarDiaDoFuso(iso: string, fuso: string): string {
  const quando = new Date(iso)

  try {
    return new Intl.DateTimeFormat("pt-BR", {
      timeZone: fuso,
      day: "2-digit",
      month: "2-digit",
    }).format(quando)
  } catch {
    return new Intl.DateTimeFormat("pt-BR", {
      day: "2-digit",
      month: "2-digit",
    }).format(quando)
  }
}

/** O último dia que o período inclui.
 *
 * `fim` é exclusivo, a meia-noite do dia seguinte: mostrá-lo cru diria que o
 * período vai até um dia que ele não cobre. Um milissegundo antes cai no
 * último dia de verdade.
 */
export function ultimoDiaIncluido(fim: string): string {
  return new Date(new Date(fim).getTime() - 1).toISOString()
}

/** A cidade do fuso, para a tela dizer "horário de Fortaleza".
 *
 * O identificador técnico continua valendo e continua sendo lido: é ele que
 * `formatarDiaDoFuso` usa para cortar os dias, e tirá-lo do contrato mudaria a
 * conta. O que sai da tela é só a forma crua dele, que não diz nada a quem
 * atende. A cidade é o último trecho do identificador, com os sublinhados
 * virando espaço — "America/Sao_Paulo" vira "Sao Paulo" —, e um identificador
 * sem barra fica como está, porque não há o que recortar.
 */
export function cidadeDoFuso(fuso: string): string {
  const trechos = fuso.split("/")
  return trechos[trechos.length - 1].replaceAll("_", " ")
}

/** O período por extenso, para o subtítulo: "de 30/11 a 29/12". */
export function intervaloDoPeriodo(indicadores: Indicadores): string {
  const { inicio, fim, fuso } = indicadores
  return `de ${formatarDiaDoFuso(inicio, fuso)} a ${formatarDiaDoFuso(
    ultimoDiaIncluido(fim),
    fuso
  )}`
}
