/** O aviso de demonstração e o que ele desliga nas telas.
 *
 * A pergunta é feita uma vez, no provedor, e não em cada tela: são sete telas, e
 * uma que esquecesse de perguntar mostraria botões que o servidor vai recusar.
 *
 * **Quem recusa a escrita é a rota, não isto.** O servidor responde 403 a toda
 * `POST`, `PUT` e `DELETE` quando é a demonstração, inclusive no formulário
 * público. O que está aqui é cortesia com quem olha: sem o aviso, o visitante
 * clicaria em "Resolver" e veria um erro sem entender que o sistema está
 * inteiro — acharia que quebrou alguma coisa. Desligar o botão e dizer por quê
 * é mais honesto que deixar clicar para o servidor responder não.
 */

import {
  createContext,
  useContext,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type ReactNode,
} from "react"

import { buscarAmbiente } from "@/api/ambiente"

/** `null` é "ainda não perguntei". Ele existe separado de `false` por causa de
 * "/": lá a resposta decide entre duas telas, e tratar o desconhecido como
 * "não é demonstração" mostraria o formulário público por um instante antes de
 * trocar para o painel. Nos botões o desconhecido vale `false` mesmo, porque
 * ali o lado seguro é deixar clicar e o servidor recusar. */
type EstadoDaDemonstracao = boolean | null

const Contexto = createContext<EstadoDaDemonstracao>(null)

/** Se esta tela está rodando contra o servidor da demonstração. */
export function useDemonstracao(): boolean {
  return useContext(Contexto) === true
}

/** Se a resposta do servidor sobre o ambiente já chegou — por bem ou por mal.
 * Só quem escolhe entre telas precisa disto. */
export function useAmbienteRespondido(): boolean {
  return useContext(Contexto) !== null
}

/** Onde a faixa grava a própria altura, para as telas a descontarem de
 * `100dvh`. O valor padrão fica em `index.css`. */
export const VARIAVEL_DA_ALTURA = "--altura-da-faixa"

export const AVISO_DA_DEMONSTRACAO =
  "Demonstração com dados fictícios. Nada é gravado: o servidor recusa toda alteração."

/** O motivo que acompanha cada botão desligado, para leitor de tela também. */
export const MOTIVO_DO_BOTAO = "Desligado na demonstração: nada é gravado."

export function ProvedorDaDemonstracao({ children }: { children: ReactNode }) {
  const [demonstracao, setDemonstracao] = useState<EstadoDaDemonstracao>(null)

  useEffect(() => {
    const controle = new AbortController()
    let abandonado = false

    buscarAmbiente(controle.signal)
      .then((ambiente) => {
        if (!abandonado) setDemonstracao(ambiente.demonstracao)
      })
      .catch(() => {
        // Sem resposta, a tela segue como sistema normal. É o lado seguro: na
        // dúvida ela mostra os botões e deixa o servidor recusar, em vez de
        // desligar o painel de verdade por causa de uma chamada que falhou.
        // A falha também é resposta: sem isto, "/" ficaria esperando para
        // sempre em vez de mostrar o formulário público.
        if (!abandonado) setDemonstracao(false)
      })

    return () => {
      abandonado = true
      controle.abort()
    }
  }, [])

  return <Contexto.Provider value={demonstracao}>{children}</Contexto.Provider>
}

/** A faixa no topo, em toda tela, inclusive nas abertas.
 *
 * Ela mede a si mesma e grava a altura em uma variável do documento. Quem
 * precisa do número é o layout de cada tela, que não é filho dela: sem isso,
 * `100dvh` mais a faixa passa da janela, o painel fica mais alto que a tela e o
 * rodapé do menu sai da vista. Medida, e não escrita à mão, porque o aviso
 * ocupa uma linha em 1440 e duas em 390.
 */
export function FaixaDaDemonstracao() {
  const demonstracao = useDemonstracao()
  const faixa = useRef<HTMLDivElement>(null)

  // Antes da pintura: um quadro com a altura errada seria um salto visível.
  useLayoutEffect(() => {
    const raiz = document.documentElement
    const elemento = faixa.current
    if (!elemento) {
      raiz.style.removeProperty(VARIAVEL_DA_ALTURA)
      return
    }

    const medir = () =>
      raiz.style.setProperty(
        VARIAVEL_DA_ALTURA,
        `${elemento.getBoundingClientRect().height}px`
      )

    medir()
    // A altura muda com a largura da janela, e o texto reflui sem a faixa
    // deixar de existir: só um observador pega isso.
    const observador = new ResizeObserver(medir)
    observador.observe(elemento)

    return () => {
      observador.disconnect()
      raiz.style.removeProperty(VARIAVEL_DA_ALTURA)
    }
  }, [demonstracao])

  if (!demonstracao) return null

  return (
    <div
      ref={faixa}
      role="status"
      data-testid="faixa-da-demonstracao"
      className="sticky top-0 z-50 border-b border-amber-300 bg-amber-100 px-4 py-2 text-center text-[13px] leading-snug font-[550] text-amber-950 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100"
    >
      {AVISO_DA_DEMONSTRACAO}
    </div>
  )
}
