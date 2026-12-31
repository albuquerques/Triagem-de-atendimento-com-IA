/** Detalhe do ticket: a lista da visão, a conversa e os dados.
 *
 * Três colunas no computador. Abaixo de 1240px a lista sai, porque a conversa
 * precisa da largura; abaixo de 820px tudo vira uma coluna só.
 *
 * A caixa de resposta começa com a sugestão da classificação e pode ser
 * editada. No formulário esse texto serve para copiar e para abrir o programa de
 * e-mail, e **não é salvo**: o que fica gravado é a sugestão do formulário de
 * correção, na coluna da direita. No Telegram ele é a resposta que sai pela API,
 * com uma chave de envio gerada aqui.
 *
 * A caixa é estado local de propósito: nem a atualização da lista nem a do
 * próprio ticket podem apagar o que alguém está escrevendo. O rascunho e a chave
 * pertencem ao id do ticket, então trocar de ticket nunca leva o texto de um
 * cliente para a conversa de outro.
 */

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react"
import {
  ArrowLeft,
  Check,
  Copy,
  LoaderCircle,
  Mail,
  Pencil,
  RotateCcw,
  SendHorizontal,
  Sparkles,
} from "lucide-react"
import { Link, useLocation, useParams } from "react-router"

import { ErroDaApi } from "@/api/cliente"
import {
  ROTULOS_DE_ORIGEM,
  aceitaMensagem,
  buscarTicket,
  classificarTicket,
  enderecoDeResposta,
  enviarMensagem,
  reabrirTicket,
  reenviarMensagem,
  resolverTicket,
  respondePorEmail,
  separarErrosDaApi,
  validarClassificacao,
  validarMensagem,
  type EnvioDeClassificacao,
  type ErrosDaClassificacao,
  type MensagemDaConversa,
  type TicketDetalhado,
} from "@/api/detalhe"
import { RESPOSTA_MAXIMA, TEXTO_MAXIMO } from "@/api/limites"
import {
  CATEGORIAS,
  PRIORIDADES,
  ROTULOS_DE_CANAL,
  ROTULOS_DE_CATEGORIA,
  ROTULOS_DE_PRIORIDADE,
  ROTULOS_DE_VISAO,
  filtrosDaUrl,
  urlDosFiltros,
  type Categoria,
  type Prioridade,
} from "@/api/painel"
import { Avatar } from "@/componentes/avatar"
import { IconeDoCanal } from "@/componentes/canal"
import { Conversa } from "@/componentes/conversa"
import { RegrasDaSugestao } from "@/componentes/regras-da-sugestao"
import { Moldura, useContagens } from "@/componentes/moldura"
import { SEM_VALOR, TextoDePrioridade } from "@/componentes/prioridade"
import { SeloDeStatus, estadoDoTicket } from "@/componentes/status"
import { novaChave } from "@/lib/chaves"
import { chegadaCompleta, diaDaConversa, formatarChegada } from "@/lib/datas"
import { contarCaracteres, textoEnviado } from "@/lib/texto"
import { MOTIVO_DO_BOTAO, useDemonstracao } from "@/componentes/demonstracao"
import {
  BlocoDoTicket,
  INTERVALO_DE_ATUALIZACAO,
  useTickets,
} from "@/paginas/painel"

const SEM_SUGESTAO = "Sem sugestão da IA. Escreva a resposta."
// Enquanto a triagem não termina ainda pode aparecer uma sugestão, então dizer
// que não há seria falso. Quem atende não precisa esperar por ela.
const IA_ANALISANDO = "A IA ainda está analisando. Você já pode responder."
const ESCREVA_A_RESPOSTA = "Escreva a resposta."
const FALHA_NA_LEITURA =
  "Não foi possível carregar o ticket agora. Verifique a conexão com a API."
const FALHA_NA_ACAO =
  "Não foi possível concluir a ação agora. Verifique a conexão com a API."
const FALHA_NO_ENVIO =
  "Não foi possível enviar a resposta agora. Verifique a conexão e tente de novo:" +
  " a mesma resposta não vira duas mensagens para o cliente."
const RESOLVIDO_SEM_ENVIO =
  "Este ticket está resolvido. Reabra o ticket para responder pelo Telegram."
const CAIXA_TRAVADA =
  "Enviando pelo Telegram. A caixa fica travada até a resposta chegar."
/** Liga o aviso ao campo, para quem usa leitor de tela ouvir os dois juntos. */
const AVISO_DO_ENVIO = "aviso-do-envio"

const BOTAO_BASE =
  "inline-flex h-9 items-center justify-center gap-[7px] rounded-[9px] border border-border bg-card font-[550] whitespace-nowrap outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50"
const BOTAO = `${BOTAO_BASE} px-[13px]`
// Quadrado, só com o ícone. Sem o padding desde o começo: juntar `px-0` ao
// `px-[13px]` do botão comum deixa a decisão para a ordem do CSS, e o ícone
// acabava espremido em 8px.
const BOTAO_ICONE = `${BOTAO_BASE} w-9 px-0`
const BOTAO_PRINCIPAL =
  "inline-flex h-9 items-center justify-center gap-[7px] rounded-[9px] border border-primary bg-primary px-[13px] font-[550] whitespace-nowrap text-primary-foreground outline-none hover:bg-primary-strong focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50"
const CAMPO =
  "w-full rounded-[9px] border border-input bg-card px-3 outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 aria-invalid:border-destructive"

function Dado({ rotulo, children }: { rotulo: string; children: ReactNode }) {
  return (
    <>
      <dt className="text-muted-foreground">{rotulo}</dt>
      <dd className="font-medium [overflow-wrap:anywhere]">{children}</dd>
    </>
  )
}

/** Caixa de resposta: a sugestão, editável, com copiar e responder.
 *
 * No formulário não existe botão de enviar: quem responde escreve no próprio
 * programa de e-mail, que abre já com o texto que está aqui. No Telegram a
 * resposta sai pelo sistema, então o botão principal é "Enviar pelo Telegram" e
 * o de e-mail não aparece: duas saídas para o mesmo atendimento, uma delas fora
 * do sistema, deixariam a conversa incompleta na tela.
 */
function CaixaDeResposta({
  ticket,
  resposta,
  comSugestao,
  aoEscrever,
  aoEnviar,
  enviando,
  erro,
}: {
  ticket: TicketDetalhado
  resposta: string
  /** A caixa foi preenchida com a sugestão deste ticket? É o que decide a faixa:
   * depois da primeira resposta do atendente a sugestão não preenche mais nada,
   * então anunciá-la seria falso. */
  comSugestao: boolean
  aoEscrever: (texto: string) => void
  aoEnviar: () => void
  enviando: boolean
  erro: string | null
}) {
  const [copiado, setCopiado] = useState(false)
  // O envio pelo Telegram grava a mensagem como pendente: é escrita, e na
  // demonstração não há processo do Telegram para entregá-la.
  const demonstracao = useDemonstracao()

  useEffect(() => {
    if (!copiado) return
    const relogio = setTimeout(() => setCopiado(false), 2000)
    return () => clearTimeout(relogio)
  }, [copiado])

  const origem = ticket.classificacao?.origem
  const manual = origem === "manual"
  // Com a sugestão já usada, o lembrete de que não há sugestão não cabe: o que a
  // caixa espera agora é a próxima resposta. Com a triagem em andamento, o que
  // cabe é dizer que ela ainda pode chegar.
  const sugestaoUsada =
    Boolean(ticket.classificacao?.resposta_sugerida) && !comSugestao
  const textoDeApoio = sugestaoUsada
    ? ESCREVA_A_RESPOSTA
    : ticket.status === "pendente"
      ? IA_ANALISANDO
      : SEM_SUGESTAO
  const porEmail = respondePorEmail(ticket)
  const porTelegram = aceitaMensagem(ticket)
  const escritos = contarCaracteres(textoEnviado(resposta))

  async function copiar() {
    try {
      await navigator.clipboard.writeText(resposta)
      setCopiado(true)
    } catch {
      // Sem permissão para a área de transferência, o texto continua na caixa
      // para ser copiado à mão.
    }
  }

  return (
    <div className="overflow-hidden rounded-[14px] border border-border shadow-[0_1px_2px_oklch(0.2_0.02_264/0.05)] focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/50">
      {/* Sem sugestão, a faixa não aparece: a caixa é só um lugar de escrever. */}
      {comSugestao ? (
        <p className="flex items-center gap-[7px] bg-primary-soft px-3.5 py-2.5 text-[13px] font-[550] text-primary-strong">
          {manual ? (
            <Pencil aria-hidden="true" className="size-4" />
          ) : (
            <Sparkles aria-hidden="true" className="size-4" />
          )}
          {manual ? "Sugestão de resposta" : "Sugestão da IA"}
          <span className="ml-auto font-normal">Revise antes de enviar</span>
        </p>
      ) : null}
      {/* Travada, e não desabilitada: o texto continua legível e selecionável,
          e o leitor de tela anuncia o campo do mesmo jeito. O aviso abaixo diz
          por que ela não aceita texto. */}
      <textarea
        aria-label="Resposta ao cliente"
        placeholder={textoDeApoio}
        value={resposta}
        readOnly={enviando}
        aria-describedby={enviando ? AVISO_DO_ENVIO : undefined}
        onChange={(evento) => aoEscrever(evento.target.value)}
        className={`block [field-sizing:content] max-h-80 min-h-28 w-full resize-none border-0 px-3.5 py-3 leading-relaxed outline-none ${
          enviando ? "bg-muted text-muted-foreground" : ""
        }`}
      />
      {enviando ? (
        <p
          id={AVISO_DO_ENVIO}
          aria-live="polite"
          className="flex items-center gap-1.5 px-3.5 pb-2 text-[13px] text-muted-foreground"
        >
          <LoaderCircle
            aria-hidden="true"
            className="size-3.5 animate-spin motion-reduce:animate-none"
          />
          {CAIXA_TRAVADA}
        </p>
      ) : null}
      {erro ? (
        <p role="alert" className="px-3.5 pb-2 text-[13px] text-destructive">
          {erro}
        </p>
      ) : null}
      <div className="flex flex-wrap items-center justify-end gap-2 px-3 pb-3">
        {porTelegram ? (
          <p
            className={`mr-auto text-xs ${
              escritos > TEXTO_MAXIMO
                ? "text-destructive"
                : "text-muted-foreground"
            }`}
          >
            {escritos} de {TEXTO_MAXIMO} caracteres
          </p>
        ) : null}
        {/* Resolvido, o envio fica indisponível como na API, que responde 409. */}
        {ticket.canal === "telegram" && !porTelegram ? (
          <p className="mr-auto text-xs text-muted-foreground">
            {RESOLVIDO_SEM_ENVIO}
          </p>
        ) : null}
        <button type="button" onClick={copiar} className={BOTAO}>
          {copiado ? (
            <Check aria-hidden="true" className="size-4" />
          ) : (
            <Copy aria-hidden="true" className="size-4" />
          )}
          {copiado ? "Copiado" : "Copiar"}
        </button>
        {/* O endereço leva o texto da caixa, não a sugestão gravada. */}
        {porEmail ? (
          <a
            href={enderecoDeResposta(ticket, resposta)}
            className={BOTAO_PRINCIPAL}
          >
            <Mail aria-hidden="true" className="size-4" />
            Responder por e-mail
          </a>
        ) : null}
        {porTelegram ? (
          <button
            type="button"
            onClick={aoEnviar}
            disabled={enviando || demonstracao}
            title={demonstracao ? MOTIVO_DO_BOTAO : undefined}
            className={BOTAO_PRINCIPAL}
          >
            <SendHorizontal aria-hidden="true" className="size-4" />
            {enviando ? "Enviando…" : "Enviar pelo Telegram"}
          </button>
        ) : null}
      </div>
    </div>
  )
}

/** Formulário de classificação ou correção, aberto na própria coluna. */
function FormularioDaClassificacao({
  ticket,
  aoGravar,
  aoCancelar,
}: {
  ticket: TicketDetalhado
  aoGravar: (atualizado: TicketDetalhado) => void
  aoCancelar: () => void
}) {
  const demonstracao = useDemonstracao()
  const vigente = ticket.classificacao
  const [valores, setValores] = useState<EnvioDeClassificacao>({
    categoria: vigente?.categoria ?? "outros",
    prioridade: vigente?.prioridade ?? "media",
    assunto: vigente?.assunto ?? "",
    resposta_sugerida: vigente?.resposta_sugerida ?? "",
  })
  const [erros, setErros] = useState<ErrosDaClassificacao>({})
  const [falha, setFalha] = useState<string | null>(null)
  const [gravando, setGravando] = useState(false)

  function atribuir<C extends keyof EnvioDeClassificacao>(
    campo: C,
    valor: EnvioDeClassificacao[C]
  ) {
    setValores((anteriores) => ({ ...anteriores, [campo]: valor }))
    setErros((anteriores) => {
      const restantes = { ...anteriores }
      delete restantes[campo]
      return restantes
    })
  }

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    setFalha(null)

    const encontrados = validarClassificacao(valores)
    setErros(encontrados)
    if (Object.keys(encontrados).length) {
      document.getElementById("classificacao-assunto")?.focus()
      return
    }

    setGravando(true)
    try {
      aoGravar(await classificarTicket(String(ticket.id), valores))
    } catch (erro) {
      if (erro instanceof ErroDaApi && erro.status === 422) {
        const { campos, gerais } = separarErrosDaApi(erro.erros)
        setErros(campos)
        setFalha(gerais[0] ?? null)
        return
      }
      // O texto digitado continua no estado, então nada se perde na falha.
      setFalha(erro instanceof ErroDaApi ? erro.message : FALHA_NA_ACAO)
    } finally {
      setGravando(false)
    }
  }

  const escritos = contarCaracteres(textoEnviado(valores.resposta_sugerida))

  return (
    <form onSubmit={enviar} noValidate>
      <div className="mb-3 grid gap-1.5">
        <label
          htmlFor="classificacao-categoria"
          className="text-[13px] font-[550]"
        >
          Categoria
        </label>
        <select
          id="classificacao-categoria"
          value={valores.categoria}
          disabled={gravando}
          onChange={(evento) =>
            atribuir("categoria", evento.target.value as Categoria)
          }
          className={`h-10 ${CAMPO}`}
        >
          {CATEGORIAS.map((valor) => (
            <option key={valor} value={valor}>
              {ROTULOS_DE_CATEGORIA[valor]}
            </option>
          ))}
        </select>
      </div>

      <div className="mb-3 grid gap-1.5">
        <label
          htmlFor="classificacao-prioridade"
          className="text-[13px] font-[550]"
        >
          Prioridade
        </label>
        <select
          id="classificacao-prioridade"
          value={valores.prioridade}
          disabled={gravando}
          onChange={(evento) =>
            atribuir("prioridade", evento.target.value as Prioridade)
          }
          className={`h-10 ${CAMPO}`}
        >
          {PRIORIDADES.map((valor) => (
            <option key={valor} value={valor}>
              {ROTULOS_DE_PRIORIDADE[valor]}
            </option>
          ))}
        </select>
      </div>

      <div className="mb-3 grid gap-1.5">
        <label
          htmlFor="classificacao-assunto"
          className="text-[13px] font-[550]"
        >
          Assunto
        </label>
        <input
          id="classificacao-assunto"
          value={valores.assunto}
          disabled={gravando}
          aria-invalid={Boolean(erros.assunto)}
          onChange={(evento) => atribuir("assunto", evento.target.value)}
          className={`h-10 ${CAMPO}`}
        />
        {erros.assunto ? (
          <p role="alert" className="text-[13px] text-destructive">
            {erros.assunto}
          </p>
        ) : null}
      </div>

      <div className="mb-3 grid gap-1.5">
        <label
          htmlFor="classificacao-resposta"
          className="text-[13px] font-[550]"
        >
          Sugestão de resposta
        </label>
        <textarea
          id="classificacao-resposta"
          rows={5}
          value={valores.resposta_sugerida}
          disabled={gravando}
          aria-invalid={Boolean(erros.resposta_sugerida)}
          onChange={(evento) =>
            atribuir("resposta_sugerida", evento.target.value)
          }
          className={`min-h-32 resize-y py-[11px] leading-relaxed ${CAMPO}`}
        />
        {erros.resposta_sugerida ? (
          <p role="alert" className="text-[13px] text-destructive">
            {erros.resposta_sugerida}
          </p>
        ) : null}
        <p
          className={`text-xs ${escritos > RESPOSTA_MAXIMA ? "text-destructive" : "text-muted-foreground"}`}
        >
          {escritos} de {RESPOSTA_MAXIMA} caracteres
        </p>
      </div>

      {falha ? (
        <p role="alert" className="mb-3 text-[13px] text-destructive">
          {falha}
        </p>
      ) : null}

      <div className="flex gap-2">
        <button
          type="submit"
          disabled={gravando || demonstracao}
          title={demonstracao ? MOTIVO_DO_BOTAO : undefined}
          className={BOTAO_PRINCIPAL}
        >
          {gravando ? "Salvando…" : "Salvar"}
        </button>
        <button
          type="button"
          onClick={aoCancelar}
          disabled={gravando}
          className={BOTAO}
        >
          Cancelar
        </button>
      </div>
    </form>
  )
}

function Classificacao({
  ticket,
  editando,
  aoEditar,
  aoGravar,
  aoCancelar,
}: {
  ticket: TicketDetalhado
  editando: boolean
  aoEditar: () => void
  aoGravar: (atualizado: TicketDetalhado) => void
  aoCancelar: () => void
}) {
  const vigente = ticket.classificacao

  return (
    <section>
      <h2 className="mb-2 flex min-h-7 items-center justify-between text-sm font-[650]">
        Classificação
        {editando ? null : (
          <button
            type="button"
            onClick={aoEditar}
            className="flex h-7 items-center gap-1.5 rounded-md px-1.5 text-[13px] font-[550] text-primary-strong outline-none hover:bg-primary-soft focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            <Pencil aria-hidden="true" className="size-[13px]" />
            {vigente ? "Corrigir" : "Classificar"}
          </button>
        )}
      </h2>

      {editando ? (
        <FormularioDaClassificacao
          ticket={ticket}
          aoGravar={aoGravar}
          aoCancelar={aoCancelar}
        />
      ) : (
        <>
          <dl className="grid grid-cols-[86px_minmax(0,1fr)] items-center gap-x-2 gap-y-2.5">
            <Dado rotulo="Status">
              <SeloDeStatus estado={estadoDoTicket(ticket)} />
            </Dado>
            <Dado rotulo="Prioridade">
              <TextoDePrioridade prioridade={vigente?.prioridade ?? null} />
            </Dado>
            <Dado rotulo="Categoria">
              {vigente ? ROTULOS_DE_CATEGORIA[vigente.categoria] : SEM_VALOR}
            </Dado>
          </dl>
          {vigente ? (
            <p className="mt-3.5 flex items-center gap-1.5 text-[12.5px] text-muted-foreground">
              {vigente.origem === "manual" ? (
                <Pencil aria-hidden="true" className="size-[13px]" />
              ) : (
                <Sparkles aria-hidden="true" className="size-[13px]" />
              )}
              {ROTULOS_DE_ORIGEM[vigente.origem]}
            </p>
          ) : null}
        </>
      )}
    </section>
  )
}

type Resultado = {
  /** Ticket e tentativa a que estes dados pertencem. */
  chave: string
  ticket: TicketDetalhado | null
  erro: ErroDaApi | true | null
}

/** O ticket ainda pode mudar sozinho?
 *
 * No Telegram em aberto, sim: chega mensagem nova do cliente e o estado do envio
 * das que saíram muda enquanto o processo do Telegram trabalha. Um ticket
 * pendente também muda sozinho, quando a triagem termina. Fora esses casos, nada
 * muda sem alguém agir, e buscar de novo só gastaria viagem.
 */
function mudaSozinho(ticket: TicketDetalhado): boolean {
  return (
    (ticket.canal === "telegram" && ticket.resolvido_em === null) ||
    ticket.status === "pendente"
  )
}

/** Coloca no detalhe a mensagem que a API devolveu.
 *
 * A chave repetida devolve a mensagem que já estava gravada, e o reenvio devolve
 * a mesma mensagem com outro estado: nos dois casos ela é trocada no lugar,
 * nunca acrescentada de novo.
 */
function comMensagem(
  vigente: TicketDetalhado,
  mensagem: MensagemDaConversa
): TicketDetalhado {
  const conhecida = vigente.conversa.some((item) => item.id === mensagem.id)

  return {
    ...vigente,
    conversa: conhecida
      ? vigente.conversa.map((item) =>
          item.id === mensagem.id ? mensagem : item
        )
      : [...vigente.conversa, mensagem],
  }
}

/** Com que texto a caixa de resposta começa neste ticket.
 *
 * A sugestão só preenche a caixa antes da primeira resposta do atendente: a
 * partir daí a conversa seguiu, e repor a sugestão escreveria de novo o que o
 * cliente já leu.
 */
function sugestaoDoTicket(ticket: TicketDetalhado): string {
  const jaRespondeu = ticket.conversa.some(
    (mensagem) => mensagem.autor === "atendente"
  )
  return jaRespondeu ? "" : (ticket.classificacao?.resposta_sugerida ?? "")
}

/** Busca o ticket, mantém o detalhe atualizado e guarda o que as ações devolvem.
 *
 * O nome começa com `use` porque o React exige esse prefixo para reconhecer um
 * hook, apesar do resto do código estar em português. Como no painel, o
 * carregamento é deduzido da chave guardada com os dados: enquanto o resultado
 * na mão for de outro ticket, a tela está carregando, e a atualização automática
 * reaproveita a mesma chave, trocando os dados sem fazer o esqueleto voltar.
 */
function useTicket(id: string) {
  const [resultado, setResultado] = useState<Resultado | null>(null)
  const [tentativa, setTentativa] = useState(0)

  const chave = `${tentativa}|${id}`

  useEffect(() => {
    const controle = new AbortController()
    // A resposta de um ticket abandonado não pode chegar ao estado.
    let abandonado = false

    buscarTicket(id, controle.signal)
      .then((ticket) => {
        if (!abandonado) setResultado({ chave, ticket, erro: null })
      })
      .catch((erro: unknown) => {
        if (abandonado || controle.signal.aborted) return
        setResultado({
          chave,
          ticket: null,
          erro: erro instanceof ErroDaApi ? erro : true,
        })
      })

    return () => {
      abandonado = true
      controle.abort()
    }
  }, [chave, id])

  const doTicket = resultado?.chave === chave ? resultado : null
  const atualiza = doTicket?.ticket ? mudaSozinho(doTicket.ticket) : false

  // Como no painel, a atualização vive dentro do efeito para que a busca em voo
  // pertença ao ciclo que a começou: ao trocar de ticket ou sair da tela, ela é
  // cancelada junto. A caixa de resposta é estado local e não é tocada aqui.
  useEffect(() => {
    if (!atualiza) return

    const controle = new AbortController()
    let abandonado = false
    let emAndamento = false

    const ciclo = setInterval(() => {
      // Uma busca por vez: enquanto a resposta não chega, o ciclo seguinte não
      // começa outra, que poderia responder fora de ordem.
      if (emAndamento) return
      emAndamento = true

      buscarTicket(id, controle.signal)
        .then((ticket) => {
          if (!abandonado) setResultado({ chave, ticket, erro: null })
        })
        .catch(() => {
          // Mantém o ticket na tela; o próximo ciclo tenta de novo.
        })
        .finally(() => {
          emAndamento = false
        })
    }, INTERVALO_DE_ATUALIZACAO)

    return () => {
      abandonado = true
      clearInterval(ciclo)
      controle.abort()
    }
  }, [atualiza, chave, id])

  /** Aplica na tela o que uma ação devolveu.
   *
   * Uma ação começa em um ticket e pode terminar depois de a pessoa ter trocado
   * de ticket, sobretudo com a API lenta. Dois cuidados, por isso, valem para
   * qualquer ação — enviar, reenviar, resolver, reabrir ou corrigir — e ficam
   * aqui, e não em cada uma delas:
   *
   * O resultado que chega tarde é descartado em silêncio, porque a tela já é de
   * outro ticket. Antes, ele entrava com a chave do ciclo em que a ação começou,
   * e a tela, que esperava a chave do ticket novo, voltava ao esqueleto e não
   * saía mais.
   *
   * E a mudança é aplicada sobre o estado vigente, não sobre o ticket que a ação
   * levou na mão: a atualização automática pode ter trazido uma fala nova do
   * cliente enquanto o pedido estava em voo, e ela não pode sumir da tela.
   */
  const aplicar = useCallback(
    (
      ticketId: number,
      mudanca: (vigente: TicketDetalhado) => TicketDetalhado
    ) => {
      setResultado((atual) =>
        atual?.ticket && atual.ticket.id === ticketId
          ? { ...atual, ticket: mudanca(atual.ticket), erro: null }
          : atual
      )
    },
    []
  )

  return {
    ticket: doTicket?.ticket ?? null,
    erro: doTicket?.erro ?? null,
    carregando: doTicket === null,
    aplicar,
    tentar: () => setTentativa((anterior) => anterior + 1),
  }
}

export function Detalhe() {
  const demonstracao = useDemonstracao()
  const { id = "" } = useParams()
  // A volta preserva o recorte que o painel colocou no endereço.
  const { search } = useLocation()
  const filtros = filtrosDaUrl(new URLSearchParams(search))
  const busca = urlDosFiltros(filtros).toString()
  const voltar = busca ? `/painel?${busca}` : "/painel"

  const { ticket, erro, carregando, aplicar, tentar } = useTicket(id)
  // A lista da esquerda é a mesma do painel, com a mesma atualização
  // automática. Ela nunca toca na caixa de resposta, que é estado local.
  const { tickets, carregamentos, recarregar } = useTickets(filtros)
  const [editando, setEditando] = useState(false)
  const [acao, setAcao] = useState<{ erro: string | null; ocupado: boolean }>({
    erro: null,
    ocupado: false,
  })
  const contagens = useContagens(carregamentos)

  const sugestaoDaCaixa = ticket ? sugestaoDoTicket(ticket) : ""

  const [resposta, setResposta] = useState("")
  // A caixa de resposta pertence a um ticket, não a um texto: guardamos de qual
  // ticket é o rascunho, e com que sugestão ele começou.
  const [base, setBase] = useState<{ id: number | null; sugestao: string }>({
    id: null,
    sugestao: "",
  })
  // A chave de envio também pertence ao ticket, e ao texto que ela identifica:
  // tentar de novo a mesma resposta usa a mesma chave, e a API devolve a
  // mensagem já gravada em vez de mandar outra. Texto alterado é outra resposta,
  // então ganha outra chave.
  const [chave, setChave] = useState<{ texto: string; valor: string } | null>(
    null
  )
  const [envio, setEnvio] = useState<{
    erro: string | null
    enviando: boolean
  }>({ erro: null, enviando: false })
  const [reenviando, setReenviando] = useState<number | null>(null)

  // Qual ticket está na tela agora. Quem começa uma ação guarda o ticket daquele
  // momento na closure, e o rascunho, o aviso de envio e o estado da ação são de
  // quem está aberto: um resultado que chega depois da troca não pode mexer
  // neles. `aplicar` cuida da mesma regra para os dados do ticket.
  //
  // A marca é anotada depois da pintura, e não durante: quando uma ação termina,
  // a troca de ticket que veio antes dela já está na tela.
  const naTela = useRef<number | null>(null)
  const idNaTela = ticket?.id ?? null
  useEffect(() => {
    naTela.current = idNaTela
  }, [idNaTela])

  function aindaAberto(ticketId: number): boolean {
    return naTela.current === ticketId
  }

  /** Põe um texto na caixa como ponto de partida e zera o que era do anterior.
   *
   * A chave vale para o texto que saiu da tela: com outro texto na caixa, ela
   * não serve mais.
   */
  function semear(id: number, sugestao: string) {
    setBase({ id, sugestao })
    setResposta(sugestao)
    setChave(null)
    setEnvio({ erro: null, enviando: false })
  }

  // A caixa ainda está como foi semeada, sem ninguém ter digitado nela?
  const intocada = resposta === base.sugestao

  // Sincroniza durante a renderização, como o React recomenda para estado que
  // deriva de props.
  //
  // Trocar de ticket sempre reinicia a caixa, mesmo que os dois tenham a mesma
  // sugestão ou nenhuma: comparar só o texto faria o rascunho de um cliente
  // aparecer na conversa de outro, e ir junto no e-mail ou no Telegram.
  //
  // No mesmo ticket, a sugestão só entra na caixa se ninguém digitou nela. Um
  // ticket do Telegram nasce pendente e a triagem termina segundos depois, com
  // a tela aberta: sem essa condição, a sugestão que chega pela atualização
  // automática apagaria a resposta que o atendente está escrevendo. Caixa
  // intocada, a sugestão nova aparece, que é o que se espera dela.
  if (ticket) {
    if (ticket.id !== base.id) {
      semear(ticket.id, sugestaoDaCaixa)
      // O formulário de correção, o aviso de erro e o botão ocupado são do
      // ticket anterior: fecham junto.
      setEditando(false)
      setAcao({ erro: null, ocupado: false })
      setReenviando(null)
    } else if (sugestaoDaCaixa !== base.sugestao && intocada) {
      semear(ticket.id, sugestaoDaCaixa)
    }
  }

  function trocarTicket(atualizado: TicketDetalhado) {
    aplicar(atualizado.id, () => atualizado)
    // Resolver, reabrir ou corrigir muda a lista e os números do menu: a lista
    // é buscada de novo, e as contagens vão junto, pelo contador de cargas. Isso
    // vale mesmo se a pessoa já tiver trocado de ticket, porque a lista é a
    // mesma.
    recarregar()
  }

  async function agir(
    ticketAtual: TicketDetalhado,
    acaoNaApi: (id: string) => Promise<TicketDetalhado>
  ) {
    setAcao({ erro: null, ocupado: true })
    try {
      trocarTicket(await acaoNaApi(String(ticketAtual.id)))
      if (!aindaAberto(ticketAtual.id)) return
      setAcao({ erro: null, ocupado: false })
    } catch (falha) {
      // O aviso é do ticket onde a ação começou: com outro na tela, ele cairia
      // em cima de quem não pediu nada.
      if (!aindaAberto(ticketAtual.id)) return
      setAcao({
        erro: falha instanceof ErroDaApi ? falha.message : FALHA_NA_ACAO,
        ocupado: false,
      })
    }
  }

  async function enviar(ticketAtual: TicketDetalhado) {
    const aviso = validarMensagem(resposta)
    if (aviso) {
      setEnvio({ erro: aviso, enviando: false })
      return
    }

    const texto = textoEnviado(resposta)
    // Mesma resposta, mesma chave: é o que faz um clique repetido, ou uma nova
    // tentativa depois de a rede cair, não virar duas mensagens para o cliente.
    const daVez = chave?.texto === texto ? chave : { texto, valor: novaChave() }
    if (daVez !== chave) setChave(daVez)

    setEnvio({ erro: null, enviando: true })
    try {
      const mensagem = await enviarMensagem(
        String(ticketAtual.id),
        texto,
        daVez.valor
      )
      // A mensagem entra na conversa vigente, que pode ter andado enquanto o
      // pedido estava em voo.
      aplicar(ticketAtual.id, (vigente) => comMensagem(vigente, mensagem))
      recarregar()
      if (!aindaAberto(ticketAtual.id)) return
      // Enviada, a caixa volta ao ponto de partida: vazia, sem chave e sem
      // sugestão semeada. A base precisa ir junto, senão a faixa continuaria
      // anunciando uma sugestão que não está mais diante de quem atende. A
      // caixa esteve travada desde o clique, então nada se perde aqui.
      semear(ticketAtual.id, "")
    } catch (falha) {
      if (!aindaAberto(ticketAtual.id)) return
      // O texto continua na caixa, com a mesma chave, para tentar de novo.
      setEnvio({
        erro: falha instanceof ErroDaApi ? falha.message : FALHA_NO_ENVIO,
        enviando: false,
      })
    }
  }

  async function reenviar(
    ticketAtual: TicketDetalhado,
    mensagem: MensagemDaConversa
  ) {
    setReenviando(mensagem.id)
    setAcao({ erro: null, ocupado: true })
    try {
      const atualizada = await reenviarMensagem(
        String(ticketAtual.id),
        mensagem.id
      )
      // Só a mensagem muda: o ticket continua onde estava na lista e nas
      // contagens, então aqui não há recarga a pedir.
      aplicar(ticketAtual.id, (vigente) => comMensagem(vigente, atualizada))
      if (!aindaAberto(ticketAtual.id)) return
      setAcao({ erro: null, ocupado: false })
    } catch (falha) {
      if (!aindaAberto(ticketAtual.id)) return
      setAcao({
        erro: falha instanceof ErroDaApi ? falha.message : FALHA_NA_ACAO,
        ocupado: false,
      })
    } finally {
      if (aindaAberto(ticketAtual.id)) setReenviando(null)
    }
  }

  const ausente = erro instanceof ErroDaApi && erro.status === 404

  if (carregando || erro !== null || ticket === null) {
    return (
      <Moldura filtros={filtros} contagens={contagens}>
        <div className="p-6">
          <Link
            to={voltar}
            className={`${BOTAO_ICONE} mb-6`}
            aria-label="Voltar ao painel"
          >
            <ArrowLeft aria-hidden="true" className="size-4 shrink-0" />
          </Link>
          {carregando ? (
            <p
              aria-busy="true"
              aria-live="polite"
              data-testid="esqueleto-do-detalhe"
              className="text-muted-foreground"
            >
              Carregando o ticket.
            </p>
          ) : (
            <div role="alert" className="text-muted-foreground">
              <strong className="mb-1 block text-base font-[650] text-foreground">
                {ausente
                  ? "Ticket não encontrado"
                  : "Não foi possível carregar"}
              </strong>
              <p>
                {ausente
                  ? "Nenhum ticket com este número. Volte ao painel para ver a lista."
                  : FALHA_NA_LEITURA}
              </p>
              {ausente ? null : (
                <button
                  type="button"
                  onClick={tentar}
                  className={`${BOTAO} mt-4`}
                >
                  Tentar novamente
                </button>
              )}
            </div>
          )}
        </div>
      </Moldura>
    )
  }

  const resolvido = ticket.resolvido_em !== null

  return (
    <Moldura filtros={filtros} contagens={contagens}>
      <div className="grid min-h-0 flex-1 menu:grid-cols-[minmax(0,1fr)_300px] menu:overflow-hidden lista:grid-cols-[292px_minmax(0,1fr)_308px]">
        {/* Lista da visão, só onde há largura para as três colunas. */}
        <div className="hidden overflow-auto border-r border-line lista:block">
          <h2 className="sticky top-0 z-10 bg-card px-[18px] pt-5 pb-3 text-[15px] font-[650]">
            {ROTULOS_DE_VISAO[filtros.visao]}
          </h2>
          {(tickets ?? []).map((item) => (
            <BlocoDoTicket
              key={item.id}
              ticket={item}
              busca={busca}
              ativo={item.id === ticket.id}
            />
          ))}
        </div>

        <div className="flex min-w-0 flex-col menu:overflow-hidden">
          <div className="flex flex-wrap items-center gap-3 border-b border-line px-3.5 py-3 menu:px-5 menu:py-3.5">
            <Link
              to={voltar}
              className={BOTAO_ICONE}
              aria-label="Voltar ao painel"
            >
              <ArrowLeft aria-hidden="true" className="size-4 shrink-0" />
            </Link>
            <div className="min-w-0 flex-1">
              <h1 className="truncate text-base font-[650] tracking-[-0.01em]">
                {ticket.classificacao?.assunto ?? "Ticket sem classificação"}
              </h1>
              <p className="flex items-center gap-1.5 text-[12.5px] text-muted-foreground">
                <span>Ticket {ticket.id}</span>
                <span aria-hidden="true">·</span>
                <IconeDoCanal canal={ticket.canal} decorativo />
                <span>{ROTULOS_DE_CANAL[ticket.canal]}</span>
              </p>
            </div>
            {resolvido ? (
              <button
                type="button"
                disabled={acao.ocupado || demonstracao}
                title={demonstracao ? MOTIVO_DO_BOTAO : undefined}
                onClick={() => agir(ticket, reabrirTicket)}
                className={`${BOTAO} w-full menu:w-auto`}
              >
                <RotateCcw aria-hidden="true" className="size-4" />
                Reabrir
              </button>
            ) : ticket.status === "classificado" ? (
              <button
                type="button"
                disabled={acao.ocupado || demonstracao}
                title={demonstracao ? MOTIVO_DO_BOTAO : undefined}
                onClick={() => agir(ticket, resolverTicket)}
                className={`${BOTAO} w-full menu:w-auto`}
              >
                <Check aria-hidden="true" className="size-4" />
                Marcar como resolvido
              </button>
            ) : null}
          </div>

          {acao.erro ? (
            <p role="alert" className="px-5 pt-3 text-[13px] text-destructive">
              {acao.erro}
            </p>
          ) : null}

          {/* No Telegram a conversa tem ida e volta; no formulário há uma
              mensagem só, a que criou o ticket, e a tela continua a de sempre. */}
          {ticket.canal === "telegram" ? (
            <Conversa
              mensagens={ticket.conversa}
              nomeDoCliente={ticket.nome}
              reenviando={reenviando}
              aoReenviar={(mensagem) => reenviar(ticket, mensagem)}
            />
          ) : (
            <div className="flex flex-1 flex-col gap-4 overflow-auto px-3.5 py-5 menu:px-5 menu:py-6">
              <span className="self-center text-xs text-muted-foreground">
                {diaDaConversa(ticket.criado_em)}
              </span>
              <div className="flex max-w-[94%] items-end gap-2.5 menu:max-w-[82%]">
                <Avatar
                  nome={ticket.nome}
                  className="size-[30px] text-[11.5px]"
                />
                <div className="rounded-2xl rounded-bl-[5px] bg-muted px-[15px] py-3">
                  <p
                    data-testid="mensagem-do-ticket"
                    className="leading-relaxed [overflow-wrap:anywhere] whitespace-pre-wrap"
                  >
                    {ticket.mensagem}
                  </p>
                  <small className="mt-1.5 block text-xs text-muted-foreground">
                    {ticket.nome}, {formatarChegada(ticket.criado_em)} pelo
                    formulário
                  </small>
                </div>
              </div>
            </div>
          )}

          {/* A caixa e a procedência da sugestão andam juntas: a margem é
              deste bloco, para as duas ficarem alinhadas. */}
          <div className="px-2.5 pb-3.5 menu:px-4 menu:pb-4">
            <CaixaDeResposta
              ticket={ticket}
              resposta={resposta}
              comSugestao={base.sugestao !== ""}
              aoEscrever={(texto) => {
                setResposta(texto)
                if (envio.erro) setEnvio({ erro: null, enviando: false })
              }}
              aoEnviar={() => enviar(ticket)}
              enviando={envio.enviando}
              erro={envio.erro}
            />
            <RegrasDaSugestao classificacao={ticket.classificacao} />
          </div>
        </div>

        <aside className="border-t border-line p-[18px] menu:overflow-auto menu:border-t-0 menu:border-l">
          <Classificacao
            ticket={ticket}
            editando={editando}
            aoEditar={() => setEditando(true)}
            aoGravar={(atualizado) => {
              trocarTicket(atualizado)
              if (!aindaAberto(atualizado.id)) return
              // Quem salvou a correção acabou de escrever a sugestão: ela entra
              // na caixa mesmo que houvesse rascunho, porque é a ação de uma
              // pessoa, e não a atualização automática mexendo sozinha.
              semear(atualizado.id, sugestaoDoTicket(atualizado))
              setEditando(false)
            }}
            aoCancelar={() => setEditando(false)}
          />

          <section className="mt-5 border-t border-line pt-5">
            <h2 className="mb-2 flex min-h-7 items-center text-sm font-[650]">
              Cliente
            </h2>
            <dl className="grid grid-cols-[86px_minmax(0,1fr)] items-center gap-x-2 gap-y-2.5">
              <Dado rotulo="Nome">{ticket.nome}</Dado>
              {/* O e-mail é opcional no Telegram, onde o cliente não informa
                  endereço: sem ele, o travessão ocupa o lugar. */}
              <Dado rotulo="E-mail">{ticket.email ?? SEM_VALOR}</Dado>
              <Dado rotulo="Canal">
                <span className="flex items-center gap-1.5">
                  <IconeDoCanal canal={ticket.canal} decorativo />
                  {ROTULOS_DE_CANAL[ticket.canal]}
                </span>
              </Dado>
              <Dado rotulo="Chegada">
                <time
                  dateTime={ticket.criado_em}
                  title={chegadaCompleta(ticket.criado_em)}
                >
                  {diaDaConversa(ticket.criado_em)},{" "}
                  {formatarChegada(ticket.criado_em)}
                </time>
              </Dado>
              {resolvido ? (
                <Dado rotulo="Resolvido em">
                  {chegadaCompleta(ticket.resolvido_em!)}
                </Dado>
              ) : null}
            </dl>
          </section>
        </aside>
      </div>
    </Moldura>
  )
}
