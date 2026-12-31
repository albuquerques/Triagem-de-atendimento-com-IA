/** API falsa da sessão, no formato de `docs/LOGIN.md`.
 *
 * A rota de verdade é da T32 e vem depois desta tela, então os testes falam com
 * esta falsa — como a T27 fez com os indicadores. Ela não é um `fetch` que
 * devolve sempre a mesma coisa: guarda se há sessão, para que entrar, sair e o
 * 401 das rotas do painel se encadeiem como se encadeiam no servidor.
 *
 * O que ela copia do contrato, de propósito:
 *
 * - `GET /api/sessao` responde **401 quando não há sessão**, e não 200 vazio;
 * - **usuário inexistente e senha errada têm a mesma resposta**: o mesmo 401,
 *   o mesmo corpo. Um teste que distinguisse os dois casos estaria provando
 *   justamente o que o contrato proíbe;
 * - o 429 e o 503 vêm com `Retry-After`;
 * - o corpo do login **nunca traz o token**. Para provar que a tela não depende
 *   disso, a falsa manda um `token` de mentira junto — e o teste cobra que ele
 *   não apareça em lugar nenhum;
 * - `POST /api/tickets` responde **sem sessão**, porque o formulário é público;
 * - a conferência e a saída têm, cada uma, um desfecho de **falha que não é
 *   401** — 500 e rede fora. É com elas que o teste cobra que a tela não
 *   confunda "a API caiu" com "a sua sessão acabou".
 */

import { vi } from "vitest"

import type { Artigo } from "@/api/artigos"

import { INDICADORES_DO_CONTRATO } from "@/testes/indicadores-falsos"

export const USUARIO_FALSO = "ricardo"
export const SENHA_FALSA = "senha-ficticia-12"

/** O que o servidor falso faz com um `POST /api/sessao`. */
export type DesfechoDaEntrada =
  | { tipo: "aceita" }
  /** O 401 de usuário inexistente e o de senha errada, que são o mesmo. */
  | { tipo: "credencial" }
  | { tipo: "limite"; segundos?: number }
  | { tipo: "ocupado"; segundos?: number }
  /** O `fetch` falha: sem resposta nenhuma. */
  | { tipo: "rede" }
  /** A resposta nunca chega, para a tela ficar em "Entrando…". */
  | { tipo: "pendura" }

/** O que o servidor falso faz com um `GET /api/sessao`.
 *
 * `responde` é o contrato: 200 com sessão, 401 sem ela. Os outros dois são a
 * API fora do ar, que **não** é falta de sessão — é o caso que a tela precisa
 * distinguir do 401.
 */
export type DesfechoDaConferencia =
  | { tipo: "responde" }
  | { tipo: "erro" }
  /** O `fetch` falha: sem resposta nenhuma. */
  | { tipo: "rede" }

/** O que o servidor falso faz com um `DELETE /api/sessao`. */
export type DesfechoDaSaida =
  | { tipo: "aceita" }
  /** 401: a linha já não valia. Pelo contrato, isso é uma saída. */
  | { tipo: "sem-sessao" }
  | { tipo: "erro" }
  /** O `fetch` falha: sem resposta nenhuma. */
  | { tipo: "rede" }

export type ChamadaFalsa = { url: string; metodo: string; corpo: unknown }

export type ApiFalsa = {
  /** Toda chamada feita, na ordem. */
  chamadas: ChamadaFalsa[]
  /** As chamadas de uma rota, pelo começo do endereço. */
  chamadasDe: (inicio: string) => ChamadaFalsa[]
  /** Troca o desfecho do próximo login. */
  responderEntradaCom: (desfecho: DesfechoDaEntrada) => void
  /** Troca o desfecho da próxima conferência de sessão. */
  responderConferenciaCom: (desfecho: DesfechoDaConferencia) => void
  /** Troca o desfecho da próxima saída. */
  responderSaidaCom: (desfecho: DesfechoDaSaida) => void
  /** Apaga a sessão no servidor falso: as rotas do painel passam a dar 401. */
  expirarSessao: () => void
  /** Se o servidor falso tem sessão agora. */
  temSessao: () => boolean
}

export type OpcoesDaApiFalsa = {
  /** Começa com sessão válida. Padrão: sim. */
  comSessao?: boolean
  entrada?: DesfechoDaEntrada
  conferencia?: DesfechoDaConferencia
  saida?: DesfechoDaSaida
  usuario?: string
  /** Resposta das rotas do painel que o teste quiser mudar. Devolver
   * `undefined` deixa a falsa responder o padrão. */
  painel?: (url: string, metodo: string) => Response | undefined
  /** O que `GET /api/ambiente` responde. Padrão: não é demonstração. */
  demonstracao?: boolean
  /** A chamada do ambiente falha: a tela tem de seguir como sistema normal. */
  ambienteFalha?: boolean
}

const CONTAGENS = { abertos: 0, revisao_manual: 0, resolvidos: 0 }

/** Uma regra inteira, para `GET /api/artigos/{id}`.
 *
 * A lista vazia serve para quase toda rota do painel, mas não para esta: a tela
 * da regra lê título e conteúdo assim que a resposta chega, e um corpo sem eles
 * a derruba. Antes da v1.4 isso passava despercebido porque a tela se desenhava
 * antes de a resposta chegar; agora ela só aparece depois da sessão, e a
 * resposta ruim passou a alcançá-la.
 */
export const ARTIGO_FALSO: Artigo = {
  id: 4,
  chave: null,
  titulo: "Reembolso de compra duplicada",
  conteudo: "A cobrança repetida é estornada em até cinco dias úteis.",
  categoria: "financeiro",
  ativo: true,
  criado_em: "2026-12-01T12:00:00Z",
  atualizado_em: "2026-12-01T12:00:00Z",
}

/** O 401 de quem não tem sessão, com o `Cache-Control` que o contrato exige nas
 * rotas do painel. */
function semSessao(): Response {
  return Response.json(
    { detail: "Sessão ausente ou expirada." },
    { status: 401, headers: { "Cache-Control": "no-store" } }
  )
}

/** A API fora do ar. Não é falta de sessão: nada aqui diz que a sessão acabou,
 * e é por isso que a tela não pode tratar os dois do mesmo jeito. */
function falhaDoServidor(): Response {
  return Response.json({ detail: "Falha no servidor." }, { status: 500 })
}

/** A resposta de quem errou a senha e a de quem usou um nome que não existe.
 * São a mesma função porque são a mesma resposta. */
function credencialRecusada(): Response {
  return Response.json(
    { detail: "Usuário ou senha incorretos." },
    { status: 401 }
  )
}

export function servirApiFalsa(opcoes: OpcoesDaApiFalsa = {}): ApiFalsa {
  const usuario = opcoes.usuario ?? USUARIO_FALSO
  let comSessao = opcoes.comSessao ?? true
  let entrada: DesfechoDaEntrada = opcoes.entrada ?? { tipo: "aceita" }
  let conferencia: DesfechoDaConferencia = opcoes.conferencia ?? {
    tipo: "responde",
  }
  let saida: DesfechoDaSaida = opcoes.saida ?? { tipo: "aceita" }

  const chamadas: ChamadaFalsa[] = []

  async function responderSessao(metodo: string): Promise<Response> {
    if (metodo === "GET") {
      if (conferencia.tipo === "erro") return falhaDoServidor()
      if (conferencia.tipo === "rede") throw new TypeError("Failed to fetch")
      return comSessao ? Response.json({ usuario }) : semSessao()
    }

    if (metodo === "DELETE") {
      switch (saida.tipo) {
        case "aceita":
          comSessao = false
          return new Response(null, { status: 204 })
        // O 401 afirma que não há sessão, e o servidor falso passa a não ter
        // nenhuma: não havia o que apagar, e quem pediu para sair está fora.
        case "sem-sessao":
          comSessao = false
          return semSessao()
        // Nos dois casos de falha a sessão **continua valendo** no servidor
        // falso, de propósito: é isso que a tela não pode esconder.
        case "erro":
          return falhaDoServidor()
        case "rede":
          throw new TypeError("Failed to fetch")
      }
    }

    switch (entrada.tipo) {
      case "aceita":
        comSessao = true
        // O `token` vai junto só para o teste poder cobrar que a tela o ignora:
        // no servidor de verdade ele não existe no corpo.
        return Response.json({ usuario, token: "token-que-nao-deveria-vir" })
      case "credencial":
        return credencialRecusada()
      case "limite":
        return Response.json(
          { detail: "Muitas tentativas." },
          {
            status: 429,
            headers: { "Retry-After": String(entrada.segundos ?? 900) },
          }
        )
      case "ocupado":
        return Response.json(
          { detail: "Servidor ocupado." },
          {
            status: 503,
            headers: { "Retry-After": String(entrada.segundos ?? 3) },
          }
        )
      case "rede":
        throw new TypeError("Failed to fetch")
      case "pendura":
        return new Promise<Response>(() => {})
    }
  }

  function padraoDoPainel(url: string): Response {
    if (url.startsWith("/api/contagens")) return Response.json(CONTAGENS)
    // Os indicadores precisam do corpo inteiro: a tela formata as datas do
    // período, e uma lista vazia a derrubaria antes de o teste chegar ao que
    // interessa. A falsa dos indicadores é a mesma da T27.
    if (url.startsWith("/api/indicadores")) {
      return Response.json(INDICADORES_DO_CONTRATO)
    }
    // Uma regra pelo id, e não a lista: são rotas diferentes e corpos
    // diferentes.
    if (/^\/api\/artigos\/[^/?]+/.test(url)) return Response.json(ARTIGO_FALSO)
    return Response.json([])
  }

  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>(async (recebido, init) => {
      const url = String(recebido)
      const metodo = (init?.method ?? "GET").toUpperCase()
      const corpo =
        typeof init?.body === "string"
          ? (JSON.parse(init.body) as unknown)
          : null

      chamadas.push({ url, metodo, corpo })

      if (url === "/api/sessao") return responderSessao(metodo)

      // Aberta, como no servidor: a faixa da demonstração precisa aparecer
      // também no formulário público e na entrada, antes de haver sessão.
      if (url === "/api/ambiente") {
        if (opcoes.ambienteFalha) throw new TypeError("Failed to fetch")
        return Response.json({ demonstracao: opcoes.demonstracao ?? false })
      }

      // O formulário público: aberto, sem sessão, como tem de ficar.
      if (url === "/api/tickets" && metodo === "POST") {
        return Response.json({ id: 7 }, { status: 201 })
      }

      if (!comSessao) return semSessao()

      return opcoes.painel?.(url, metodo) ?? padraoDoPainel(url)
    })
  )

  return {
    chamadas,
    chamadasDe: (inicio) =>
      chamadas.filter((chamada) => chamada.url.startsWith(inicio)),
    responderEntradaCom: (desfecho) => {
      entrada = desfecho
    },
    responderConferenciaCom: (desfecho) => {
      conferencia = desfecho
    },
    responderSaidaCom: (desfecho) => {
      saida = desfecho
    },
    expirarSessao: () => {
      comSessao = false
    },
    temSessao: () => comSessao,
  }
}
