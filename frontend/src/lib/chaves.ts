/** Chave de envio da resposta: um UUID gerado na tela.
 *
 * A API usa a chave para reconhecer o mesmo envio: repeti-la devolve a mensagem
 * que já está gravada, em vez de mandar a resposta de novo. Por isso a chave
 * nasce aqui, com o texto, e não a cada clique.
 *
 * `crypto.randomUUID` existe nos navegadores com HTTPS ou em `localhost`, que é
 * onde o painel roda. A reserva cobre os casos em que ele não está disponível,
 * para um clique em Enviar nunca falhar por falta de chave.
 */

const BYTES_DO_UUID = 16

function sorteados(): Uint8Array {
  const bytes = new Uint8Array(BYTES_DO_UUID)
  const fonte = globalThis.crypto

  if (typeof fonte?.getRandomValues === "function") {
    fonte.getRandomValues(bytes)
    return bytes
  }
  for (let posicao = 0; posicao < bytes.length; posicao += 1) {
    bytes[posicao] = Math.floor(Math.random() * 256)
  }
  return bytes
}

/** Monta um UUID versão 4 a partir de bytes sorteados, como manda a RFC 9562:
 * os quatro bits altos do sétimo byte marcam a versão e os dois bits altos do
 * nono byte marcam a variante. */
function montarUuid(): string {
  const bytes = sorteados()
  bytes[6] = (bytes[6] & 0x0f) | 0x40
  bytes[8] = (bytes[8] & 0x3f) | 0x80

  const hex = [...bytes]
    .map((byte) => byte.toString(16).padStart(2, "0"))
    .join("")

  return [
    hex.slice(0, 8),
    hex.slice(8, 12),
    hex.slice(12, 16),
    hex.slice(16, 20),
    hex.slice(20),
  ].join("-")
}

export function novaChave(): string {
  const fonte = globalThis.crypto
  return typeof fonte?.randomUUID === "function"
    ? fonte.randomUUID()
    : montarUuid()
}
