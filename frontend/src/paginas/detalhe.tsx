/** Tela 3 do guia visual: detalhe do ticket, com classificação manual.
 *
 * Duas colunas no computador — a mensagem do cliente à esquerda, com mais
 * espaço, e a classificação à direita — e uma coluna no celular. Classificar ou
 * corrigir acontece na própria coluna direita, sem abrir outra página.
 */

import {
  useCallback,
  useEffect,
  useId,
  useState,
  type FormEvent,
  type ReactNode,
} from "react"
import { ArrowLeft, Check, Copy, Mail } from "lucide-react"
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
  type CampoDaClassificacao,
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
  type Categoria,
  type Prioridade,
} from "@/api/painel"
import { CampoEmLista, opcoesDe } from "@/componentes/campo-em-lista"
import {
  SeloDePrioridade,
  SeloDeStatus,
  TextoDeCategoria,
} from "@/componentes/selos"
import { Topo } from "@/componentes/topo"
import { Button, buttonVariants } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import { Textarea } from "@/components/ui/textarea"
import { formatarChegada } from "@/lib/datas"
import { contarCaracteres, textoEnviado } from "@/lib/texto"

const FALHA_NA_LEITURA =
  "Não foi possível carregar o ticket agora. Verifique a conexão com a API."
const FALHA_NA_ACAO =
  "Não foi possível concluir a ação agora. Verifique a conexão com a API."
const SEM_SUGESTAO = "Sem sugestão da IA para este ticket."
const SEM_CLASSIFICACAO = "Este ticket ainda não tem classificação."

const OPCOES_DE_CATEGORIA = opcoesDe(CATEGORIAS, ROTULOS_DE_CATEGORIA)
const OPCOES_DE_PRIORIDADE = opcoesDe(PRIORIDADES, ROTULOS_DE_PRIORIDADE)

const CARTAO = "rounded-lg border border-border p-6"

// Mesma variante composta da tela pública: devolve o azul do foco por cima do
// vermelho do campo inválido, para o foco do teclado continuar visível.
const FOCO_EM_CAMPO_INVALIDO =
  "aria-invalid:focus-visible:border-ring aria-invalid:focus-visible:ring-ring/50"

function semOErroDe(
  erros: ErrosDaClassificacao,
  campo: CampoDaClassificacao
): ErrosDaClassificacao {
  const restantes = { ...erros }
  delete restantes[campo]
  return restantes
}

/** Estado inicial do formulário: os valores da classificação vigente, para
 * corrigir partindo do que está gravado em vez de digitar tudo de novo. */
function valoresIniciais(ticket: TicketDetalhado): EnvioDeClassificacao {
  const vigente = ticket.classificacao

  return {
    categoria: vigente?.categoria ?? "outros",
    prioridade: vigente?.prioridade ?? "media",
    assunto: vigente?.assunto ?? "",
    resposta_sugerida: vigente?.resposta_sugerida ?? "",
  }
}

function Secao({
  titulo,
  acao,
  children,
}: {
  titulo: string
  acao?: ReactNode
  children: ReactNode
}) {
  const id = useId()

  return (
    <section aria-labelledby={id} className={CARTAO}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id={id} className="text-base font-semibold">
          {titulo}
        </h2>
        {acao}
      </div>
      <div className="mt-4">{children}</div>
    </section>
  )
}

function Linha({ rotulo, children }: { rotulo: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[7.5rem_1fr] items-start gap-2 py-1.5">
      <span className="text-sm text-muted-foreground">{rotulo}</span>
      <span className="text-sm">{children}</span>
    </div>
  )
}

function Carregando() {
  return (
    <div
      aria-busy="true"
      aria-live="polite"
      className="grid gap-6 lg:grid-cols-3"
      data-testid="esqueleto-do-detalhe"
    >
      <span className="sr-only">Carregando o ticket.</span>
      <Skeleton className="h-64 w-full motion-reduce:animate-none lg:col-span-2" />
      <Skeleton className="h-64 w-full motion-reduce:animate-none" />
    </div>
  )
}

function Falha({
  titulo,
  texto,
  aoTentar,
}: {
  titulo: string
  texto: string
  aoTentar?: () => void
}) {
  return (
    <div
      role="alert"
      className="grid justify-items-start gap-3 rounded-lg border border-border p-8"
    >
      <p className="text-base font-semibold">{titulo}</p>
      <p className="text-sm text-muted-foreground">{texto}</p>
      {aoTentar ? (
        <Button type="button" size="lg" variant="outline" onClick={aoTentar}>
          Tentar novamente
        </Button>
      ) : null}
    </div>
  )
}

/** Botão de copiar a sugestão. A confirmação some sozinha, para o botão voltar
 * a dizer o que faz. */
function BotaoDeCopiar({ texto }: { texto: string }) {
  const [copiado, setCopiado] = useState(false)

  useEffect(() => {
    if (!copiado) return

    const relogio = setTimeout(() => setCopiado(false), 2000)
    return () => clearTimeout(relogio)
  }, [copiado])

  async function copiar() {
    try {
      await navigator.clipboard.writeText(texto)
      setCopiado(true)
    } catch {
      // Sem permissão para a área de transferência, o texto continua na tela
      // para ser copiado à mão; nada muda no botão.
    }
  }

  return (
    <Button type="button" size="sm" variant="outline" onClick={copiar}>
      {copiado ? (
        <Check aria-hidden="true" className="size-4" />
      ) : (
        <Copy aria-hidden="true" className="size-4" />
      )}
      {copiado ? "Copiado" : "Copiar"}
    </Button>
  )
}

/** Sugestão de resposta, separada da mensagem do cliente.
 *
 * Não existe botão de enviar: a resposta sai pelo programa de e-mail de quem
 * atende, no botão do cabeçalho.
 */
function Sugestao({ ticket }: { ticket: TicketDetalhado }) {
  const vigente = ticket.classificacao
  const sugestao = vigente?.resposta_sugerida ?? null
  // A sugestão da correção manual é escrita por quem atende, então o título só
  // credita a IA quando a classificação vigente veio dela.
  const titulo =
    vigente?.origem === "manual" ? "Sugestão de resposta" : "Sugestão da IA"

  if (sugestao === null) {
    return (
      <Secao titulo="Sugestão da IA">
        <p className="text-sm text-muted-foreground">{SEM_SUGESTAO}</p>
      </Secao>
    )
  }

  return (
    <Secao titulo={titulo} acao={<BotaoDeCopiar texto={sugestao} />}>
      <p className="text-sm whitespace-pre-wrap">{sugestao}</p>
    </Secao>
  )
}

function Classificacao({ ticket }: { ticket: TicketDetalhado }) {
  const vigente = ticket.classificacao

  if (vigente === null) {
    return (
      <Secao titulo="Classificação">
        <p className="text-sm text-muted-foreground">{SEM_CLASSIFICACAO}</p>
      </Secao>
    )
  }

  return (
    <Secao titulo="Classificação">
      <p className="text-sm font-medium">{ROTULOS_DE_ORIGEM[vigente.origem]}</p>
      <div className="mt-3 divide-y divide-border">
        <Linha rotulo="Categoria">
          <TextoDeCategoria categoria={vigente.categoria} />
        </Linha>
        <Linha rotulo="Prioridade">
          <SeloDePrioridade prioridade={vigente.prioridade} />
        </Linha>
        <Linha rotulo="Assunto">{vigente.assunto}</Linha>
      </div>
    </Secao>
  )
}

/** Formulário de classificação manual ou de correção, na própria coluna. */
function FormularioDaClassificacao({
  ticket,
  aoGravar,
}: {
  ticket: TicketDetalhado
  aoGravar: (atualizado: TicketDetalhado) => void
}) {
  const identificador = useId()
  const [valores, setValores] = useState(() => valoresIniciais(ticket))
  const [erros, setErros] = useState<ErrosDaClassificacao>({})
  const [falha, setFalha] = useState<string | null>(null)
  const [gravando, setGravando] = useState(false)
  const [gravado, setGravado] = useState(false)

  const corrigindo = ticket.classificacao !== null
  const idDoAssunto = `${identificador}-assunto`
  const idDaResposta = `${identificador}-resposta`
  const idDoContador = `${identificador}-contador`

  function atribuir<C extends CampoDaClassificacao>(
    campo: C,
    valor: EnvioDeClassificacao[C]
  ) {
    setValores((anteriores) => ({ ...anteriores, [campo]: valor }))
    // O aviso sai assim que o campo muda; a conferência inteira volta no envio.
    setErros((anteriores) => semOErroDe(anteriores, campo))
    setGravado(false)
  }

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    setFalha(null)
    setGravado(false)

    const encontrados = validarClassificacao(valores)
    setErros(encontrados)
    if (encontrados.assunto || encontrados.resposta_sugerida) {
      document.getElementById(idDoAssunto)?.focus()
      return
    }

    setGravando(true)
    try {
      const atualizado = await classificarTicket(String(ticket.id), valores)
      aoGravar(atualizado)
      // Os campos passam a mostrar o que ficou gravado, já com o espaço das
      // pontas aparado pela API.
      setValores(valoresIniciais(atualizado))
      setGravado(true)
    } catch (erro) {
      if (erro instanceof ErroDaApi && erro.status === 422) {
        const { campos, gerais } = separarErrosDaApi(erro.erros)
        setErros(campos)
        setFalha(
          gerais[0] ?? (Object.keys(campos).length > 0 ? null : erro.message)
        )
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
    <Secao
      titulo={corrigindo ? "Corrigir classificação" : "Classificar manualmente"}
    >
      <p className="text-sm text-muted-foreground">
        {corrigindo
          ? "A correção passa a valer no painel e mantém no histórico a classificação anterior."
          : "A classificação manual marca o ticket como classificado e dispensa a fila da IA."}
      </p>

      <form className="mt-6 grid gap-5" onSubmit={enviar} noValidate>
        <CampoEmLista
          rotulo="Categoria"
          valor={valores.categoria}
          opcoes={OPCOES_DE_CATEGORIA}
          desabilitado={gravando}
          aoEscolher={(categoria) =>
            atribuir("categoria", categoria as Categoria)
          }
        />
        <CampoEmLista
          rotulo="Prioridade"
          valor={valores.prioridade}
          opcoes={OPCOES_DE_PRIORIDADE}
          desabilitado={gravando}
          aoEscolher={(prioridade) =>
            atribuir("prioridade", prioridade as Prioridade)
          }
        />

        <div className="grid gap-2">
          <Label htmlFor={idDoAssunto}>Assunto</Label>
          <Input
            id={idDoAssunto}
            name="assunto"
            value={valores.assunto}
            disabled={gravando}
            aria-invalid={Boolean(erros.assunto)}
            aria-describedby={erros.assunto ? `${idDoAssunto}-erro` : undefined}
            onChange={(evento) => atribuir("assunto", evento.target.value)}
            className={`h-10 ${FOCO_EM_CAMPO_INVALIDO}`}
          />
          {erros.assunto ? (
            <p
              id={`${idDoAssunto}-erro`}
              role="alert"
              className="text-sm text-destructive"
            >
              {erros.assunto}
            </p>
          ) : null}
        </div>

        <div className="grid gap-2">
          <Label htmlFor={idDaResposta}>Sugestão de resposta (opcional)</Label>
          <Textarea
            id={idDaResposta}
            name="resposta_sugerida"
            rows={6}
            value={valores.resposta_sugerida}
            disabled={gravando}
            aria-invalid={Boolean(erros.resposta_sugerida)}
            aria-describedby={[
              erros.resposta_sugerida ? `${idDaResposta}-erro` : null,
              idDoContador,
            ]
              .filter(Boolean)
              .join(" ")}
            onChange={(evento) =>
              atribuir("resposta_sugerida", evento.target.value)
            }
            className={`min-h-32 ${FOCO_EM_CAMPO_INVALIDO}`}
          />
          {erros.resposta_sugerida ? (
            <p
              id={`${idDaResposta}-erro`}
              role="alert"
              className="text-sm text-destructive"
            >
              {erros.resposta_sugerida}
            </p>
          ) : null}
          <p
            id={idDoContador}
            className={
              escritos > RESPOSTA_MAXIMA
                ? "text-xs text-destructive"
                : "text-xs text-muted-foreground"
            }
          >
            {escritos} de {RESPOSTA_MAXIMA} caracteres
          </p>
        </div>

        {falha ? (
          <p role="alert" className="text-sm text-destructive">
            {falha}
          </p>
        ) : null}

        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" size="lg" disabled={gravando}>
            {gravando
              ? "Salvando..."
              : corrigindo
                ? "Salvar correção"
                : "Salvar classificação"}
          </Button>
          {/* A região viva existe desde antes da gravação e é sempre o mesmo
              elemento, para o leitor de tela anunciar a mudança do texto.
              Vazia, ela some só da vista: `display: none` a tiraria da árvore
              de acessibilidade e o anúncio poderia se perder.
              https://developer.mozilla.org/en-US/docs/Web/Accessibility/ARIA/Guides/Live_regions */}
          <p
            role="status"
            className={gravado ? "text-sm text-muted-foreground" : "sr-only"}
          >
            {gravado ? "Classificação salva." : ""}
          </p>
        </div>
      </form>
    </Secao>
  )
}

/** Ações sobre o ticket inteiro: responder por e-mail e resolver ou reabrir. */
function AcoesDoTicket({
  ticket,
  aoMudar,
}: {
  ticket: TicketDetalhado
  aoMudar: (atualizado: TicketDetalhado) => void
}) {
  const [agindo, setAgindo] = useState(false)
  const [falha, setFalha] = useState<string | null>(null)

  const resolvido = ticket.resolvido_em !== null
  // Só ticket classificado pode ser resolvido, como a API exige; por isso o
  // botão não aparece para um pendente ou em revisão manual.
  const podeResolver = !resolvido && ticket.status === "classificado"

  async function agir(acao: (id: string) => Promise<TicketDetalhado>) {
    setAgindo(true)
    setFalha(null)
    try {
      aoMudar(await acao(String(ticket.id)))
    } catch (erro) {
      setFalha(erro instanceof ErroDaApi ? erro.message : FALHA_NA_ACAO)
    } finally {
      setAgindo(false)
    }
  }

  return (
    <div className="grid justify-items-start gap-2">
      <div className="flex flex-wrap items-center gap-3">
        {/* Abre o programa de e-mail com destinatário, assunto e sugestão. A
            tela não envia nada: quem responde escreve no próprio programa.

            É uma âncora de verdade, com a aparência de botão: o `Button` do
            preset monta um `<button>` nativo e um `mailto` não é uma ação da
            página, é um endereço que o navegador entrega ao programa de e-mail. */}
        <a
          href={enderecoDeResposta(ticket)}
          className={buttonVariants({ size: "lg", variant: "outline" })}
        >
          <Mail aria-hidden="true" className="size-4" />
          Responder por e-mail
        </a>
        {resolvido ? (
          <Button
            type="button"
            size="lg"
            disabled={agindo}
            onClick={() => agir(reabrirTicket)}
          >
            Reabrir
          </Button>
        ) : null}
        {podeResolver ? (
          <Button
            type="button"
            size="lg"
            disabled={agindo}
            onClick={() => agir(resolverTicket)}
          >
            Marcar como resolvido
          </Button>
        ) : null}
      </div>
      {falha ? (
        <p role="alert" className="text-sm text-destructive">
          {falha}
        </p>
      ) : null}
    </div>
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
  // A volta preserva os filtros que o painel colocou no endereço do link.
  const { search } = useLocation()
  const { ticket, erro, carregando, trocar, tentar } = useTicket(id)

  const ausente = erro instanceof ErroDaApi && erro.status === 404

  return (
    <>
      <Topo />
      <main className="mx-auto w-full max-w-6xl px-4 py-8">
        <Link
          to={{ pathname: "/painel", search }}
          className="inline-flex items-center gap-1.5 rounded-sm text-sm font-medium text-primary outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <ArrowLeft aria-hidden="true" className="size-4" />
          Voltar ao painel
        </Link>

        {carregando ? (
          <div className="mt-6">
            <Carregando />
          </div>
        ) : ausente ? (
          <div className="mt-6">
            <Falha
              titulo="Ticket não encontrado"
              texto="Nenhum ticket com este número. Volte ao painel para ver a lista."
            />
          </div>
        ) : erro !== null || ticket === null ? (
          <div className="mt-6">
            <Falha
              titulo="Não foi possível carregar"
              texto={FALHA_NA_LEITURA}
              aoTentar={tentar}
            />
          </div>
        ) : (
          <>
            <div className="mt-6 flex flex-wrap items-start justify-between gap-4">
              <div className="grid gap-2">
                <h1 className="text-2xl font-semibold">Ticket {ticket.id}</h1>
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
                  <SeloDeStatus status={ticket.status} />
                  <span className="text-sm text-muted-foreground">
                    {ticket.resolvido_em === null
                      ? "Em aberto"
                      : `Resolvido em ${formatarChegada(ticket.resolvido_em)}`}
                  </span>
                </div>
              </div>
              <AcoesDoTicket ticket={ticket} aoMudar={trocar} />
            </div>

            <div className="mt-6 grid gap-6 lg:grid-cols-3">
              <div className="grid content-start gap-6 lg:col-span-2">
                <Secao titulo="Mensagem do cliente">
                  <div className="divide-y divide-border">
                    <Linha rotulo="Cliente">{ticket.nome}</Linha>
                    <Linha rotulo="E-mail">{ticket.email}</Linha>
                    <Linha rotulo="Chegada">
                      {formatarChegada(ticket.criado_em)}
                    </Linha>
                  </div>
                  <p
                    data-testid="mensagem-do-ticket"
                    className="mt-4 text-sm whitespace-pre-wrap"
                  >
                    {ticket.mensagem}
                  </p>
                </Secao>

                <Sugestao ticket={ticket} />
              </div>

              <div className="grid content-start gap-6">
                <Classificacao ticket={ticket} />
                {/* Sem chave: remontar a cada gravação descartaria a confirmação
                    "Classificação salva." junto com o resto do estado. Os campos
                    são atualizados pela própria resposta da API. */}
                <FormularioDaClassificacao ticket={ticket} aoGravar={trocar} />
              </div>
            </div>
          </>
        )}
      </main>
    </>
  )
}
