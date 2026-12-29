/** "Baseada em": as regras da empresa que a classificação usou.
 *
 * Fica abaixo da caixa de resposta, porque é a procedência da sugestão que está
 * nela. Cada regra abre para mostrar o texto da época, que é a cópia gravada
 * junto da classificação: a sugestão nasceu daquela redação, e mostrar a de hoje
 * ao lado dela contaria uma história falsa de por que a IA respondeu aquilo.
 *
 * Por isso o aviso quando a regra mudou depois: sem ele, quem atende leria o
 * texto antigo achando que é o que vale agora. A comparação é com o artigo atual,
 * buscado aqui mesmo; sem resposta da API, o bloco só deixa de avisar, como as
 * contagens do menu.
 *
 * "Nenhuma regra da empresa foi usada" aparece só quando a classificação é da IA
 * e tem sugestão: é a frase que distingue a sugestão que saiu da base da que saiu
 * só da mensagem do cliente. Na classificação manual não há o que distinguir,
 * porque quem escreveu a sugestão foi uma pessoa.
 */

import {
  BookOpen,
  ChevronDown,
  ChevronRight,
  TriangleAlert,
} from "lucide-react"
import { useEffect, useId, useState } from "react"
import { Link } from "react-router"

import { buscarArtigo, type Artigo } from "@/api/artigos"
import type { ClassificacaoVigente, RegraUsada } from "@/api/detalhe"

export const SEM_REGRA = "Nenhuma regra da empresa foi usada"
export const REGRA_EDITADA = "Editada depois"
export const AVISO_DA_EDICAO =
  "Esta regra foi editada depois desta sugestão. O texto abaixo é o da época, que a IA leu."

/** O endereço da regra na base de conhecimento, para quem atende ir ver a
 * redação atual e, se for o caso, corrigi-la. */
function enderecoDaRegra(regra: RegraUsada): string {
  return `/painel/base/${regra.artigo_id}`
}

/** Busca o artigo atual de cada regra usada, para saber se o texto mudou.
 *
 * O nome começa com `use` porque o React exige esse prefixo para reconhecer um
 * hook, apesar do resto do código estar em português.
 *
 * A dependência é a lista de ids em texto, e não o vetor: o detalhe se atualiza
 * sozinho a cada dez segundos e devolve um vetor novo a cada vez, o que refaria
 * a busca sem necessidade. Um erro ou um artigo que não volta apenas ficam de
 * fora do mapa, e a regra segue sem aviso.
 */
function useArtigosDasRegras(regras: RegraUsada[]): Map<number, Artigo> {
  const [artigos, setArtigos] = useState<Map<number, Artigo>>(new Map())
  const ids = regras.map((regra) => regra.artigo_id).join(",")

  useEffect(() => {
    if (!ids) return

    const controle = new AbortController()
    let abandonado = false

    Promise.all(
      ids
        .split(",")
        .map((id) => buscarArtigo(id, controle.signal).catch(() => null))
    ).then((encontrados) => {
      if (abandonado) return
      setArtigos(
        new Map(
          encontrados
            .filter((artigo): artigo is Artigo => artigo !== null)
            .map((artigo) => [artigo.id, artigo])
        )
      )
    })

    return () => {
      abandonado = true
      controle.abort()
    }
  }, [ids])

  return artigos
}

/** A regra mudou depois desta sugestão?
 *
 * A conferência é pelo texto, e não pela data da edição: uma regra editada e
 * desfeita voltou a ser a mesma que a IA leu, e avisar nesse caso mandaria quem
 * atende conferir uma diferença que não existe. */
function mudouDepois(regra: RegraUsada, atual: Artigo | undefined): boolean {
  if (!atual) return false
  return atual.titulo !== regra.titulo || atual.conteudo !== regra.conteudo
}

function Regra({ regra, atual }: { regra: RegraUsada; atual?: Artigo }) {
  const [aberta, setAberta] = useState(false)
  const mudou = mudouDepois(regra, atual)
  const idDoTexto = useId()

  return (
    <li>
      <button
        type="button"
        aria-expanded={aberta}
        // Só aponta para o texto enquanto ele existe: `aria-controls` para um id
        // ausente é referência quebrada para o leitor de tela.
        aria-controls={aberta ? idDoTexto : undefined}
        onClick={() => setAberta((anterior) => !anterior)}
        className="flex w-full items-center gap-1.5 rounded-[7px] px-1 py-1 text-left outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        {aberta ? (
          <ChevronDown aria-hidden="true" className="size-3.5 flex-none" />
        ) : (
          <ChevronRight aria-hidden="true" className="size-3.5 flex-none" />
        )}
        <span className="min-w-0 flex-1 truncate font-[550]">
          {regra.titulo}
        </span>
        {/* O aviso aparece fechado também: quem só passa o olho precisa saber
            que o texto da regra não é mais o de hoje. O âmbar é o token
            `--medium`, o único tom de atenção do guia visual; o vermelho é de
            falha, e aqui nada falhou. */}
        {mudou ? (
          <span className="flex flex-none items-center gap-1 text-medium">
            <TriangleAlert aria-hidden="true" className="size-3.5" />
            {REGRA_EDITADA}
          </span>
        ) : null}
      </button>

      {aberta ? (
        <div id={idDoTexto} className="pt-1 pr-1 pb-2 pl-[22px]">
          {mudou ? (
            <p className="mb-1.5 flex gap-1.5 text-medium">
              <TriangleAlert
                aria-hidden="true"
                className="mt-0.5 size-3.5 flex-none"
              />
              {AVISO_DA_EDICAO}
            </p>
          ) : null}
          {/* A altura só é limitada no computador, onde a caixa de resposta
              fica presa ao pé de uma coluna que não rola; no celular a página
              inteira rola, e cortar o texto ali só esconderia a regra. */}
          <p className="leading-relaxed [overflow-wrap:anywhere] whitespace-pre-wrap text-muted-foreground menu:max-h-40 menu:overflow-auto">
            {regra.conteudo}
          </p>
          <Link
            to={enderecoDaRegra(regra)}
            className="mt-1.5 inline-block rounded-sm font-[550] text-primary-strong outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            Ver a regra na base
          </Link>
        </div>
      ) : null}
    </li>
  )
}

export function RegrasDaSugestao({
  classificacao,
}: {
  classificacao: ClassificacaoVigente | null
}) {
  const regras = classificacao?.regras ?? []
  const artigos = useArtigosDasRegras(regras)
  const idDoTitulo = useId()

  // Sem sugestão não há o que explicar: o bloco fala da procedência dela.
  if (!classificacao?.resposta_sugerida) return null

  if (regras.length === 0) {
    if (classificacao.origem !== "ia") return null

    return (
      <p className="mt-2.5 flex items-center gap-1.5 px-1 text-[13px] text-muted-foreground">
        <BookOpen aria-hidden="true" className="size-3.5 flex-none" />
        {SEM_REGRA}
      </p>
    )
  }

  return (
    <section aria-labelledby={idDoTitulo} className="mt-2.5 text-[13px]">
      <h2
        id={idDoTitulo}
        className="flex items-center gap-1.5 px-1 text-muted-foreground"
      >
        <BookOpen aria-hidden="true" className="size-3.5 flex-none" />
        Baseada em
      </h2>
      <ul className="mt-0.5">
        {regras.map((regra) => (
          <Regra
            key={regra.artigo_id}
            regra={regra}
            atual={artigos.get(regra.artigo_id)}
          />
        ))}
      </ul>
    </section>
  )
}
