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
  sair as sairDaApi,
  type Sessao,
} from "@/api/sessao"
import { Marca } from "@/componentes/marca"

/** `desconhecida` é o estado de quem ainda não perguntou. Ele existe separado
 * de `ausente` porque os dois pedem telas opostas: um espera, o outro redireciona. */
export type EstadoDaSessao = "desconhecida" | "presente" | "ausente"

type ContextoDaSessao = {
  estado: EstadoDaSessao
  /** O nome de quem está na sessão, ou `null` quando não há nenhuma. */
  usuario: string | null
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

    buscarSessao()
      .then((sessao) => {
        setUsuario(sessao.usuario)
        setEstado("presente")
      })
      .catch(() => {
        setUsuario(null)
        setEstado("ausente")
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
    try {
      await sairDaApi()
    } catch {
      // A tela volta à entrada mesmo se o DELETE falhar, e a falha morre aqui.
      // O cookie é HttpOnly, então não há como apagá-lo daqui: insistir no
      // painel deixaria dentro dele justamente quem pediu para sair, e a
      // entrada é inofensiva — quem ainda tiver sessão válida volta com um
      // login.
    }

    setUsuario(null)
    setEstado("ausente")
  }, [])

  const valor = useMemo<ContextoDaSessao>(
    () => ({ estado, usuario, verificar, entrou, sair }),
    [estado, usuario, verificar, entrou, sair]
  )

  return (
    <Contexto.Provider value={valor}>
      {children ?? <Outlet />}
    </Contexto.Provider>
  )
}

/** A espera da conferência. Discreta de propósito: a resposta chega em um
 * piscar, e um esqueleto do painel inteiro apareceria só para sumir. O aviso
 * sai para o leitor de tela, que não vê o piscar. */
function Conferindo() {
  return (
    <div className="grid min-h-dvh grid-rows-[auto_1fr] bg-background">
      <div className="p-4 menu:p-6">
        <Marca />
      </div>
      <div
        aria-busy="true"
        aria-live="polite"
        className="grid place-items-center px-5 pb-16"
      >
        <span className="sr-only">Conferindo a sessão.</span>
      </div>
    </div>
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
