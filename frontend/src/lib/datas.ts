/** Data e hora no formato brasileiro.
 *
 * A API devolve a data com fuso; os formatadores convertem para o fuso de quem
 * está olhando a tela.
 */

const HORA = new Intl.DateTimeFormat("pt-BR", {
  hour: "2-digit",
  minute: "2-digit",
})
const DIA_E_MES = new Intl.DateTimeFormat("pt-BR", {
  day: "2-digit",
  month: "short",
})
const COMPLETA = new Intl.DateTimeFormat("pt-BR", {
  dateStyle: "short",
  timeStyle: "short",
})

function mesmoDia(uma: Date, outra: Date): boolean {
  return (
    uma.getFullYear() === outra.getFullYear() &&
    uma.getMonth() === outra.getMonth() &&
    uma.getDate() === outra.getDate()
  )
}

/** Chegada na coluna estreita da lista: a hora, se for hoje; o dia e o mês, se
 * não for.
 *
 * Numa fila de trabalho, o que chegou hoje é o que importa comparar hora a
 * hora; o resto só precisa ser situado no calendário. A data completa continua
 * à mão no `title`, por `chegadaCompleta`.
 */
export function formatarChegada(iso: string, agora: Date = new Date()): string {
  const quando = new Date(iso)
  return mesmoDia(quando, agora)
    ? HORA.format(quando)
    : DIA_E_MES.format(quando).replace(".", "")
}

/** Hora de uma fala da conversa.
 *
 * Diferente da chegada na lista, aqui a hora vale mesmo em dia passado: o dia já
 * aparece no separador acima da mensagem, e repetir a data em cada balão tiraria
 * justamente a informação que falta, que é a hora. */
export function formatarHora(iso: string): string {
  return HORA.format(new Date(iso))
}

/** Data e hora por extenso, para o `title` e para onde há espaço. */
export function chegadaCompleta(iso: string): string {
  return COMPLETA.format(new Date(iso))
}

/** Separador de dia da conversa: "Hoje" ou a data por extenso. */
export function diaDaConversa(iso: string, agora: Date = new Date()): string {
  const quando = new Date(iso)
  if (mesmoDia(quando, agora)) return "Hoje"

  const ontem = new Date(agora)
  ontem.setDate(ontem.getDate() - 1)
  if (mesmoDia(quando, ontem)) return "Ontem"

  return DIA_E_MES.format(quando).replace(".", "")
}
