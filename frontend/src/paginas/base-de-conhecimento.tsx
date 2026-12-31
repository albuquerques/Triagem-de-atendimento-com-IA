/** Base de conhecimento: as regras da empresa que a IA consulta.
 *
 * Mesma moldura do painel, com o item próprio no menu: é outro assunto, não uma
 * quarta fila de tickets. A lista tem busca, filtro de categoria e filtro de
 * estado, os três guardados na URL, como no painel.
 *
 * Não existe exclusão: uma regra sai de circulação sendo desativada, e por isso
 * desativar pede confirmação e reativar não. Desativar muda o que a IA lê na
 * próxima triagem; reativar só devolve à busca uma regra que já foi escrita, e
 * desfazer é um clique.
 *
 * A lista não se atualiza sozinha: uma regra só muda quando alguém a edita por
 * esta tela, ao contrário do ticket, que muda quando a triagem termina.
 */

import { Fragment, useEffect, useState } from "react"
import { BookOpen, CircleCheck, CircleSlash, Plus, Search } from "lucide-react"
import { Link, useSearchParams } from "react-router"

import {
  ENDERECO_DA_BASE,
  ESTADOS,
  FILTROS_DA_BASE_PADRAO,
  ROTULOS_DE_ESTADO,
  SEM_CATEGORIA,
  ativarArtigo,
  desativarArtigo,
  filtrarArtigos,
  filtrosDaBaseDaUrl,
  listarArtigos,
  temRecorteDaBase,
  urlDaBase,
  type Artigo,
  type Estado,
  type FiltrosDaBase,
} from "@/api/artigos"
import {
  CATEGORIAS,
  FILTROS_PADRAO,
  ROTULOS_DE_CATEGORIA,
  TODOS,
  type Categoria,
} from "@/api/painel"
import { MOTIVO_DO_BOTAO, useDemonstracao } from "@/componentes/demonstracao"
import { Escolha } from "@/componentes/escolha"
import { Moldura, useContagens } from "@/componentes/moldura"
import { Skeleton } from "@/components/ui/skeleton"
import { chegadaCompleta, formatarChegada } from "@/lib/datas"

const FALHA_NA_LISTA =
  "Não foi possível carregar a base de conhecimento agora. Verifique a conexão com a API."
/** O subtítulo quando a leitura falha. A contagem de regras não existe nesse
 * estado, e "Carregando…" ficaria dizendo que a tela ainda está a caminho. */
export const SUBTITULO_DA_FALHA = "Não foi possível carregar as regras."
const FALHA_NA_ACAO =
  "Não foi possível mudar a regra agora. Tente novamente em instantes."

/** Rótulo da regra sem categoria. Ela não está incompleta: vale para qualquer
 * categoria, como o prazo de reembolso, que serve a financeiro e a
 * cancelamento. */
const QUALQUER_CATEGORIA = "Qualquer"

const COLUNAS = [
  { rotulo: "Regra", largura: undefined },
  { rotulo: "Categoria", largura: "168px" },
  { rotulo: "Estado", largura: "116px" },
  { rotulo: "Atualizada", largura: "112px" },
  { rotulo: "Ações", largura: "188px" },
] as const

const CELULA = "h-13 border-b border-line px-3"

const BOTAO_PEQUENO =
  "inline-flex h-7 items-center gap-1.5 rounded-[7px] border border-border bg-card px-2 text-xs font-[550] whitespace-nowrap outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50"
const BOTAO =
  "inline-flex h-9 items-center justify-center gap-[7px] rounded-[9px] border border-border bg-card px-[13px] font-[550] whitespace-nowrap outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50"
const BOTAO_PRINCIPAL =
  "inline-flex h-9 items-center justify-center gap-[7px] rounded-[9px] border border-primary bg-primary px-[13px] font-[550] whitespace-nowrap text-primary-foreground outline-none hover:bg-primary-strong focus-visible:ring-3 focus-visible:ring-ring/50"

/** O endereço do formulário carrega o recorte, para a volta cair na mesma
 * lista. */
export function enderecoDoArtigo(id: number | "novo", busca: string): string {
  const caminho = `${ENDERECO_DA_BASE}/${id}`
  return busca ? `${caminho}?${busca}` : caminho
}

export function avisoDaDesativacao(artigo: Artigo): string {
  return `Desativar “${artigo.titulo}”? A busca das regras deixa de encontrá-la na próxima triagem. As classificações que já a usaram continuam com o texto da época, e a regra pode ser reativada depois.`
}

/** Selo de ativa ou inativa. Ícone e texto, nunca só a cor. */
function SeloDoEstado({ ativo }: { ativo: boolean }) {
  const Icone = ativo ? CircleCheck : CircleSlash

  return (
    <span
      className={`inline-flex h-6 items-center gap-1.5 rounded-[7px] pr-2.5 pl-[7px] text-xs font-[550] ${
        ativo
          ? "bg-success-soft text-success"
          : "bg-muted text-muted-foreground"
      }`}
    >
      <Icone aria-hidden="true" className="size-[13px]" />
      {ativo ? "Ativa" : "Inativa"}
    </span>
  )
}

function Atualizada({ iso }: { iso: string }) {
  return (
    <time dateTime={iso} title={chegadaCompleta(iso)}>
      {formatarChegada(iso)}
    </time>
  )
}

function TextoDaCategoria({ categoria }: { categoria: Categoria | null }) {
  if (categoria) return <>{ROTULOS_DE_CATEGORIA[categoria]}</>
  return <span className="text-muted-foreground">{QUALQUER_CATEGORIA}</span>
}

/** Marca das regras que vieram do arquivo versionado: a carga inicial volta a
 * reconhecê-las pela chave, então uma delas desativada não some da base. */
function RegraInicial({ chave }: { chave: string | null }) {
  if (!chave) return null

  return (
    <span
      title={`Regra inicial (${chave})`}
      className="flex-none rounded-[7px] bg-muted px-[7px] py-px text-xs font-[550] text-muted-foreground"
    >
      Inicial
    </span>
  )
}

function Acoes({
  artigo,
  ocupado,
  busca,
  aoDesativar,
  aoAtivar,
}: {
  artigo: Artigo
  ocupado: boolean
  busca: string
  aoDesativar: () => void
  aoAtivar: () => void
}) {
  // Ativar e desativar gravam: na demonstração os dois saem de circulação pelo
  // mesmo motivo dos outros botões. "Editar" continua ligado porque é um link
  // para uma tela de leitura — quem grava lá é o "Salvar", e ele já está
  // desligado.
  const demonstracao = useDemonstracao()

  return (
    <span className="flex flex-wrap items-center gap-1.5">
      <Link to={enderecoDoArtigo(artigo.id, busca)} className={BOTAO_PEQUENO}>
        Editar
      </Link>
      {artigo.ativo ? (
        <button
          type="button"
          disabled={ocupado || demonstracao}
          title={demonstracao ? MOTIVO_DO_BOTAO : undefined}
          onClick={aoDesativar}
          className={BOTAO_PEQUENO}
        >
          Desativar
        </button>
      ) : (
        <button
          type="button"
          disabled={ocupado || demonstracao}
          title={demonstracao ? MOTIVO_DO_BOTAO : undefined}
          onClick={aoAtivar}
          className={BOTAO_PEQUENO}
        >
          Ativar
        </button>
      )}
    </span>
  )
}

/** A confirmação da desativação, em uma faixa logo abaixo da regra: a pergunta
 * inteira cabe aqui, e quem desiste continua vendo a regra de onde partiu. */
function ConfirmarDesativacao({
  artigo,
  ocupado,
  aoConfirmar,
  aoCancelar,
}: {
  artigo: Artigo
  ocupado: boolean
  aoConfirmar: () => void
  aoCancelar: () => void
}) {
  // Com o "Desativar" desligado esta faixa não chega a abrir na demonstração,
  // mas a confirmação é ela própria uma escrita: deixá-la ligada seria contar
  // com a ordem dos cliques em vez de com o motivo.
  const demonstracao = useDemonstracao()

  return (
    <div className="flex flex-wrap items-center gap-2.5 bg-muted px-4 py-3 text-[13px] menu:px-6">
      <p className="min-w-0 flex-1">{avisoDaDesativacao(artigo)}</p>
      <span className="flex flex-none gap-2">
        <button
          type="button"
          disabled={ocupado || demonstracao}
          title={demonstracao ? MOTIVO_DO_BOTAO : undefined}
          onClick={aoConfirmar}
          className={BOTAO_PEQUENO}
        >
          Desativar mesmo assim
        </button>
        <button
          type="button"
          disabled={ocupado}
          onClick={aoCancelar}
          className={BOTAO_PEQUENO}
        >
          Cancelar
        </button>
      </span>
    </div>
  )
}

function Carregando() {
  return (
    <div
      aria-busy="true"
      aria-live="polite"
      className="grid gap-px p-4 menu:p-0"
      data-testid="esqueleto-da-base"
    >
      <span className="sr-only">Carregando as regras.</span>
      {Array.from({ length: 8 }, (_, posicao) => (
        <Skeleton
          key={posicao}
          className="h-13 w-full rounded-none motion-reduce:animate-none"
        />
      ))}
    </div>
  )
}

function Vazio({
  comRecorte,
  aoLimpar,
  busca,
}: {
  comRecorte: boolean
  aoLimpar: () => void
  busca: string
}) {
  return (
    <div className="px-6 py-16 text-center text-muted-foreground">
      <strong className="mb-1 block text-base font-[650] text-foreground">
        Nenhuma regra aqui
      </strong>
      {comRecorte ? (
        <>
          <p>Mude os filtros ou limpe a busca para ver outras regras.</p>
          <button type="button" onClick={aoLimpar} className={`${BOTAO} mt-4`}>
            Limpar
          </button>
        </>
      ) : (
        <>
          <p>
            As regras da empresa ficam aqui e entram no que a IA lê antes de
            sugerir a resposta.
          </p>
          <Link
            to={enderecoDoArtigo("novo", busca)}
            className={`${BOTAO_PRINCIPAL} mt-4`}
          >
            <Plus aria-hidden="true" className="size-4" />
            Nova regra
          </Link>
        </>
      )}
    </div>
  )
}

function Falha({ aoTentar }: { aoTentar: () => void }) {
  return (
    <div role="alert" className="px-6 py-16 text-center text-muted-foreground">
      <strong className="mb-1 block text-base font-[650] text-foreground">
        Não foi possível carregar
      </strong>
      <p>{FALHA_NA_LISTA}</p>
      <button type="button" onClick={aoTentar} className={`${BOTAO} mt-4`}>
        Tentar novamente
      </button>
    </div>
  )
}

/** As categorias do filtro, mais o recorte das regras que não têm nenhuma. */
const CATEGORIAS_DO_FILTRO = [...CATEGORIAS, SEM_CATEGORIA] as const
const ROTULOS_DO_FILTRO = {
  ...ROTULOS_DE_CATEGORIA,
  [SEM_CATEGORIA]: `${QUALQUER_CATEGORIA} categoria`,
}

type Resultado = {
  /** Recorte e tentativa a que estes dados pertencem. */
  chave: string
  artigos: Artigo[] | null
  erro: boolean
}

/** Busca a lista do estado escolhido e guarda o que as ações devolvem.
 *
 * O nome começa com `use` porque o React exige esse prefixo para reconhecer um
 * hook, apesar do resto do código estar em português. Como no painel, o
 * carregamento é deduzido da chave guardada com os dados: enquanto o resultado
 * na mão for de outro recorte, a tela está carregando.
 *
 * Só o estado vai à API, que é o único recorte que ela sabe fazer. Categoria e
 * busca ficam fora da chave: são aplicadas sobre a lista já carregada, e
 * incluí-las faria cada letra digitada refazer a consulta.
 */
export function useArtigos(estado: Estado | typeof TODOS) {
  const [resultado, setResultado] = useState<Resultado | null>(null)
  const [tentativa, setTentativa] = useState(0)

  const chave = `${tentativa}|${estado}`

  useEffect(() => {
    const controle = new AbortController()
    // A resposta de um recorte abandonado não pode chegar ao estado.
    let abandonado = false

    listarArtigos({ ...FILTROS_DA_BASE_PADRAO, estado }, controle.signal)
      .then((artigos) => {
        if (abandonado) return
        setResultado({ chave, artigos, erro: false })
      })
      .catch(() => {
        if (abandonado || controle.signal.aborted) return
        setResultado({ chave, artigos: null, erro: true })
      })

    return () => {
      abandonado = true
      controle.abort()
    }
  }, [chave, estado])

  const doRecorte = resultado?.chave === chave ? resultado : null

  return {
    artigos: doRecorte?.artigos ?? null,
    erro: doRecorte?.erro ?? false,
    carregando: doRecorte === null,
    /** Troca uma regra no lugar, depois de ativar ou desativar.
     *
     * A regra continua na lista mesmo quando deixa de casar com o filtro de
     * estado: quem acabou de desativar precisa ver o que aconteceu, e uma linha
     * que some no clique parece a regra apagada, que é justamente o que não
     * acontece aqui. */
    trocar: (artigo: Artigo) =>
      setResultado((anterior) =>
        anterior?.artigos
          ? {
              ...anterior,
              artigos: anterior.artigos.map((item) =>
                item.id === artigo.id ? artigo : item
              ),
            }
          : anterior
      ),
    /** Recomeça depois de uma falha: a tela volta ao esqueleto. */
    tentar: () => setTentativa((anterior) => anterior + 1),
  }
}

export function BaseDeConhecimento() {
  const [parametros, definirParametros] = useSearchParams()
  const filtros = filtrosDaBaseDaUrl(parametros)
  const busca = urlDaBase(filtros).toString()
  const { artigos, erro, carregando, trocar, tentar } = useArtigos(
    filtros.estado
  )
  // As contagens do menu são dos tickets, que esta tela não muda: basta
  // buscá-las uma vez.
  const contagens = useContagens(0)

  /** Qual regra espera confirmação para ser desativada e qual está em uma
   * chamada à API. */
  const [confirmando, setConfirmando] = useState<number | null>(null)
  const [ocupado, setOcupado] = useState<number | null>(null)
  const [falha, setFalha] = useState<string | null>(null)

  const visiveis = artigos === null ? null : filtrarArtigos(artigos, filtros)
  const ativas = (visiveis ?? []).filter((artigo) => artigo.ativo).length

  function mudar(mudanca: Partial<FiltrosDaBase>) {
    definirParametros(urlDaBase({ ...filtros, ...mudanca }), { replace: true })
  }

  function limpar() {
    definirParametros(urlDaBase(FILTROS_DA_BASE_PADRAO))
  }

  async function mudarAtivacao(artigo: Artigo, ativar: boolean) {
    setFalha(null)
    setOcupado(artigo.id)
    try {
      trocar(await (ativar ? ativarArtigo : desativarArtigo)(artigo.id))
      setConfirmando(null)
    } catch {
      setFalha(FALHA_NA_ACAO)
    } finally {
      setOcupado(null)
    }
  }

  function acoes(artigo: Artigo) {
    return {
      artigo,
      ocupado: ocupado === artigo.id,
      busca,
      aoDesativar: () => {
        setFalha(null)
        setConfirmando(artigo.id)
      },
      // Reativar não pergunta: devolve à busca uma regra já escrita, e desfazer
      // é um clique.
      aoAtivar: () => mudarAtivacao(artigo, true),
    }
  }

  function confirmacao(artigo: Artigo) {
    return {
      artigo,
      ocupado: ocupado === artigo.id,
      aoConfirmar: () => mudarAtivacao(artigo, false),
      aoCancelar: () => setConfirmando(null),
    }
  }

  // O menu precisa de um recorte de tickets para montar os links das visões, e
  // esta tela não tem um: vale o padrão, que é para onde "Abertos" leva.
  return (
    <Moldura filtros={FILTROS_PADRAO} contagens={contagens} secao="base">
      <div className="flex flex-wrap items-end gap-3 px-4 pt-5 pb-3.5 menu:px-6 menu:pt-[22px] menu:pb-4">
        {/* A base de 240px joga o botão para a linha de baixo no celular, onde
            o título ao lado dele ficaria espremido em duas linhas. */}
        <div className="min-w-0 flex-1 basis-60">
          <h1 className="flex items-center gap-2 text-[22px] leading-tight font-[650] tracking-[-0.02em]">
            <BookOpen aria-hidden="true" className="size-5 text-primary" />
            Base de conhecimento
          </h1>
          <p className="mt-1 text-muted-foreground">
            {erro
              ? SUBTITULO_DA_FALHA
              : visiveis === null
                ? "Carregando…"
                : `${visiveis.length} ${
                    visiveis.length === 1 ? "regra" : "regras"
                  }, ${ativas} ${ativas === 1 ? "ativa" : "ativas"}`}
          </p>
        </div>
        <Link to={enderecoDoArtigo("novo", busca)} className={BOTAO_PRINCIPAL}>
          <Plus aria-hidden="true" className="size-4" />
          Nova regra
        </Link>
      </div>

      <div className="flex flex-wrap items-center gap-2 px-4 pb-3.5 menu:px-6 menu:pb-4">
        <label className="flex h-9 w-full items-center gap-2 rounded-[9px] border border-border px-[11px] text-muted-foreground focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/50 menu:w-[270px]">
          <Search aria-hidden="true" className="size-4 flex-none" />
          <input
            type="search"
            value={filtros.q}
            onChange={(evento) => mudar({ q: evento.target.value })}
            placeholder="Buscar título ou texto"
            aria-label="Buscar"
            className="w-full border-0 bg-transparent text-foreground outline-none placeholder:text-muted-foreground"
          />
        </label>

        <Escolha
          rotulo="Categoria"
          valores={CATEGORIAS_DO_FILTRO}
          rotulos={ROTULOS_DO_FILTRO}
          valor={filtros.categoria}
          aoEscolher={(categoria) => mudar({ categoria })}
        />
        <Escolha
          rotulo="Estado"
          valores={ESTADOS}
          rotulos={ROTULOS_DE_ESTADO}
          valor={filtros.estado}
          aoEscolher={(estado) => mudar({ estado })}
        />

        {temRecorteDaBase(filtros) ? (
          <button
            type="button"
            onClick={limpar}
            className="h-9 rounded-[9px] px-2 font-medium text-muted-foreground outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            Limpar
          </button>
        ) : null}
      </div>

      {falha ? (
        <p
          role="alert"
          className="px-4 pb-3 text-[13px] text-destructive menu:px-6"
        >
          {falha}
        </p>
      ) : null}

      <div className="flex-1 border-t border-line menu:overflow-auto">
        {erro ? (
          <Falha aoTentar={tentar} />
        ) : carregando ? (
          <Carregando />
        ) : visiveis !== null && visiveis.length === 0 ? (
          <Vazio
            comRecorte={temRecorteDaBase(filtros)}
            aoLimpar={limpar}
            busca={busca}
          />
        ) : visiveis !== null ? (
          <>
            {/* No computador, a tabela inteira, com o cabeçalho fixo ao rolar. */}
            <table className="hidden w-full table-fixed border-separate border-spacing-0 menu:table">
              <colgroup>
                {COLUNAS.map((coluna) => (
                  <col key={coluna.rotulo} style={{ width: coluna.largura }} />
                ))}
              </colgroup>
              <thead>
                <tr>
                  {COLUNAS.map((coluna, posicao) => (
                    <th
                      key={coluna.rotulo}
                      className={`sticky top-0 z-10 h-9 border-b border-line bg-muted px-3 text-left text-xs font-medium text-muted-foreground ${
                        posicao === 0 ? "pl-6" : ""
                      } ${posicao === COLUNAS.length - 1 ? "pr-6" : ""}`}
                    >
                      {coluna.rotulo}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {visiveis.map((artigo) => (
                  <Fragment key={artigo.id}>
                    <tr>
                      <td className={`${CELULA} overflow-hidden pl-6`}>
                        <span className="flex min-w-0 items-center gap-2">
                          <Link
                            to={enderecoDoArtigo(artigo.id, busca)}
                            className="truncate rounded-sm font-[550] outline-none hover:underline hover:underline-offset-[3px] focus-visible:ring-3 focus-visible:ring-ring/50"
                          >
                            {artigo.titulo}
                          </Link>
                          <RegraInicial chave={artigo.chave} />
                        </span>
                      </td>
                      <td className={`${CELULA} truncate`}>
                        <TextoDaCategoria categoria={artigo.categoria} />
                      </td>
                      <td className={CELULA}>
                        <SeloDoEstado ativo={artigo.ativo} />
                      </td>
                      <td
                        className={`${CELULA} truncate text-muted-foreground tabular-nums`}
                      >
                        <Atualizada iso={artigo.atualizado_em} />
                      </td>
                      <td className={`${CELULA} pr-6`}>
                        <Acoes {...acoes(artigo)} />
                      </td>
                    </tr>
                    {confirmando === artigo.id ? (
                      <tr>
                        <td
                          colSpan={COLUNAS.length}
                          className="border-b border-line p-0"
                        >
                          <ConfirmarDesativacao {...confirmacao(artigo)} />
                        </td>
                      </tr>
                    ) : null}
                  </Fragment>
                ))}
              </tbody>
            </table>

            {/* No celular, cada regra vira um bloco. */}
            <div className="menu:hidden">
              {visiveis.map((artigo) => (
                <div key={artigo.id} className="border-b border-line">
                  <div className="px-4 py-3">
                    <span className="flex min-w-0 items-center gap-2">
                      <Link
                        to={enderecoDoArtigo(artigo.id, busca)}
                        className="truncate rounded-sm font-[550] outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
                      >
                        {artigo.titulo}
                      </Link>
                      <RegraInicial chave={artigo.chave} />
                    </span>
                    <span className="mt-1.5 flex flex-wrap items-center gap-2 text-[13px] text-muted-foreground">
                      <SeloDoEstado ativo={artigo.ativo} />
                      <TextoDaCategoria categoria={artigo.categoria} />
                      <span aria-hidden="true">·</span>
                      <Atualizada iso={artigo.atualizado_em} />
                    </span>
                    <span className="mt-2.5 block">
                      <Acoes {...acoes(artigo)} />
                    </span>
                  </div>
                  {confirmando === artigo.id ? (
                    <ConfirmarDesativacao {...confirmacao(artigo)} />
                  ) : null}
                </div>
              ))}
            </div>
          </>
        ) : null}
      </div>
    </Moldura>
  )
}
