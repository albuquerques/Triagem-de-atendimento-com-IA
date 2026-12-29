/** Detalhe do ticket: formatos da API, validação da classificação manual e as
 * ações de resolver e reabrir.
 *
 * A API é quem decide: a tela repete os limites e as mensagens só para avisar
 * antes da viagem até o servidor.
 */

import { pedirJson, type ErroDeCampo } from "@/api/cliente"
import { ASSUNTO_MAXIMO, RESPOSTA_MAXIMA, TEXTO_MAXIMO } from "@/api/limites"
import {
  type Canal,
  type Categoria,
  type Prioridade,
  type StatusTicket,
} from "@/api/painel"
import { contarCaracteres, textoEnviado } from "@/lib/texto"

export const ORIGENS = ["ia", "manual"] as const
export type Origem = (typeof ORIGENS)[number]

/** Frase que o guia visual pede para indicar quem classificou o ticket. */
export const ROTULOS_DE_ORIGEM: Record<Origem, string> = {
  ia: "Classificado pela IA",
  manual: "Classificado manualmente",
}

/** Uma regra da empresa que a classificação usou, no texto da época.
 *
 * `titulo` e `conteudo` são a cópia gravada junto da classificação, não a
 * redação de hoje: a resposta sugerida nasceu daquele texto, e mostrar o texto
 * atual ao lado de uma sugestão de antes contaria uma história falsa de por que
 * a IA respondeu aquilo. `artigo_id` liga a regra ao artigo atual, para a tela
 * levar quem atende até ele.
 */
export type RegraUsada = {
  artigo_id: number
  titulo: string
  conteudo: string
}

export type ClassificacaoVigente = {
  origem: Origem
  categoria: Categoria
  prioridade: Prioridade
  assunto: string
  /** Nulo quando a classificação não trouxe resposta: a tela diz que não há. */
  resposta_sugerida: string | null
  criado_em: string
  /** Vazia quando a classificação não usou regra da empresa, o que é o caso de
   * toda classificação manual e de toda anterior à base de conhecimento. */
  regras: RegraUsada[]
}

export const AUTORES = ["cliente", "atendente", "sistema"] as const
export type Autor = (typeof AUTORES)[number]

export const ESTADOS_DE_ENVIO = [
  "pendente",
  "enviando",
  "enviado",
  "falhou",
] as const
export type EstadoDeEnvio = (typeof ESTADOS_DE_ENVIO)[number]

/** "Na fila" no lugar de "Pendente": na conversa, pendente é a mensagem que o
 * processo do Telegram ainda não pegou, e o painel já usa Pendente para o
 * ticket que espera a triagem. */
export const ROTULOS_DE_ENVIO: Record<EstadoDeEnvio, string> = {
  pendente: "Na fila",
  enviando: "Enviando",
  enviado: "Enviado",
  falhou: "Falhou",
}

export type EnvioDaMensagem = {
  estado: EstadoDeEnvio
  tentativas: number
  /** Só vem preenchido quando a última tentativa falhou. */
  erro: string | null
}

export type MensagemDaConversa = {
  id: number
  autor: Autor
  texto: string
  criado_em: string
  /** Nulo no que chegou de fora: não há entrega para acompanhar. */
  envio: EnvioDaMensagem | null
}

export type TicketDetalhado = {
  id: number
  nome: string
  /** Nulo no Telegram, onde o cliente não informa endereço. */
  email: string | null
  mensagem: string
  canal: Canal
  status: StatusTicket
  criado_em: string
  resolvido_em: string | null
  classificacao: ClassificacaoVigente | null
  /** As falas em ordem. No formulário, só a mensagem que criou o ticket. */
  conversa: MensagemDaConversa[]
}

/** Trecho que o processo do Telegram escreve no erro quando a mensagem pode ter
 * saído antes da falha. Reenviar nesse caso pode repetir a resposta para o
 * cliente, então a tela pede confirmação em vez de reenviar direto.
 *
 * O texto vem da T17 e é procurado sem caixa, para o erro escrito com maiúscula
 * não fazer a confirmação sumir.
 */
export const ENTREGA_INCERTA = "pode ter sido entregue"

export function entregaIncerta(envio: EnvioDaMensagem | null): boolean {
  return (envio?.erro ?? "").toLowerCase().includes(ENTREGA_INCERTA)
}

/** O ticket aceita resposta pelo sistema? Só o Telegram aceita, e só enquanto
 * está aberto; é a mesma regra que a API aplica com 409. */
export function aceitaMensagem(ticket: TicketDetalhado): boolean {
  return ticket.canal === "telegram" && ticket.resolvido_em === null
}

/** O ticket tem endereço para o "Responder por e-mail"?
 *
 * No Telegram a resposta sai pelo próprio Telegram, então o botão de e-mail não
 * aparece mesmo quando há endereço: duas saídas para o mesmo atendimento, uma
 * delas fora do sistema, deixariam a conversa incompleta na tela.
 */
export function respondePorEmail(
  ticket: TicketDetalhado
): ticket is TicketDetalhado & { email: string } {
  return ticket.canal === "formulario" && ticket.email !== null
}

/** O que o formulário da coluna direita envia. A resposta é opcional. */
export type EnvioDeClassificacao = {
  categoria: Categoria
  prioridade: Prioridade
  assunto: string
  resposta_sugerida: string
}

export type CampoDaClassificacao = keyof EnvioDeClassificacao
export type ErrosDaClassificacao = Partial<Record<CampoDaClassificacao, string>>

export const LIMITES: Partial<Record<CampoDaClassificacao, number>> = {
  assunto: ASSUNTO_MAXIMO,
  resposta_sugerida: RESPOSTA_MAXIMA,
}

/** Mesmas mensagens da API, para o aviso não mudar de texto quando a validação
 * acontece no servidor. */
const ASSUNTO_PEDIDO = "Escreva o assunto do ticket."

export function limiteDoCampo(campo: CampoDaClassificacao): string {
  return `Use no máximo ${LIMITES[campo]} caracteres.`
}

export function validarClassificacao(
  envio: EnvioDeClassificacao
): ErrosDaClassificacao {
  const erros: ErrosDaClassificacao = {}
  const assunto = textoEnviado(envio.assunto)

  if (!assunto) erros.assunto = ASSUNTO_PEDIDO
  else if (contarCaracteres(assunto) > ASSUNTO_MAXIMO)
    erros.assunto = limiteDoCampo("assunto")

  // A resposta em branco vale como ausência de sugestão, então só o limite conta.
  if (contarCaracteres(textoEnviado(envio.resposta_sugerida)) > RESPOSTA_MAXIMA)
    erros.resposta_sugerida = limiteDoCampo("resposta_sugerida")

  return erros
}

const TEXTO_PEDIDO = "Escreva a resposta antes de enviar."

export const LIMITE_DO_TEXTO = `Use no máximo ${TEXTO_MAXIMO} caracteres.`

/** Confere a resposta antes da viagem até a API, com os mesmos limites dela.
 * Devolve nulo quando o texto pode ser enviado. */
export function validarMensagem(texto: string): string | null {
  const enviado = textoEnviado(texto)

  if (!enviado) return TEXTO_PEDIDO
  if (contarCaracteres(enviado) > TEXTO_MAXIMO) return LIMITE_DO_TEXTO
  return null
}

const CAMPOS: CampoDaClassificacao[] = [
  "categoria",
  "prioridade",
  "assunto",
  "resposta_sugerida",
]

function ehCampoDaClassificacao(campo: string): campo is CampoDaClassificacao {
  return (CAMPOS as string[]).includes(campo)
}

/** Separa o que a tela mostra abaixo de cada campo do que não tem campo na tela,
 * como um erro de corpo inválido, que vai para o aviso geral. */
export function separarErrosDaApi(erros: ErroDeCampo[]): {
  campos: ErrosDaClassificacao
  gerais: string[]
} {
  const campos: ErrosDaClassificacao = {}
  const gerais: string[] = []

  for (const { campo, mensagem } of erros) {
    if (ehCampoDaClassificacao(campo)) campos[campo] = mensagem
    else gerais.push(mensagem)
  }

  return { campos, gerais }
}

export async function buscarTicket(
  id: string,
  sinal?: AbortSignal
): Promise<TicketDetalhado> {
  return pedirJson<TicketDetalhado>(`/tickets/${encodeURIComponent(id)}`, {
    signal: sinal,
  })
}

export async function classificarTicket(
  id: string,
  envio: EnvioDeClassificacao
): Promise<TicketDetalhado> {
  const resposta = textoEnviado(envio.resposta_sugerida)

  return pedirJson<TicketDetalhado>(
    `/tickets/${encodeURIComponent(id)}/classificacao`,
    {
      method: "POST",
      body: JSON.stringify({
        categoria: envio.categoria,
        prioridade: envio.prioridade,
        assunto: textoEnviado(envio.assunto),
        // Sem texto, não há sugestão: a API grava nulo, não uma resposta vazia.
        resposta_sugerida: resposta || null,
      }),
    }
  )
}

/** Envia a resposta do atendente pelo Telegram.
 *
 * A API só grava a mensagem como pendente de envio; quem entrega é o processo do
 * Telegram. A chave é gerada na tela e identifica o envio: repeti-la devolve a
 * mensagem que já está gravada, com 200 no lugar de 201, de modo que um clique
 * repetido ou uma nova tentativa depois de uma queda de rede não vire duas
 * respostas para o cliente.
 */
export async function enviarMensagem(
  id: string,
  texto: string,
  chave: string
): Promise<MensagemDaConversa> {
  return pedirJson<MensagemDaConversa>(
    `/tickets/${encodeURIComponent(id)}/mensagens`,
    {
      method: "POST",
      body: JSON.stringify({ texto: textoEnviado(texto), chave }),
    }
  )
}

/** Devolve à fila uma mensagem cuja entrega falhou. */
export async function reenviarMensagem(
  id: string,
  mensagemId: number
): Promise<MensagemDaConversa> {
  return pedirJson<MensagemDaConversa>(
    `/tickets/${encodeURIComponent(id)}/mensagens/${mensagemId}/reenvio`,
    { method: "POST" }
  )
}

export async function resolverTicket(id: string): Promise<TicketDetalhado> {
  return pedirJson<TicketDetalhado>(
    `/tickets/${encodeURIComponent(id)}/resolucao`,
    { method: "POST" }
  )
}

export async function reabrirTicket(id: string): Promise<TicketDetalhado> {
  return pedirJson<TicketDetalhado>(
    `/tickets/${encodeURIComponent(id)}/resolucao`,
    { method: "DELETE" }
  )
}

/** Destinatário de um `mailto:`, conforme a RFC 6068 §2.
 *
 * O `@` separa a caixa do domínio e precisa continuar literal, então as duas
 * partes são codificadas em separado. Codificar o endereço inteiro o
 * transformaria em `nome%40exemplo.com`, que não é um `addr-spec`.
 *
 * O que sobra dentro de cada parte segue codificado: um `+` vira `%2B`, que a
 * RFC admite como `qchar` e evita que um cliente que leia o endereço como
 * formulário troque o sinal por espaço.
 */
function destinatario(email: string): string {
  const separador = email.lastIndexOf("@")
  if (separador < 0) return encodeURIComponent(email)

  const caixa = encodeURIComponent(email.slice(0, separador))
  const dominio = encodeURIComponent(email.slice(separador + 1))

  return `${caixa}@${dominio}`
}

/** Corpo de um `mailto:`, conforme a RFC 6068 §5: a quebra de linha vai como
 * CRLF. A API guarda a sugestão com `\n`, então a conversão acontece aqui, e um
 * texto que já venha com CRLF não ganha um retorno a mais. */
function corpo(texto: string): string {
  return encodeURIComponent(texto.replace(/\r\n|\r|\n/g, "\r\n"))
}

/** Cabeçalho de um `mailto:`, como o assunto.
 *
 * Pela RFC 6068 §5, só o corpo carrega quebra de linha; um cabeçalho é de uma
 * linha só. O assunto vem do que foi gravado e a API apara apenas as pontas,
 * então uma quebra no meio chegaria até aqui e viraria `%0D%0A` dentro do
 * cabeçalho. Reduzir a um espaço mantém o texto legível e o cabeçalho válido.
 */
function cabecalho(texto: string): string {
  return encodeURIComponent(texto.replace(/[\r\n]+/g, " ").trim())
}

/** Endereço `mailto:` para o botão "Responder por e-mail".
 *
 * Abre o programa de e-mail de quem está atendendo já com o destinatário, o
 * assunto e a sugestão no corpo. Nada é enviado pela tela: quem responde é
 * quem escreve, no próprio programa.
 *
 * [RFC 6068](https://www.rfc-editor.org/rfc/rfc6068)
 */
export function enderecoDeResposta(
  ticket: TicketDetalhado & { email: string },
  textoDaResposta?: string
): string {
  const assunto = ticket.classificacao
    ? `Atendimento ${ticket.id} — ${ticket.classificacao.assunto}`
    : `Atendimento ${ticket.id}`

  // O corpo vem da caixa de resposta, que começa na sugestão gravada e pode ter
  // sido editada. Sem caixa na tela, vale a sugestão como está no banco.
  const texto = textoDaResposta ?? ticket.classificacao?.resposta_sugerida ?? ""

  const parametros = [`subject=${cabecalho(assunto)}`, `body=${corpo(texto)}`]

  return `mailto:${destinatario(ticket.email)}?${parametros.join("&")}`
}
