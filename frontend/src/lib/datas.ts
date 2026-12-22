/** Data e hora de chegada do ticket, no formato brasileiro.
 *
 * A API devolve a data com fuso; o formatador converte para o fuso de quem está
 * olhando a tela.
 */

const CHEGADA = new Intl.DateTimeFormat("pt-BR", {
  dateStyle: "short",
  timeStyle: "short",
})

export function formatarChegada(iso: string): string {
  return CHEGADA.format(new Date(iso))
}
