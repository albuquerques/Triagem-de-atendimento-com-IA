/** Portas por worktree, lidas do .env do backend.
 *
 * Só as chaves de porta são aproveitadas, para que nenhum segredo do backend
 * (como a chave da IA) chegue à configuração ou ao build do Vite.
 */

export const PORTA_FRONTEND_PADRAO = 5173
export const PORTA_API_PADRAO = 8000

export const CHAVES_DE_PORTA = ["FRONTEND_PORT", "API_PORT"] as const

export type ChaveDePorta = (typeof CHAVES_DE_PORTA)[number]
export type Portas = { frontend: number; api: number }

const LINHA = /^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$/

/** Aplica as mesmas regras do Compose: aspas delimitam o valor e `#` depois de
 * espaço começa um comentário. */
function valorDaLinha(bruto: string): string {
  const texto = bruto.trim()

  const entreAspas = /^(["'])([\s\S]*?)\1\s*(?:\s#.*)?$/.exec(texto)
  if (entreAspas) return entreAspas[2]

  return texto.split(/\s+#/, 1)[0].trim()
}

/** Lê do texto de um .env apenas as chaves de porta. */
export function lerPortasDoEnv(texto: string): Partial<Record<ChaveDePorta, string>> {
  const encontradas: Partial<Record<ChaveDePorta, string>> = {}

  for (const linha of texto.split("\n")) {
    const par = LINHA.exec(linha)
    if (!par) continue

    const chave = CHAVES_DE_PORTA.find((aceita) => aceita === par[1])
    if (chave) encontradas[chave] = valorDaLinha(par[2])
  }

  return encontradas
}

function numeroDaPorta(bruto: string | undefined, padrao: number): number {
  const texto = bruto?.trim()
  if (!texto || !/^\d+$/.test(texto)) return padrao

  const numero = Number(texto)
  return numero > 0 && numero <= 65535 ? numero : padrao
}

/** O ambiente do processo tem precedência sobre o .env. */
export function resolverPortas(
  ambiente: Record<string, string | undefined>,
  envDoBackend = ""
): Portas {
  const doArquivo = lerPortasDoEnv(envDoBackend)

  return {
    frontend: numeroDaPorta(
      ambiente.FRONTEND_PORT ?? doArquivo.FRONTEND_PORT,
      PORTA_FRONTEND_PADRAO
    ),
    api: numeroDaPorta(ambiente.API_PORT ?? doArquivo.API_PORT, PORTA_API_PADRAO),
  }
}
