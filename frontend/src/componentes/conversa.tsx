/** Conversa do ticket: as falas em ordem, com o autor, a hora e o envio.
 *
 * O cliente fica à esquerda e o atendimento à direita, em azul, como em qualquer
 * conversa; o que o próprio Encaminha escreveu fica discreto no meio, porque não
 * é fala de nenhum dos dois. Cada mensagem que sai do sistema mostra o estado da
 * entrega, e a que falhou tem a ação de reenviar.
 *
 * A rolagem é desta coluna: mensagem nova só puxa a rolagem de quem já estava no
 * fim. Quem está lendo mais acima continua onde parou, porque a atualização
 * automática não pode arrastar a leitura.
 */

import { useLayoutEffect, useRef, useState } from "react"
import {
  Check,
  Clock,
  LoaderCircle,
  RotateCcw,
  TriangleAlert,
} from "lucide-react"

import {
  ROTULOS_DE_ENVIO,
  entregaIncerta,
  type EnvioDaMensagem,
  type EstadoDeEnvio,
  type MensagemDaConversa,
} from "@/api/detalhe"
import { Avatar } from "@/componentes/avatar"
import { MOTIVO_DO_BOTAO, useDemonstracao } from "@/componentes/demonstracao"
import { chegadaCompleta, diaDaConversa, formatarHora } from "@/lib/datas"

export const AVISO_DE_ENTREGA_INCERTA =
  "Esta mensagem pode ter sido entregue. Reenviar pode repetir a resposta para o cliente."

/** Distância do fim, em pixels, dentro da qual a conversa ainda é considerada
 * "no fim". Uma linha de texto de folga evita que um pixel de diferença faça a
 * mensagem nova deixar de aparecer para quem acabou de responder. */
const FOLGA_DO_FIM = 24

const ICONES_DO_ENVIO: Record<EstadoDeEnvio, typeof Check> = {
  pendente: Clock,
  enviando: LoaderCircle,
  enviado: Check,
  falhou: TriangleAlert,
}

const BOTAO_PEQUENO =
  "inline-flex h-7 items-center gap-1.5 rounded-[7px] border border-border bg-card px-2 text-xs font-[550] whitespace-nowrap outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50"

function Horario({ iso, className = "" }: { iso: string; className?: string }) {
  return (
    <time dateTime={iso} title={chegadaCompleta(iso)} className={className}>
      {formatarHora(iso)}
    </time>
  )
}

/** Hora e estado da entrega, no rodapé da própria mensagem. */
function RodapeDoEnvio({
  criadoEm,
  envio,
  claro,
}: {
  criadoEm: string
  envio: EnvioDaMensagem
  claro: boolean
}) {
  const Icone = ICONES_DO_ENVIO[envio.estado]

  return (
    <small
      className={`mt-1.5 flex items-center gap-1.5 text-xs ${
        claro ? "text-primary-foreground/80" : "text-muted-foreground"
      }`}
    >
      <Horario iso={criadoEm} />
      <span aria-hidden="true">·</span>
      <span className="inline-flex items-center gap-1">
        <Icone
          aria-hidden="true"
          className={`size-3.5 ${
            envio.estado === "enviando"
              ? "animate-spin motion-reduce:animate-none"
              : ""
          }`}
        />
        {ROTULOS_DE_ENVIO[envio.estado]}
      </span>
    </small>
  )
}

/** O que aparece abaixo de uma mensagem que falhou: o motivo e o reenvio.
 *
 * Fica fora do balão porque o vermelho do aviso precisa do fundo branco para ser
 * lido, e porque o reenvio é uma ação sobre a mensagem, não parte dela.
 */
function FalhaDoEnvio({
  envio,
  reenviando,
  aoReenviar,
}: {
  envio: EnvioDaMensagem
  reenviando: boolean
  aoReenviar: () => void
}) {
  const [confirmando, setConfirmando] = useState(false)
  const incerta = entregaIncerta(envio)
  // Reenviar devolve a mensagem à fila de envio, que é escrita: na
  // demonstração o servidor recusaria, e o aviso de entrega incerta deixaria
  // o visitante achando que acabou de responder a um cliente de verdade.
  const demonstracao = useDemonstracao()

  return (
    <div className="mt-1.5 text-right text-xs text-muted-foreground">
      <p className="[overflow-wrap:anywhere] text-destructive">
        {envio.erro ?? "A entrega falhou."}
      </p>
      {envio.tentativas > 1 ? (
        <p className="mt-0.5">{envio.tentativas} tentativas</p>
      ) : null}

      {confirmando ? (
        <div className="mt-1.5">
          <p className="mb-1.5">{AVISO_DE_ENTREGA_INCERTA}</p>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              disabled={reenviando || demonstracao}
              title={demonstracao ? MOTIVO_DO_BOTAO : undefined}
              onClick={() => {
                setConfirmando(false)
                aoReenviar()
              }}
              className={BOTAO_PEQUENO}
            >
              Reenviar mesmo assim
            </button>
            <button
              type="button"
              onClick={() => setConfirmando(false)}
              className={BOTAO_PEQUENO}
            >
              Cancelar
            </button>
          </div>
        </div>
      ) : (
        <button
          type="button"
          disabled={reenviando || demonstracao}
          title={demonstracao ? MOTIVO_DO_BOTAO : undefined}
          // Reenviar o que pode ter saído repetiria a resposta para o cliente,
          // então aqui a tela pergunta antes em vez de mandar de novo.
          onClick={() => (incerta ? setConfirmando(true) : aoReenviar())}
          className={`${BOTAO_PEQUENO} mt-1.5`}
        >
          <RotateCcw aria-hidden="true" className="size-3.5" />
          {reenviando ? "Reenviando…" : "Reenviar"}
        </button>
      )}
    </div>
  )
}

function Texto({ children }: { children: string }) {
  return (
    <p className="leading-relaxed [overflow-wrap:anywhere] whitespace-pre-wrap">
      {children}
    </p>
  )
}

function Fala({
  mensagem,
  nomeDoCliente,
  reenviando,
  aoReenviar,
}: {
  mensagem: MensagemDaConversa
  nomeDoCliente: string
  reenviando: boolean
  aoReenviar: (mensagem: MensagemDaConversa) => void
}) {
  const { autor, envio } = mensagem

  // O aviso automático sai em nome do Encaminha, não de uma pessoa: fica no
  // meio, menor, para não se confundir com a fala de quem atende.
  if (autor === "sistema") {
    return (
      <div className="mx-auto max-w-[88%] rounded-xl bg-muted px-3.5 py-2 text-center text-[13px] text-muted-foreground">
        <Texto>{mensagem.texto}</Texto>
        {envio ? (
          <small className="mt-1 flex items-center justify-center gap-1.5 text-xs">
            <Horario iso={mensagem.criado_em} />
            <span aria-hidden="true">·</span>
            {ROTULOS_DE_ENVIO[envio.estado]}
          </small>
        ) : null}
      </div>
    )
  }

  if (autor === "cliente") {
    return (
      <div className="flex max-w-[94%] items-end gap-2.5 menu:max-w-[82%]">
        <Avatar nome={nomeDoCliente} className="size-[30px] text-[11.5px]" />
        <div className="rounded-2xl rounded-bl-[5px] bg-muted px-[15px] py-3">
          <Texto>{mensagem.texto}</Texto>
          <small className="mt-1.5 block text-xs text-muted-foreground">
            {nomeDoCliente}, <Horario iso={mensagem.criado_em} />
          </small>
        </div>
      </div>
    )
  }

  return (
    <div className="ml-auto max-w-[94%] menu:max-w-[82%]">
      <div className="rounded-2xl rounded-br-[5px] bg-primary px-[15px] py-3 text-primary-foreground">
        <Texto>{mensagem.texto}</Texto>
        {envio ? (
          <RodapeDoEnvio criadoEm={mensagem.criado_em} envio={envio} claro />
        ) : null}
      </div>
      {envio?.estado === "falhou" ? (
        <FalhaDoEnvio
          envio={envio}
          reenviando={reenviando}
          aoReenviar={() => aoReenviar(mensagem)}
        />
      ) : null}
    </div>
  )
}

/** Dia a que a mensagem pertence, no fuso de quem olha a tela. */
function diaDaMensagem(iso: string): string {
  return new Date(iso).toDateString()
}

export function Conversa({
  mensagens,
  nomeDoCliente,
  reenviando = null,
  aoReenviar,
}: {
  mensagens: MensagemDaConversa[]
  nomeDoCliente: string
  /** Id da mensagem cujo reenvio está em andamento. */
  reenviando?: number | null
  aoReenviar: (mensagem: MensagemDaConversa) => void
}) {
  const coluna = useRef<HTMLDivElement>(null)
  // Começa no fim: ao abrir o ticket, o que importa é a última fala.
  const noFim = useRef(true)

  const ultima = mensagens.at(-1)?.id ?? 0

  // Antes da pintura, para a rolagem não dar um salto visível.
  useLayoutEffect(() => {
    const elemento = coluna.current
    if (!elemento || !noFim.current) return
    elemento.scrollTop = elemento.scrollHeight
  }, [ultima, mensagens.length])

  function acompanhar() {
    const elemento = coluna.current
    if (!elemento) return
    const restante =
      elemento.scrollHeight - elemento.scrollTop - elemento.clientHeight
    noFim.current = restante <= FOLGA_DO_FIM
  }

  return (
    <div
      ref={coluna}
      onScroll={acompanhar}
      data-testid="conversa"
      className="flex-1 overflow-auto px-3.5 py-5 menu:px-5 menu:py-6"
    >
      <ol className="flex flex-col gap-4">
        {mensagens.map((mensagem, posicao) => {
          const anterior = mensagens[posicao - 1]
          const novoDia =
            anterior === undefined ||
            diaDaMensagem(anterior.criado_em) !==
              diaDaMensagem(mensagem.criado_em)

          return (
            <li key={mensagem.id} className="flex flex-col gap-4">
              {novoDia ? (
                <span className="self-center text-xs text-muted-foreground">
                  {diaDaConversa(mensagem.criado_em)}
                </span>
              ) : null}
              <Fala
                mensagem={mensagem}
                nomeDoCliente={nomeDoCliente}
                reenviando={reenviando === mensagem.id}
                aoReenviar={aoReenviar}
              />
            </li>
          )
        })}
      </ol>
    </div>
  )
}
