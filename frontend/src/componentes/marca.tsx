/** Marca do Encaminha: o símbolo e o nome.
 *
 * O símbolo é um caminho que se divide em dois, como a prévia desenha: é a
 * triagem que o sistema faz. O mesmo desenho vale de favicon, em
 * `frontend/public/encaminha.svg`, e aparece ampliado no fundo do formulário
 * público.
 */

export const NOME_DO_SISTEMA = "Encaminha"

/** O traçado do símbolo, compartilhado pelo selo, pelo favicon e pelo desenho
 * grande da tela pública. */
export const TRACADO_DA_MARCA =
  "M3 12h6c4 0 4-6 8-6h3M9 12c4 0 4 6 8 6h3M17.5 3.5 20 6l-2.5 2.5M17.5 15.5 20 18l-2.5 2.5"

export function SimboloDaMarca({
  className = "",
  espessura = 2.3,
}: {
  className?: string
  /** O desenho grande do fundo usa traço fino; o do selo, cheio. */
  espessura?: number
}) {
  return (
    <svg
      viewBox="0 0 24 24"
      aria-hidden="true"
      fill="none"
      stroke="currentColor"
      strokeWidth={espessura}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
    >
      <path d={TRACADO_DA_MARCA} />
    </svg>
  )
}

/** Selo quadrado com o símbolo. Azul no painel, branco sobre o azul da tela
 * pública. */
export function SeloDaMarca({ invertido = false }: { invertido?: boolean }) {
  return (
    <span
      className={`grid size-8 flex-none place-items-center rounded-[9px] ${
        invertido
          ? "bg-card text-primary"
          : "bg-primary text-primary-foreground"
      }`}
    >
      <SimboloDaMarca className="size-5" />
    </span>
  )
}

/** Símbolo e nome lado a lado.
 *
 * `nomeOculto` esconde o nome só da vista, para a barra estreita do celular:
 * o leitor de tela continua lendo a marca inteira.
 */
export function Marca({
  invertido = false,
  nomeOculto = false,
}: {
  invertido?: boolean
  nomeOculto?: boolean
}) {
  return (
    <span className="flex items-center gap-2.5">
      <SeloDaMarca invertido={invertido} />
      <span
        className={`text-base font-[650] tracking-[-0.01em] ${
          nomeOculto ? "sr-only menu:not-sr-only" : ""
        }`}
      >
        {NOME_DO_SISTEMA}
      </span>
    </span>
  )
}
