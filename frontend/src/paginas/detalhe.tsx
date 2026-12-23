/** Detalhe do ticket: a lista da visão, a conversa e os dados.
 *
 * Três colunas no computador. Abaixo de 1240px a lista sai, porque a conversa
 * precisa da largura; abaixo de 820px tudo vira uma coluna só.
 *
 * A caixa de resposta começa com a sugestão da classificação e pode ser
 * editada. Esse texto serve para copiar e para abrir o programa de e-mail, e
 * **não é salvo**: o que fica gravado é a sugestão do formulário de correção,
 * na coluna da direita. São campos diferentes de propósito, e a caixa é estado
 * local justamente para a atualização automática da lista nunca apagar o que
 * alguém está escrevendo.
 */

import {
  useCallback,
  useEffect,
  useState,
  type FormEvent,
  type ReactNode,
} from "react"
import {
  ArrowLeft,
  Check,
  Copy,
  Mail,
  Pencil,
  RotateCcw,
  Sparkles,
} from "lucide-react"
import { Link, useLocation, useParams } from "react-router"

import { ErroDaApi } from "@/api/cliente"
import {
  ROTULOS_DE_ORIGEM,
  buscarTicket,
  classificarTicket,
  enderecoDeResposta,
  reabrirTicket,
  resolverTicket,
  separarErrosDaApi,
  validarClassificacao,
  type EnvioDeClassificacao,
  type ErrosDaClassificacao,
  type TicketDetalhado,
} from "@/api/detalhe"
import { RESPOSTA_MAXIMA } from "@/api/limites"
import {
  CATEGORIAS,
  PRIORIDADES,
  ROTULOS_DE_CATEGORIA,
  ROTULOS_DE_PRIORIDADE,
  ROTULOS_DE_VISAO,
  filtrosDaUrl,
  urlDosFiltros,
  type Categoria,
  type Prioridade,
} from "@/api/painel"
import { Avatar } from "@/componentes/avatar"
import { Moldura, useContagens } from "@/componentes/moldura"
import { SEM_VALOR, TextoDePrioridade } from "@/componentes/prioridade"
import { SeloDeStatus, estadoDoTicket } from "@/componentes/status"
import { chegadaCompleta, diaDaConversa, formatarChegada } from "@/lib/datas"
import { contarCaracteres, textoEnviado } from "@/lib/texto"
import { BlocoDoTicket, useTickets } from "@/paginas/painel"

const SEM_SUGESTAO = "Sem sugestão da IA. Escreva a resposta."
const FALHA_NA_LEITURA =
  "Não foi possível carregar o ticket agora. Verifique a conexão com a API."
const FALHA_NA_ACAO =
  "Não foi possível concluir a ação agora. Verifique a conexão com a API."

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
 * Não existe botão de enviar: quem responde escreve no próprio programa de
 * e-mail, que abre já com o texto que está aqui.
 */
function CaixaDeResposta({
  ticket,
  resposta,
  aoEscrever,
}: {
  ticket: TicketDetalhado
  resposta: string
  aoEscrever: (texto: string) => void
}) {
  const [copiado, setCopiado] = useState(false)

  useEffect(() => {
    if (!copiado) return
    const relogio = setTimeout(() => setCopiado(false), 2000)
    return () => clearTimeout(relogio)
  }, [copiado])

  const origem = ticket.classificacao?.origem
  const temSugestao = Boolean(ticket.classificacao?.resposta_sugerida)
  const manual = origem === "manual"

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
    <div className="mx-2.5 mb-3.5 overflow-hidden rounded-[14px] border border-border shadow-[0_1px_2px_oklch(0.2_0.02_264/0.05)] focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/50 menu:mx-4 menu:mb-4">
      {/* Sem sugestão, a faixa não aparece: a caixa é só um lugar de escrever. */}
      {temSugestao ? (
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
      <textarea
        aria-label="Resposta ao cliente"
        placeholder={SEM_SUGESTAO}
        value={resposta}
        onChange={(evento) => aoEscrever(evento.target.value)}
        className="block [field-sizing:content] max-h-80 min-h-28 w-full resize-none border-0 px-3.5 py-3 leading-relaxed outline-none"
      />
      <div className="flex flex-wrap justify-end gap-2 px-3 pb-3">
        <button type="button" onClick={copiar} className={BOTAO}>
          {copiado ? (
            <Check aria-hidden="true" className="size-4" />
          ) : (
            <Copy aria-hidden="true" className="size-4" />
          )}
          {copiado ? "Copiado" : "Copiar"}
        </button>
        {/* O endereço leva o texto da caixa, não a sugestão gravada. */}
        <a
          href={enderecoDeResposta(ticket, resposta)}
          className={BOTAO_PRINCIPAL}
        >
          <Mail aria-hidden="true" className="size-4" />
          Responder por e-mail
        </a>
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
        <button type="submit" disabled={gravando} className={BOTAO_PRINCIPAL}>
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

/** Busca o ticket e guarda o que as ações devolvem.
 *
 * O nome começa com `use` porque o React exige esse prefixo para reconhecer um
 * hook, apesar do resto do código estar em português. Como no painel, o
 * carregamento é deduzido da chave guardada com os dados: enquanto o resultado
 * na mão for de outro ticket, a tela está carregando.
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

  // As ações devolvem o detalhe já atualizado, então a tela troca os dados sem
  // uma segunda viagem até a API.
  const trocar = useCallback(
    (ticket: TicketDetalhado) => setResultado({ chave, ticket, erro: null }),
    [chave]
  )

  return {
    ticket: doTicket?.ticket ?? null,
    erro: doTicket?.erro ?? null,
    carregando: doTicket === null,
    trocar,
    tentar: () => setTentativa((anterior) => anterior + 1),
  }
}

export function Detalhe() {
  const { id = "" } = useParams()
  // A volta preserva o recorte que o painel colocou no endereço.
  const { search } = useLocation()
  const filtros = filtrosDaUrl(new URLSearchParams(search))
  const busca = urlDosFiltros(filtros).toString()
  const voltar = busca ? `/painel?${busca}` : "/painel"

  const { ticket, erro, carregando, trocar, tentar } = useTicket(id)
  // A lista da esquerda é a mesma do painel, com a mesma atualização
  // automática. Ela nunca toca na caixa de resposta, que é estado local.
  const { tickets, carregamentos, recarregar } = useTickets(filtros)
  const [editando, setEditando] = useState(false)
  const [acao, setAcao] = useState<{ erro: string | null; ocupado: boolean }>({
    erro: null,
    ocupado: false,
  })
  const contagens = useContagens(carregamentos)

  const sugestaoSalva = ticket?.classificacao?.resposta_sugerida ?? ""
  const [resposta, setResposta] = useState("")
  // A caixa de resposta pertence a um ticket, não a um texto: guardamos de qual
  // ticket é o rascunho, e com que sugestão ele começou.
  const [base, setBase] = useState<{ id: number | null; sugestao: string }>({
    id: null,
    sugestao: "",
  })

  // Sincroniza durante a renderização, como o React recomenda para estado que
  // deriva de props.
  //
  // Trocar de ticket sempre reinicia a caixa, mesmo que os dois tenham a mesma
  // sugestão ou nenhuma: comparar só o texto faria o rascunho de um cliente
  // aparecer na conversa de outro, e ir junto no e-mail. Uma correção salva
  // também reinicia, porque muda o texto gravado. Uma atualização automática,
  // que traz o mesmo ticket com a mesma sugestão, não mexe no que está escrito.
  if (ticket && (ticket.id !== base.id || sugestaoSalva !== base.sugestao)) {
    setBase({ id: ticket.id, sugestao: sugestaoSalva })
    setResposta(sugestaoSalva)
    // O formulário de correção é do ticket anterior: fecha junto.
    if (ticket.id !== base.id) setEditando(false)
  }

  function trocarTicket(atualizado: TicketDetalhado) {
    trocar(atualizado)
    // Resolver, reabrir ou corrigir muda a lista e os números do menu: a lista
    // é buscada de novo, e as contagens vão junto, pelo contador de cargas.
    recarregar()
  }

  async function agir(
    ticketAtual: TicketDetalhado,
    acaoNaApi: (id: string) => Promise<TicketDetalhado>
  ) {
    setAcao({ erro: null, ocupado: true })
    try {
      trocarTicket(await acaoNaApi(String(ticketAtual.id)))
      setAcao({ erro: null, ocupado: false })
    } catch (falha) {
      setAcao({
        erro: falha instanceof ErroDaApi ? falha.message : FALHA_NA_ACAO,
        ocupado: false,
      })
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
              <p className="text-[12.5px] text-muted-foreground">
                Ticket {ticket.id}
              </p>
            </div>
            {resolvido ? (
              <button
                type="button"
                disabled={acao.ocupado}
                onClick={() => agir(ticket, reabrirTicket)}
                className={`${BOTAO} w-full menu:w-auto`}
              >
                <RotateCcw aria-hidden="true" className="size-4" />
                Reabrir
              </button>
            ) : ticket.status === "classificado" ? (
              <button
                type="button"
                disabled={acao.ocupado}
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

          <CaixaDeResposta
            ticket={ticket}
            resposta={resposta}
            aoEscrever={setResposta}
          />
        </div>

        <aside className="border-t border-line p-[18px] menu:overflow-auto menu:border-t-0 menu:border-l">
          <Classificacao
            ticket={ticket}
            editando={editando}
            aoEditar={() => setEditando(true)}
            aoGravar={(atualizado) => {
              trocarTicket(atualizado)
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
              <Dado rotulo="E-mail">{ticket.email}</Dado>
              <Dado rotulo="Canal">Formulário</Dado>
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
