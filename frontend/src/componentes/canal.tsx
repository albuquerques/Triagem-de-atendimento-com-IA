/** Canal do ticket e a marca de quem aguarda resposta.
 *
 * O canal decide como o ticket pode ser respondido, então aparece na lista e no
 * detalhe. Na lista ele é um ícone, que cabe ao lado do nome do cliente; o nome
 * do canal continua legível por leitor de tela e no `title`, porque informação
 * nenhuma pode depender só do desenho.
 */

import { FileText, MessageCircleReply, Send } from "lucide-react"

import { ROTULOS_DE_CANAL, type Canal } from "@/api/painel"

const ICONES: Record<Canal, typeof Send> = {
  // O avião de papel é o símbolo do Telegram; a folha escrita, o formulário.
  telegram: Send,
  formulario: FileText,
}

export const AGUARDA_RESPOSTA = "Aguarda resposta"

export function IconeDoCanal({
  canal,
  className = "size-3.5",
  decorativo = false,
}: {
  canal: Canal
  className?: string
  /** Onde o nome do canal já está escrito ao lado, o ícone é só desenho: repetir
   * o nome faria o leitor de tela dizer "Telegram Telegram". */
  decorativo?: boolean
}) {
  const Icone = ICONES[canal]
  const rotulo = ROTULOS_DE_CANAL[canal]

  if (decorativo) {
    return (
      <Icone
        aria-hidden="true"
        className={`flex-none text-muted-foreground ${className}`}
      />
    )
  }

  return (
    <span
      title={rotulo}
      className="inline-flex flex-none items-center text-muted-foreground"
    >
      <Icone aria-hidden="true" className={className} />
      <span className="sr-only">{rotulo}</span>
    </span>
  )
}

/** Marca do ticket cuja última fala é do cliente.
 *
 * Tem ícone e texto, e não só a cor, porque é o que diz a quem olha a fila onde
 * falta responder.
 *
 * `compacta` guarda o texto para o leitor de tela e deixa só o ícone enquanto a
 * janela não tem as três colunas: na tabela, a coluna do assunto é estreita
 * nessa largura, e a marca inteira comeria o assunto que ela acompanha.
 */
export function MarcaDeEspera({
  compacta = false,
  className = "",
}: {
  compacta?: boolean
  className?: string
}) {
  return (
    <span
      title={AGUARDA_RESPOSTA}
      className={`inline-flex h-6 flex-none items-center gap-1.5 rounded-[7px] bg-primary-soft text-xs font-[550] text-primary-strong ${
        compacta ? "px-[7px] lista:pr-2.5" : "pr-2.5 pl-[7px]"
      } ${className}`}
    >
      <MessageCircleReply aria-hidden="true" className="size-[13px]" />
      <span className={compacta ? "sr-only lista:not-sr-only" : ""}>
        {AGUARDA_RESPOSTA}
      </span>
    </span>
  )
}
