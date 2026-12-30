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
  useState,
  type ReactNode,
} from "react"

import { buscarAmbiente } from "@/api/ambiente"

const Contexto = createContext(false)

/** Se esta tela está rodando contra o servidor da demonstração. */
export function useDemonstracao(): boolean {
  return useContext(Contexto)
}

export const AVISO_DA_DEMONSTRACAO =
  "Demonstração com dados fictícios. Nada é gravado: o servidor recusa toda alteração."

/** O motivo que acompanha cada botão desligado, para leitor de tela também. */
export const MOTIVO_DO_BOTAO = "Desligado na demonstração: nada é gravado."

export function ProvedorDaDemonstracao({ children }: { children: ReactNode }) {
  const [demonstracao, setDemonstracao] = useState(false)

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
      })

    return () => {
      abandonado = true
      controle.abort()
    }
  }, [])

  return <Contexto.Provider value={demonstracao}>{children}</Contexto.Provider>
}

/** A faixa no topo, em toda tela, inclusive nas abertas. */
export function FaixaDaDemonstracao() {
  if (!useDemonstracao()) return null

  return (
    <div
      role="status"
      data-testid="faixa-da-demonstracao"
      className="sticky top-0 z-50 border-b border-amber-300 bg-amber-100 px-4 py-2 text-center text-[13px] leading-snug font-[550] text-amber-950 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100"
    >
      {AVISO_DA_DEMONSTRACAO}
    </div>
  )
}
