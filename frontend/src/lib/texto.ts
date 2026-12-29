/** Normalização e contagem do texto que as telas enviam à API.
 *
 * Vale para o formulário público e para a classificação manual do detalhe: os
 * dois aparam o espaço das pontas antes de enviar e contam o texto do mesmo
 * jeito que a API, para o aviso de limite bater com a validação do servidor.
 */

/** Conta pontos de código, como o `len` do Python que a API usa. O `.length`
 * conta unidades UTF-16 e cobraria dois caracteres por emoji, bloqueando na
 * tela uma mensagem que a API aceita. */
export function contarCaracteres(texto: string): number {
  return [...texto].length
}

/** O envio manda o texto sem o espaço das extremidades, então a contagem e o
 * limite valem sobre o texto já normalizado. */
export function textoEnviado(valor: string): string {
  return valor.trim()
}

/** Forma de comparação das buscas feitas sobre a lista já carregada, no painel
 * e na base de conhecimento.
 *
 * Compara sem acento e sem caixa, porque quem digita "duplicidade" espera achar
 * "Duplicidade" e quem digita "Julia" espera achar "Júlia".
 */
export function normalizarBusca(texto: string): string {
  return texto
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase()
    .trim()
}
