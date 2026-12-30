/** Indicadores: quanto tempo leva para resolver, de que assunto são os tickets
 * e com que frequência a equipe mudou o que a IA propôs.
 *
 * Mesma moldura do painel, com item próprio no menu, logo abaixo da base de
 * conhecimento: é leitura sobre a fila, não uma quarta fila.
 *
 * Os números vêm prontos da rota, no formato de `docs/INDICADORES.md`. A tela
 * não recalcula nem reordena nada: a ordem das categorias, o desempate e o
 * recorte de cada indicador são do contrato, e refazer a conta aqui seria criar
 * uma segunda definição para o mesmo número. Daqui são só duas coisas, que a
 * rota não faz de propósito: a leitura de "9 de 54", que precisa dos dois
 * números para saber o que dizer quando o total é zero, e a largura das barras.
 *
 * As barras são `div` com largura em porcentagem, sem biblioteca de gráficos:
 * são cinco linhas e três linhas, a contagem aparece escrita ao lado de cada
 * uma e nenhuma informação depende da cor nem do desenho.
 *
 * A tela não se atualiza sozinha. Um indicador de 30 dias não muda enquanto
 * alguém o lê, e recarregar sozinho só trocaria o número debaixo dos olhos de
 * quem está comparando.
 */

import { useEffect, useState } from "react"
import { ChartColumn } from "lucide-react"
import { useSearchParams } from "react-router"

import {
  PERIODOS,
  ROTULOS_DE_PERIODO,
  buscarIndicadores,
  cidadeDoFuso,
  formatarDuracao,
  intervaloDoPeriodo,
  periodoDaUrl,
  urlDoPeriodo,
  type Indicadores,
  type Periodo,
} from "@/api/indicadores"
import {
  FILTROS_PADRAO,
  ROTULOS_DE_CATEGORIA,
  ROTULOS_DE_PRIORIDADE,
  type Prioridade,
} from "@/api/painel"
import { Moldura, useContagens } from "@/componentes/moldura"
import { Skeleton } from "@/components/ui/skeleton"

const FALHA_NA_LEITURA =
  "Não foi possível carregar os indicadores agora. Verifique a conexão com a API."

/** Sem nada resolvido no período a mediana vem nula. Não é zero minuto: é
 * ausência de dado, e dizer "0 min" seria afirmar um atendimento instantâneo. */
export const SEM_MEDIANA = "Sem dado no período"

/** O que o número de corrigidos esconde quando não houve classificação da IA
 * nenhuma: 0 de 0 não é equipe que nunca corrige. */
export const SEM_BASE_DE_COMPARACAO =
  "Nenhum ticket foi classificado pela IA neste período, então não há base de comparação."

/** A ressalva do tempo. O histórico de resoluções não é gravado, e a tela não
 * pode prometer precisão que o dado não tem. */
export const RESSALVA_DA_REABERTURA =
  "Um ticket resolvido, reaberto e resolvido de novo conta uma vez só, da criação até a última resolução: o tempo em que ele ficou fechado entra na conta e aparece como um atendimento longo."

/** O rótulo é este, nunca "acerto" ou "erro da IA": um ticket sem correção pode
 * simplesmente não ter sido conferido por ninguém. */
const CORRIGIDOS = "Corrigidos pela equipe"

const BOTAO =
  "inline-flex h-9 items-center justify-center gap-[7px] rounded-[9px] border border-border bg-card px-[13px] font-[550] whitespace-nowrap outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50"

/** Os painéis de dentro do cartão branco. 12px fica entre os 16px do cartão que
 * os contém e os 9px dos botões, e mantém a hierarquia visível. */
const PAINEL = "rounded-[12px] border border-border p-4"
const TITULO_DO_PAINEL = "text-[13px] font-[550] text-muted-foreground"
const NUMERO = "mt-1.5 block text-[28px] leading-tight font-[650] tabular-nums"
const APOIO = "mt-1 text-[13px] text-muted-foreground"

/** A cor da barra de cada prioridade é a mesma do resto do sistema. A contagem
 * vai escrita ao lado, então a cor acompanha a informação, nunca a substitui. */
const COR_DA_PRIORIDADE: Record<Prioridade, string> = {
  alta: "bg-high",
  media: "bg-medium",
  baixa: "bg-muted-foreground",
}

function Botao({
  periodo,
  atual,
  aoEscolher,
}: {
  periodo: Periodo
  atual: boolean
  aoEscolher: () => void
}) {
  return (
    <button
      type="button"
      aria-pressed={atual}
      onClick={aoEscolher}
      className={`h-9 flex-1 rounded-[7px] px-3 font-[550] whitespace-nowrap outline-none focus-visible:ring-3 focus-visible:ring-ring/50 menu:flex-none ${
        atual
          ? "bg-card text-primary-strong shadow-[0_1px_2px_oklch(0.2_0.02_264/0.08)]"
          : "text-muted-foreground hover:text-foreground"
      }`}
    >
      {ROTULOS_DE_PERIODO[periodo]}
    </button>
  )
}

function SeletorDePeriodo({
  periodo,
  aoEscolher,
}: {
  periodo: Periodo
  aoEscolher: (periodo: Periodo) => void
}) {
  return (
    <div
      role="group"
      aria-label="Período"
      className="flex w-full gap-1 rounded-[9px] border border-border bg-muted p-1 menu:w-auto"
    >
      {PERIODOS.map((valor) => (
        <Botao
          key={valor}
          periodo={valor}
          atual={valor === periodo}
          aoEscolher={() => aoEscolher(valor)}
        />
      ))}
    </div>
  )
}

/** Uma linha de barra: o rótulo e a contagem escritos, e a barra abaixo.
 *
 * A barra é proporcional à maior contagem do grupo, não ao total: com um
 * assunto dominando o período, comparar as outras categorias entre si continua
 * possível. Ela é decorativa para o leitor de tela, porque o número já está
 * escrito na linha.
 */
function Barra({
  rotulo,
  tickets,
  maior,
  cor,
}: {
  rotulo: string
  tickets: number
  maior: number
  cor: string
}) {
  const largura = maior > 0 ? (tickets / maior) * 100 : 0

  return (
    <li>
      <span className="flex items-baseline justify-between gap-3 text-[13px]">
        <span className="min-w-0 truncate">{rotulo}</span>
        <span className="flex-none font-[550] tabular-nums">{tickets}</span>
      </span>
      <span
        aria-hidden="true"
        className="mt-1.5 block h-2 overflow-hidden rounded-full bg-muted"
      >
        <span
          className={`block h-full rounded-full ${cor}`}
          style={{ width: `${largura}%` }}
        />
      </span>
    </li>
  )
}

function PainelDeBarras({
  titulo,
  children,
}: {
  titulo: string
  children: React.ReactNode
}) {
  return (
    <section className={PAINEL}>
      <h2 className={TITULO_DO_PAINEL}>{titulo}</h2>
      <ul className="mt-3 grid gap-2.5">{children}</ul>
    </section>
  )
}

function Carregando() {
  return (
    <div
      aria-busy="true"
      aria-live="polite"
      className="grid gap-3"
      data-testid="esqueleto-dos-indicadores"
    >
      <span className="sr-only">Carregando os indicadores.</span>
      <div className="grid gap-3 menu:grid-cols-3">
        {Array.from({ length: 3 }, (_, posicao) => (
          <Skeleton
            key={posicao}
            className="h-[136px] w-full rounded-[12px] motion-reduce:animate-none"
          />
        ))}
      </div>
      <div className="grid gap-3 menu:grid-cols-2">
        {Array.from({ length: 2 }, (_, posicao) => (
          <Skeleton
            key={posicao}
            className="h-[200px] w-full rounded-[12px] motion-reduce:animate-none"
          />
        ))}
      </div>
    </div>
  )
}

/** O período sem ticket nenhum. Não é falha: a rota respondeu, e a resposta é
 * que não houve atendimento. Por isso nada de `role="alert"` nem de "tentar
 * novamente" aqui, que são a linguagem do erro. */
function Vazio({ periodo }: { periodo: Periodo }) {
  return (
    <div className="px-6 py-16 text-center text-muted-foreground">
      <strong className="mb-1 block text-base font-[650] text-foreground">
        Nenhum ticket nos últimos {periodo} dias
      </strong>
      <p>
        Não há o que medir neste período. Escolha um período maior para ver
        atendimentos mais antigos.
      </p>
    </div>
  )
}

function Falha({ aoTentar }: { aoTentar: () => void }) {
  return (
    <div role="alert" className="px-6 py-16 text-center text-muted-foreground">
      <strong className="mb-1 block text-base font-[650] text-foreground">
        Não foi possível carregar
      </strong>
      <p>{FALHA_NA_LEITURA}</p>
      <button type="button" onClick={aoTentar} className={`${BOTAO} mt-4`}>
        Tentar novamente
      </button>
    </div>
  )
}

function Numeros({ indicadores }: { indicadores: Indicadores }) {
  const { tempo_ate_resolver: tempo, corrigidos_pela_equipe: corrigidos } =
    indicadores
  const maiorCategoria = Math.max(
    ...indicadores.volume_por_categoria.map((linha) => linha.tickets)
  )
  const maiorPrioridade = Math.max(
    ...indicadores.volume_por_prioridade.map((linha) => linha.tickets)
  )

  return (
    <div className="grid gap-3">
      <div className="grid gap-3 menu:grid-cols-3">
        <section className={PAINEL}>
          <h2 className={TITULO_DO_PAINEL}>Tempo até resolver</h2>
          {tempo.mediana_segundos === null ? (
            <span className={`${NUMERO} text-[22px] text-muted-foreground`}>
              {SEM_MEDIANA}
            </span>
          ) : (
            <span className={NUMERO}>
              {formatarDuracao(tempo.mediana_segundos)}
            </span>
          )}
          <p className={APOIO}>
            Mediana de {tempo.tickets}{" "}
            {tempo.tickets === 1 ? "ticket resolvido" : "tickets resolvidos"} no
            período.
          </p>
          <p className="mt-2.5 text-xs text-muted-foreground">
            {RESSALVA_DA_REABERTURA}
          </p>
        </section>

        <section className={PAINEL}>
          <h2 className={TITULO_DO_PAINEL}>{CORRIGIDOS}</h2>
          <span className={NUMERO}>
            {corrigidos.tickets} de {corrigidos.classificados_pela_ia}
          </span>
          <p className={APOIO}>
            {corrigidos.classificados_pela_ia === 0
              ? SEM_BASE_DE_COMPARACAO
              : "Tickets classificados pela IA em que a equipe mudou a categoria ou a prioridade."}
          </p>
        </section>

        <section className={PAINEL}>
          {/* Sem o "ainda": o grupo inclui os tickets que a IA não deu
              conta e a equipe já classificou à mão, que não estão esperando
              classificação nenhuma. */}
          <h2 className={TITULO_DO_PAINEL}>Sem classificação da IA</h2>
          <dl className="mt-1.5 grid gap-2.5">
            <div className="flex items-baseline justify-between gap-3">
              <dt className="text-[13px]">Pendentes</dt>
              <dd className="text-[22px] leading-none font-[650] tabular-nums">
                {indicadores.pendentes}
              </dd>
            </div>
            <div className="flex items-baseline justify-between gap-3">
              <dt className="text-[13px]">Não classificados pela IA</dt>
              <dd className="text-[22px] leading-none font-[650] tabular-nums">
                {indicadores.nao_classificados_pela_ia}
              </dd>
            </div>
          </dl>
          <p className={APOIO}>
            Pendentes ainda estão na fila. Não classificados são os que a IA não
            deu conta, tenham sido classificados à mão depois ou não.
          </p>
        </section>
      </div>

      <div className="grid gap-3 menu:grid-cols-2">
        <PainelDeBarras titulo="Volume por categoria">
          {indicadores.volume_por_categoria.map((linha) => (
            <Barra
              key={linha.categoria}
              rotulo={ROTULOS_DE_CATEGORIA[linha.categoria]}
              tickets={linha.tickets}
              maior={maiorCategoria}
              cor="bg-primary"
            />
          ))}
        </PainelDeBarras>

        <PainelDeBarras titulo="Volume por prioridade">
          {indicadores.volume_por_prioridade.map((linha) => (
            <Barra
              key={linha.prioridade}
              rotulo={ROTULOS_DE_PRIORIDADE[linha.prioridade]}
              tickets={linha.tickets}
              maior={maiorPrioridade}
              cor={COR_DA_PRIORIDADE[linha.prioridade]}
            />
          ))}
        </PainelDeBarras>
      </div>
    </div>
  )
}

type Resultado = {
  /** Período e tentativa a que estes dados pertencem. */
  chave: string
  indicadores: Indicadores | null
  erro: boolean
}

/** Busca os indicadores do período escolhido.
 *
 * O nome começa com `use` porque o React exige esse prefixo para reconhecer um
 * hook, apesar do resto do código estar em português. Como no painel e na base,
 * o carregamento é deduzido da chave guardada com os dados: enquanto o
 * resultado na mão for de outro período, a tela está carregando.
 */
export function useIndicadores(periodo: Periodo) {
  const [resultado, setResultado] = useState<Resultado | null>(null)
  const [tentativa, setTentativa] = useState(0)

  const chave = `${tentativa}|${periodo}`

  useEffect(() => {
    const controle = new AbortController()
    // A resposta de um período abandonado não pode chegar ao estado.
    let abandonado = false

    buscarIndicadores(periodo, controle.signal)
      .then((lidos) => {
        if (abandonado) return
        setResultado({ chave, indicadores: lidos, erro: false })
      })
      .catch(() => {
        if (abandonado || controle.signal.aborted) return
        setResultado({ chave, indicadores: null, erro: true })
      })

    return () => {
      abandonado = true
      controle.abort()
    }
  }, [chave, periodo])

  const doPeriodo = resultado?.chave === chave ? resultado : null

  return {
    indicadores: doPeriodo?.indicadores ?? null,
    erro: doPeriodo?.erro ?? false,
    carregando: doPeriodo === null,
    /** Recomeça depois de uma falha: a tela volta ao esqueleto. */
    tentar: () => setTentativa((anterior) => anterior + 1),
  }
}

export function PaginaDeIndicadores() {
  const [parametros, definirParametros] = useSearchParams()
  const periodo = periodoDaUrl(parametros)
  const { indicadores, erro, carregando, tentar } = useIndicadores(periodo)
  // As contagens do menu são dos tickets, que esta tela não muda: basta
  // buscá-las uma vez.
  const contagens = useContagens(0)

  /** Período sem nada a mostrar: nenhum ticket criado e nenhum resolvido. Os
   * dois recortes são diferentes — o volume olha a criação e o tempo olha a
   * resolução —, então um período pode ter mediana sem ter ticket novo, e isso
   * tem o que mostrar. */
  const vazio =
    indicadores !== null &&
    indicadores.tickets_no_periodo === 0 &&
    indicadores.tempo_ate_resolver.tickets === 0

  function escolherPeriodo(escolhido: Periodo) {
    definirParametros(urlDoPeriodo(escolhido))
  }

  function subtitulo() {
    if (erro) return "Não foi possível carregar os números."
    if (indicadores === null) return "Carregando…"

    const tickets = indicadores.tickets_no_periodo
    const contagem = `${tickets} ${tickets === 1 ? "ticket criado" : "tickets criados"}`
    // O fuso aparece escrito porque é ele que decide onde cada dia começa: sem
    // dizê-lo, o número de hoje não seria auditável. Vai pela cidade, e não
    // pelo identificador que a rota manda: quem atende não precisa do nome
    // técnico para saber de que horário se está falando.
    return `${contagem} ${intervaloDoPeriodo(indicadores)} · horário de ${cidadeDoFuso(indicadores.fuso)}`
  }

  // O menu precisa de um recorte de tickets para montar os links das visões, e
  // esta tela não tem um: vale o padrão, que é para onde "Abertos" leva.
  return (
    <Moldura filtros={FILTROS_PADRAO} contagens={contagens} secao="indicadores">
      <div className="flex flex-wrap items-end gap-3 px-4 pt-5 pb-3.5 menu:px-6 menu:pt-[22px] menu:pb-4">
        <div className="min-w-0 flex-1 basis-60">
          <h1 className="flex items-center gap-2 text-[22px] leading-tight font-[650] tracking-[-0.02em]">
            <ChartColumn aria-hidden="true" className="size-5 text-primary" />
            Indicadores
          </h1>
          <p className="mt-1 text-muted-foreground">{subtitulo()}</p>
        </div>
        <SeletorDePeriodo periodo={periodo} aoEscolher={escolherPeriodo} />
      </div>

      <div className="flex-1 border-t border-line px-4 py-5 menu:overflow-auto menu:px-6">
        {erro ? (
          <Falha aoTentar={tentar} />
        ) : carregando ? (
          <Carregando />
        ) : vazio ? (
          <Vazio periodo={periodo} />
        ) : indicadores !== null ? (
          <Numeros indicadores={indicadores} />
        ) : null}
      </div>
    </Moldura>
  )
}
