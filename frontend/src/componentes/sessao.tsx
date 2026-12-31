/** A sessão do painel dentro das telas: quem está dentro, o portão das rotas
 * protegidas e o "Sair".
 *
 * São duas peças. O **provedor** fica na raiz do roteador e guarda o estado da
 * sessão; a **Protegida** é a rota de camada que envolve o painel inteiro e
 * decide, a cada entrada nele, entre mostrar a tela, esperar a conferência ou
 * mandar para a entrada.
 *
 * O provedor fica na raiz, e não só em volta do painel, porque o 401 pode
 * chegar de uma chamada que ninguém está esperando — a atualização automática
 * da lista ou do detalhe. O aviso vem do cliente da API, cai aqui e vira
 * estado; quem redireciona é a Protegida, e só ela. Assim o formulário público
 * fica fora disso: ele não é rota do painel, não consulta a sessão ao abrir e
 * não vai para a entrada por causa de 401 nenhum.
 *
 * Fora do provedor — nos testes que montam uma tela sozinha — o contexto cai no
 * padrão: sem usuário e com um "Sair" que não faz nada. É de propósito: o menu
 * é usado por cinco telas, e exigir o provedor de cada uma delas trocaria um
 * acoplamento por outro.
 *
 * Duas coisas aqui são sobre não mentir para quem está olhando. **Só o 401 é
 * falta de sessão**: a API fora do ar vira uma tela de erro com "Tentar
 * novamente", e não um passeio à entrada que pareceria logout. E **a saída só
 * vale quando o servidor confirma**: se o `DELETE` falhar, o menu diz que não
 * foi possível sair, porque a sessão continua valendo e um recarregar voltaria
 * ao painel.
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react"
import { Navigate, Outlet, useLocation } from "react-router"

import { observarPerdaDeSessao } from "@/api/cliente"
import {
  ENDERECO_DA_ENTRADA,
  buscarSessao,
  ehFaltaDeSessao,
  sair as sairDaApi,
  type Sessao,
} from "@/api/sessao"
import { Marca } from "@/componentes/marca"

/** `desconhecida` é o estado de quem ainda não perguntou. Ele existe separado
 * de `ausente` porque os dois pedem telas opostas: um espera, o outro
 * redireciona. `falhou` é o terceiro caso, e não se confunde com `ausente`: a
 * API não respondeu, então ninguém sabe se há sessão — mandar para a entrada
 * seria afirmar que não há. */
export type EstadoDaSessao = "desconhecida" | "presente" | "ausente" | "falhou"

type ContextoDaSessao = {
  estado: EstadoDaSessao
  /** O nome de quem está na sessão, ou `null` quando não há nenhuma. */
  usuario: string | null
  /** A saída em andamento: o `DELETE` foi pedido e não voltou. */
  saindo: boolean
  /** O `DELETE` falhou e a sessão continua valendo no servidor. */
  falhaAoSair: boolean
  /** Pergunta à API quem está na sessão, uma vez. */
  verificar: () => void
  /** Guarda a sessão que a tela de entrada acabou de criar. */
  entrou: (sessao: Sessao) => void
  /** Apaga a linha no servidor e devolve a tela à entrada. */
  sair: () => Promise<void>
}

const PADRAO: ContextoDaSessao = {
  estado: "desconhecida",
  usuario: null,
  saindo: false,
  falhaAoSair: false,
  verificar: () => {},
  entrou: () => {},
  sair: async () => {},
}

const Contexto = createContext<ContextoDaSessao>(PADRAO)

export function useSessao(): ContextoDaSessao {
  return useContext(Contexto)
}

export function ProvedorDeSessao({ children }: { children?: ReactNode }) {
  const [estado, setEstado] = useState<EstadoDaSessao>("desconhecida")
  const [usuario, setUsuario] = useState<string | null>(null)
  const [saindo, setSaindo] = useState(false)
  const [falhaAoSair, setFalhaAoSair] = useState(false)
  const perguntando = useRef(false)

  // Qualquer 401 de qualquer rota do painel chega aqui, venha de uma tela ou da
  // atualização automática. Ele não navega sozinho: só muda o estado, e a
  // Protegida é quem leva à entrada, se a tela aberta for do painel.
  useEffect(() => {
    observarPerdaDeSessao(() => {
      setEstado("ausente")
      setUsuario(null)
    })

    return () => observarPerdaDeSessao(null)
  }, [])

  const verificar = useCallback(() => {
    // Uma pergunta por vez: no modo estrito do React o efeito roda duas vezes, e
    // sem esta trava a tela pediria a sessão em dobro a cada abertura.
    if (perguntando.current) return
    perguntando.current = true

    // Tentar de novo volta à espera: sem isso, o botão de "Tentar novamente"
    // ficaria sem resposta nenhuma na tela enquanto a API não voltasse.
    setEstado("desconhecida")

    buscarSessao()
      .then((sessao) => {
        setUsuario(sessao.usuario)
        setEstado("presente")
      })
      .catch((erro: unknown) => {
        setUsuario(null)
        // Só o 401 é "não há sessão". Rede fora e 500 são a API indisponível, e
        // mandar para a entrada nesse caso pareceria logout: a pessoa
        // redigitaria a senha para o login cair na mesma falha.
        setEstado(ehFaltaDeSessao(erro) ? "ausente" : "falhou")
      })
      .finally(() => {
        perguntando.current = false
      })
  }, [])

  const entrou = useCallback((sessao: Sessao) => {
    setUsuario(sessao.usuario)
    setEstado("presente")
  }, [])

  const sair = useCallback(async () => {
    setSaindo(true)
    setFalhaAoSair(false)

    try {
      await sairDaApi()
    } catch (erro: unknown) {
      // Quem apaga a linha é o servidor, e o cookie é HttpOnly: se o DELETE não
      // chegou lá, a sessão continua valendo e um recarregar voltaria ao
      // painel. Limpar o estado aqui mostraria uma saída que não aconteceu, que
      // é a pior das duas: quem acha que saiu deixa o painel aberto.
      if (!ehFaltaDeSessao(erro)) {
        setFalhaAoSair(true)
        return
      }
      // O 401 é o contrário: a linha já não vale, não há o que apagar, e quem
      // pediu para sair está de fato fora.
    } finally {
      setSaindo(false)
    }

    setUsuario(null)
    setEstado("ausente")
  }, [])

  const valor = useMemo<ContextoDaSessao>(
    () => ({ estado, usuario, saindo, falhaAoSair, verificar, entrou, sair }),
    [estado, usuario, saindo, falhaAoSair, verificar, entrou, sair]
  )

  return (
    <Contexto.Provider value={valor}>
      {children ?? <Outlet />}
    </Contexto.Provider>
  )
}

/** A moldura das telas de antessala: a marca no topo e o fundo cinza, como na
 * entrada. É o painel ainda não desenhado, não uma tela de outro sistema.
 *
 * Exportada porque "/" também espera por uma resposta antes de saber qual tela
 * mostrar, e uma segunda casca cinza desenhada à parte acabaria divergindo
 * desta na primeira mudança do visual. */
export function Antessala({ children }: { children: ReactNode }) {
  return (
    <div className="grid altura-minima-da-tela grid-rows-[auto_1fr] bg-background">
      <div className="p-4 menu:p-6">
        <Marca />
      </div>
      {children}
    </div>
  )
}

/** A espera da conferência. Discreta de propósito: a resposta chega em um
 * piscar, e um esqueleto do painel inteiro apareceria só para sumir. O aviso
 * sai para o leitor de tela, que não vê o piscar. */
function Conferindo() {
  return (
    <Antessala>
      <div
        aria-busy="true"
        aria-live="polite"
        className="grid place-items-center px-5 pb-16"
      >
        <span className="sr-only">Conferindo a sessão.</span>
      </div>
    </Antessala>
  )
}

export const TITULO_DA_FALHA = "Não foi possível conferir a sessão"

export const FALHA_NA_CONFERENCIA =
  "A API não respondeu. A sua sessão pode continuar valendo, então não há senha a redigitar: tente de novo em instantes."

/** A API fora do ar na hora de conferir a sessão.
 *
 * Esta tela existe para **não** mandar ninguém à entrada por uma falha que não
 * é de sessão. Ela diz o que houve e oferece a mesma pergunta de novo, que é o
 * que resolve quando a API volta. Quem não tem sessão não chega aqui: aquele
 * caso é o 401, e o 401 vai para a entrada.
 */
function FalhaNaConferencia({ aoTentar }: { aoTentar: () => void }) {
  return (
    <Antessala>
      <main className="grid place-items-start justify-center px-4 pb-10 menu:place-items-center menu:pb-24">
        <div
          role="alert"
          className="w-full max-w-[400px] rounded-[16px] border border-border bg-card p-5 text-center text-muted-foreground shadow-[0_1px_2px_oklch(0.2_0.02_264/0.05),0_4px_16px_oklch(0.2_0.02_264/0.035)] menu:p-7"
        >
          <strong className="mb-1 block text-base font-[650] text-foreground">
            {TITULO_DA_FALHA}
          </strong>
          <p className="text-[13px] leading-relaxed">{FALHA_NA_CONFERENCIA}</p>
          <button
            type="button"
            onClick={aoTentar}
            className="mt-4 h-9 rounded-[9px] border border-border px-3 font-[550] text-foreground outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            Tentar novamente
          </button>
        </div>
      </main>
    </Antessala>
  )
}

/** O portão do painel. Envolve todas as rotas dele. */
export function Protegida() {
  const { estado, verificar } = useSessao()
  const local = useLocation()

  useEffect(() => {
    if (estado === "desconhecida") verificar()
  }, [estado, verificar])

  if (estado === "presente") return <Outlet />

  if (estado === "falhou") return <FalhaNaConferencia aoTentar={verificar} />

  if (estado === "ausente") {
    return (
      <Navigate
        to={ENDERECO_DA_ENTRADA}
        replace
        // Para a entrada devolver quem veio de um endereço específico ao mesmo
        // endereço, e não à lista. É dado do cliente, então a entrada confere
        // antes de usar.
        state={{ de: `${local.pathname}${local.search}` }}
      />
    )
  }

  return <Conferindo />
}
