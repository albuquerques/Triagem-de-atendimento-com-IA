/** Criação e edição de uma regra da base de conhecimento.
 *
 * A mesma tela serve aos dois casos: sem id na rota é uma regra nova, com id é a
 * edição da que já existe. Os limites e o contador de caracteres repetem os da
 * API, que é quem decide; a tela só avisa antes da viagem até o servidor.
 *
 * Sair com texto não salvo pede confirmação, porque a regra escrita aqui não
 * fica em rascunho em lugar nenhum: fechar a tela por engano perde o texto. A
 * confirmação cobre todas as saídas — Cancelar, o botão de voltar, um clique no
 * menu lateral, o "voltar" do navegador e o fechamento da aba. As quatro
 * primeiras são navegações do roteador e passam pelo `useBlocker`, que o
 * roteador de dados do `App.tsx` oferece; o fechamento da aba só o navegador
 * pode interceptar, pelo `beforeunload`.
 *
 * Ativar e desativar não ficam aqui: são ações da lista, e desativar pede
 * confirmação própria lá.
 */

import { useEffect, useRef, useState, type FormEvent } from "react"
import { ArrowLeft } from "lucide-react"
import {
  Link,
  useBlocker,
  useLocation,
  useNavigate,
  useParams,
} from "react-router"

import {
  ENDERECO_DA_BASE,
  LIMITES,
  buscarArtigo,
  criarArtigo,
  editarArtigo,
  separarErrosDaApi,
  validarArtigo,
  type Artigo,
  type EnvioDeArtigo,
  type ErrosDoArtigo,
} from "@/api/artigos"
import { ErroDaApi } from "@/api/cliente"
import {
  CATEGORIAS,
  FILTROS_PADRAO,
  ROTULOS_DE_CATEGORIA,
  type Categoria,
} from "@/api/painel"
import { Moldura, useContagens } from "@/componentes/moldura"
import { Skeleton } from "@/components/ui/skeleton"
import { chegadaCompleta } from "@/lib/datas"
import { contarCaracteres, textoEnviado } from "@/lib/texto"
import { MOTIVO_DO_BOTAO, useDemonstracao } from "@/componentes/demonstracao"

/** A categoria é opcional na API. Na tela ela precisa de um valor, porque o
 * `select` nativo não tem nulo, então este valor representa a ausência. */
const QUALQUER = "qualquer"

export const AVISO_DE_SAIDA =
  "Sair sem salvar? O texto escrito nesta regra será perdido."

const FALHA_NA_LEITURA =
  "Não foi possível carregar esta regra agora. Verifique a conexão com a API."
const FALHA_AO_SALVAR =
  "Não foi possível salvar a regra agora. O texto continua aqui; tente novamente."
export const REGRA_AUSENTE =
  "Não há regra neste endereço. Ele pode estar errado ou vir de um link antigo."

/** Erros que falam do endereço, e não da API.
 *
 * O 404 é a regra que não existe. O 422 é o id que nem chega a ser um número:
 * a rota da API recebe `int`, então `/painel/base/abc` para nela. Nos dois casos
 * o problema está no endereço, e mandar conferir a conexão só mandaria quem
 * atende procurar no lugar errado.
 */
const ENDERECO_INVALIDO = new Set([404, 422])

const VAZIO: EnvioDeArtigo = { titulo: "", conteudo: "", categoria: null }

const BOTAO_BASE =
  "inline-flex h-9 items-center justify-center gap-[7px] rounded-[9px] border border-border bg-card font-[550] whitespace-nowrap outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50"
const BOTAO = `${BOTAO_BASE} px-[13px]`
const BOTAO_ICONE = `${BOTAO_BASE} w-9 px-0`
const BOTAO_PRINCIPAL =
  "inline-flex h-9 items-center justify-center gap-[7px] rounded-[9px] border border-primary bg-primary px-[13px] font-[550] whitespace-nowrap text-primary-foreground outline-none hover:bg-primary-strong focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50"
const CAMPO =
  "w-full rounded-[9px] border border-input bg-card px-3 outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 aria-invalid:border-destructive"

/** O que foi escrito é diferente do que está gravado? É o que decide a
 * confirmação de saída. A comparação usa o texto já aparado, porque é ele que
 * seria enviado: um espaço a mais no fim não é texto a perder. */
function temMudanca(valores: EnvioDeArtigo, originais: EnvioDeArtigo): boolean {
  return (
    textoEnviado(valores.titulo) !== textoEnviado(originais.titulo) ||
    textoEnviado(valores.conteudo) !== textoEnviado(originais.conteudo) ||
    valores.categoria !== originais.categoria
  )
}

type Carga = {
  /** Regra a que estes dados pertencem. */
  chave: string
  artigo: Artigo | null
  erro: string | null
}

function doArtigo(artigo: Artigo): EnvioDeArtigo {
  return {
    titulo: artigo.titulo,
    conteudo: artigo.conteudo,
    categoria: artigo.categoria,
  }
}

function Contador({
  escritos,
  maximo,
  id,
}: {
  escritos: number
  maximo: number
  id: string
}) {
  return (
    <p
      id={id}
      className={`text-xs ${escritos > maximo ? "text-destructive" : "text-muted-foreground"}`}
    >
      {escritos} de {maximo} caracteres
    </p>
  )
}

/** A confirmação da saída, na própria tela, com o foco em "Continuar
 * editando": quem só errou o clique volta ao texto sem perder nada. */
function ConfirmarSaida({
  aoSair,
  aoFicar,
}: {
  aoSair: () => void
  aoFicar: () => void
}) {
  const ficar = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    ficar.current?.focus()
  }, [])

  return (
    <div
      role="alert"
      className="mb-4 flex flex-wrap items-center gap-2.5 rounded-[9px] border border-border bg-muted px-3.5 py-3 text-[13px]"
    >
      <p className="min-w-0 flex-1">{AVISO_DE_SAIDA}</p>
      <span className="flex flex-none gap-2">
        <button type="button" ref={ficar} onClick={aoFicar} className={BOTAO}>
          Continuar editando
        </button>
        <button type="button" onClick={aoSair} className={BOTAO}>
          Sair sem salvar
        </button>
      </span>
    </div>
  )
}

export function PaginaDoArtigo() {
  const demonstracao = useDemonstracao()
  const { id } = useParams()
  const navegar = useNavigate()
  const { search } = useLocation()
  const contagens = useContagens(0)

  const novo = id === undefined
  const volta = `${ENDERECO_DA_BASE}${search}`

  const [valores, setValores] = useState<EnvioDeArtigo>(VAZIO)
  /** O que está gravado, para saber o que mudou. Na regra nova, o vazio. */
  const [originais, setOriginais] = useState<EnvioDeArtigo>(VAZIO)
  const [carga, setCarga] = useState<Carga | null>(null)
  const [erros, setErros] = useState<ErrosDoArtigo>({})
  const [falha, setFalha] = useState<string | null>(null)
  const [salvando, setSalvando] = useState(false)

  const sujo = temMudanca(valores, originais)

  /** Libera a próxima navegação do roteador. Salvar não pode pedir confirmação,
   * e na hora de navegar o estado ainda não reflete o que acabou de ser
   * gravado: a saída liberada é uma marca fora do estado, lida no momento em
   * que o roteador pergunta. */
  const liberado = useRef(false)

  // Toda saída desta tela passa por aqui: Cancelar e o botão de voltar navegam
  // como os outros, então a pergunta é a mesma venha de onde vier.
  const bloqueio = useBlocker(
    ({ currentLocation, nextLocation }) =>
      sujo &&
      !liberado.current &&
      currentLocation.pathname !== nextLocation.pathname
  )

  // Como no painel, o carregamento é deduzido da chave guardada com os dados:
  // enquanto o resultado na mão for de outra regra, a tela está carregando.
  const chave = id ?? "novo"
  const daRegra = carga?.chave === chave ? carga : null
  const artigo = daRegra?.artigo ?? null
  const erroDaLeitura = daRegra?.erro ?? null
  const carregando = !novo && daRegra === null

  useEffect(() => {
    if (novo) return

    const controle = new AbortController()
    // A resposta de uma regra abandonada não pode chegar ao estado.
    let abandonado = false

    buscarArtigo(id, controle.signal)
      .then((encontrado) => {
        if (abandonado) return
        setCarga({ chave, artigo: encontrado, erro: null })
        setValores(doArtigo(encontrado))
        setOriginais(doArtigo(encontrado))
      })
      .catch((erro: unknown) => {
        if (abandonado || controle.signal.aborted) return
        setCarga({
          chave,
          artigo: null,
          erro:
            erro instanceof ErroDaApi && ENDERECO_INVALIDO.has(erro.status)
              ? REGRA_AUSENTE
              : FALHA_NA_LEITURA,
        })
      })

    return () => {
      abandonado = true
      controle.abort()
    }
  }, [chave, id, novo])

  // Fechar ou recarregar a aba com texto não salvo pede a confirmação do
  // próprio navegador, que é a única que vale nesse momento.
  useEffect(() => {
    if (!sujo) return

    function perguntar(evento: BeforeUnloadEvent) {
      evento.preventDefault()
    }

    window.addEventListener("beforeunload", perguntar)
    return () => window.removeEventListener("beforeunload", perguntar)
  }, [sujo])

  function atribuir<C extends keyof EnvioDeArtigo>(
    campo: C,
    valor: EnvioDeArtigo[C]
  ) {
    setValores((anteriores) => ({ ...anteriores, [campo]: valor }))
    setErros((anteriores) => {
      const restantes = { ...anteriores }
      delete restantes[campo]
      return restantes
    })
    // Digitar é continuar editando: o aviso sai da tela e a navegação que ele
    // segurava é descartada.
    if (bloqueio.state === "blocked") bloqueio.reset()
  }

  function sair() {
    navegar(volta)
  }

  async function salvar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    setFalha(null)

    const encontrados = validarArtigo(valores)
    setErros(encontrados)
    if (encontrados.titulo) {
      document.getElementById("artigo-titulo")?.focus()
      return
    }
    if (encontrados.conteudo) {
      document.getElementById("artigo-conteudo")?.focus()
      return
    }

    setSalvando(true)
    try {
      await (novo ? criarArtigo(valores) : editarArtigo(id, valores))
      // Gravado, não há mais texto a perder: a volta é direta.
      setOriginais(valores)
      liberado.current = true
      navegar(volta)
    } catch (erro) {
      if (erro instanceof ErroDaApi && erro.status === 422) {
        const { campos, gerais } = separarErrosDaApi(erro.erros)
        setErros(campos)
        setFalha(
          gerais[0] ?? (Object.keys(campos).length > 0 ? null : erro.message)
        )
        return
      }
      // O texto escrito continua no estado, então nada se perde na falha.
      setFalha(FALHA_AO_SALVAR)
    } finally {
      setSalvando(false)
    }
  }

  const titulo = novo ? "Nova regra" : "Editar regra"

  return (
    <Moldura filtros={FILTROS_PADRAO} contagens={contagens} secao="base">
      <div className="flex flex-wrap items-center gap-3 border-b border-line px-3.5 py-3 menu:px-5 menu:py-3.5">
        <button
          type="button"
          onClick={sair}
          aria-label="Voltar à base de conhecimento"
          className={BOTAO_ICONE}
        >
          <ArrowLeft aria-hidden="true" className="size-4 shrink-0" />
        </button>
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-base font-[650] tracking-[-0.01em]">
            {titulo}
          </h1>
          <p className="text-[12.5px] text-muted-foreground">
            {artigo
              ? `Atualizada em ${chegadaCompleta(artigo.atualizado_em)}${
                  artigo.ativo ? "" : " · Inativa"
                }`
              : "A regra entra no que a IA lê antes de sugerir a resposta."}
          </p>
        </div>
      </div>

      <div className="flex-1 overflow-auto px-4 py-5 menu:px-6 menu:py-6">
        {carregando ? (
          <div
            aria-busy="true"
            aria-live="polite"
            className="grid max-w-[640px] gap-3"
            data-testid="esqueleto-do-artigo"
          >
            <span className="sr-only">Carregando a regra.</span>
            <Skeleton className="h-10 w-full motion-reduce:animate-none" />
            <Skeleton className="h-10 w-full motion-reduce:animate-none" />
            <Skeleton className="h-48 w-full motion-reduce:animate-none" />
          </div>
        ) : erroDaLeitura ? (
          <div role="alert" className="max-w-[640px] text-muted-foreground">
            <strong className="mb-1 block text-base font-[650] text-foreground">
              Não foi possível abrir a regra
            </strong>
            <p>{erroDaLeitura}</p>
            <Link to={volta} className={`${BOTAO} mt-4`}>
              Voltar à base de conhecimento
            </Link>
          </div>
        ) : (
          <form onSubmit={salvar} noValidate className="max-w-[640px]">
            {bloqueio.state === "blocked" ? (
              <ConfirmarSaida
                aoSair={bloqueio.proceed}
                aoFicar={bloqueio.reset}
              />
            ) : null}

            <div className="mb-4 grid gap-1.5">
              <label htmlFor="artigo-titulo" className="text-[13px] font-[550]">
                Título
              </label>
              <input
                id="artigo-titulo"
                value={valores.titulo}
                disabled={salvando}
                aria-invalid={Boolean(erros.titulo)}
                aria-describedby="artigo-titulo-contador"
                onChange={(evento) => atribuir("titulo", evento.target.value)}
                className={`h-10 ${CAMPO}`}
              />
              {erros.titulo ? (
                <p role="alert" className="text-[13px] text-destructive">
                  {erros.titulo}
                </p>
              ) : null}
              <Contador
                id="artigo-titulo-contador"
                escritos={contarCaracteres(textoEnviado(valores.titulo))}
                maximo={LIMITES.titulo!}
              />
            </div>

            <div className="mb-4 grid gap-1.5">
              <label
                htmlFor="artigo-categoria"
                className="text-[13px] font-[550]"
              >
                Categoria
              </label>
              <select
                id="artigo-categoria"
                value={valores.categoria ?? QUALQUER}
                disabled={salvando}
                onChange={(evento) =>
                  atribuir(
                    "categoria",
                    evento.target.value === QUALQUER
                      ? null
                      : (evento.target.value as Categoria)
                  )
                }
                className={`h-10 ${CAMPO}`}
              >
                {/* Sem categoria, a regra vale para qualquer uma: o prazo de
                    reembolso aparece em financeiro e em cancelamento. */}
                <option value={QUALQUER}>Qualquer categoria</option>
                {CATEGORIAS.map((valor) => (
                  <option key={valor} value={valor}>
                    {ROTULOS_DE_CATEGORIA[valor]}
                  </option>
                ))}
              </select>
            </div>

            <div className="mb-4 grid gap-1.5">
              <label
                htmlFor="artigo-conteudo"
                className="text-[13px] font-[550]"
              >
                Texto da regra
              </label>
              <textarea
                id="artigo-conteudo"
                rows={10}
                value={valores.conteudo}
                disabled={salvando}
                aria-invalid={Boolean(erros.conteudo)}
                aria-describedby="artigo-conteudo-contador"
                onChange={(evento) => atribuir("conteudo", evento.target.value)}
                className={`min-h-56 resize-y py-[11px] leading-relaxed ${CAMPO}`}
              />
              {erros.conteudo ? (
                <p role="alert" className="text-[13px] text-destructive">
                  {erros.conteudo}
                </p>
              ) : null}
              <Contador
                id="artigo-conteudo-contador"
                escritos={contarCaracteres(textoEnviado(valores.conteudo))}
                maximo={LIMITES.conteudo!}
              />
            </div>

            {falha ? (
              <p role="alert" className="mb-3 text-[13px] text-destructive">
                {falha}
              </p>
            ) : null}

            <div className="flex flex-wrap gap-2">
              <button
                type="submit"
                disabled={salvando || demonstracao}
                title={demonstracao ? MOTIVO_DO_BOTAO : undefined}
                className={BOTAO_PRINCIPAL}
              >
                {salvando ? "Salvando…" : "Salvar"}
              </button>
              <button
                type="button"
                onClick={sair}
                disabled={salvando}
                className={BOTAO}
              >
                Cancelar
              </button>
            </div>
          </form>
        )}
      </div>
    </Moldura>
  )
}
