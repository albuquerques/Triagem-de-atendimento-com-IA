/** Iniciais do cliente, com uma cor calculada a partir do nome.
 *
 * Serve só para a pessoa reconhecer a linha de relance, então é decorativo: o
 * nome aparece escrito ao lado em toda tela onde o avatar entra, e o avatar
 * fica fora da árvore de acessibilidade.
 */

/** Matiz estável para o mesmo nome, entre 0 e 359.
 *
 * A conta é a da prévia: o `>>> 0` fecha cada passo em inteiro sem sinal de 32
 * bits, e o resto da divisão por 360 entra uma vez só, no fim. Aplicá-lo a cada
 * caractere daria outra cor para o mesmo nome.
 */
export function matizDoNome(nome: string): number {
  let acumulado = 7
  for (const caractere of nome) {
    acumulado = (acumulado * 31 + caractere.charCodeAt(0)) >>> 0
  }
  return acumulado % 360
}

/** Primeira letra do primeiro e do último nome, em maiúsculas.
 *
 * Com um nome só, fica uma letra. Nomes do meio ficam de fora para as iniciais
 * caberem no círculo, por mais comprido que o nome seja.
 */
export function iniciaisDoNome(nome: string): string {
  const partes = nome.trim().split(/\s+/).filter(Boolean)
  if (partes.length === 0) return ""

  const primeira = [...partes[0]][0]
  const ultima = partes.length > 1 ? [...partes[partes.length - 1]][0] : ""
  return `${primeira}${ultima}`.toUpperCase()
}

export function Avatar({
  nome,
  className = "size-[26px] text-[10.5px]",
}: {
  nome: string
  className?: string
}) {
  const matiz = matizDoNome(nome)

  return (
    <span
      aria-hidden="true"
      data-testid="avatar"
      className={`grid flex-none place-items-center rounded-full font-[650] ${className}`}
      style={{
        backgroundColor: `oklch(0.93 0.045 ${matiz})`,
        color: `oklch(0.42 0.11 ${matiz})`,
      }}
    >
      {iniciaisDoNome(nome)}
    </span>
  )
}
