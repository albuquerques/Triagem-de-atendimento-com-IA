/** API falsa dos indicadores, no formato do contrato.
 *
 * A rota de verdade é da T26 e corre em paralelo com esta tela, então os testes
 * falam com esta falsa: o exemplo é o de `docs/INDICADORES.md`, campo a campo,
 * inclusive a soma dos três grupos, que é parte do contrato.
 *
 * Fica fora dos arquivos de teste porque o teste das rotas também precisa dela:
 * uma falsa só, no formato combinado, é o que impede a tela de ser testada
 * contra um corpo que a rota nunca vai mandar.
 */

import type { Indicadores } from "@/api/indicadores"

/** O exemplo do contrato: 54 + 8 + 6 = 68 tickets no período. */
export const INDICADORES_DO_CONTRATO: Indicadores = {
  periodo_dias: 30,
  fuso: "America/Fortaleza",
  inicio: "2026-11-30T00:00:00-03:00",
  fim: "2026-12-30T00:00:00-03:00",
  tickets_no_periodo: 68,
  tempo_ate_resolver: { mediana_segundos: 7380, tickets: 48 },
  volume_por_categoria: [
    { categoria: "financeiro", tickets: 31 },
    { categoria: "acesso_conta", tickets: 12 },
    { categoria: "cancelamento", tickets: 7 },
    { categoria: "problema_tecnico", tickets: 4 },
    { categoria: "outros", tickets: 0 },
  ],
  volume_por_prioridade: [
    { prioridade: "alta", tickets: 18 },
    { prioridade: "media", tickets: 24 },
    { prioridade: "baixa", tickets: 12 },
  ],
  corrigidos_pela_equipe: { tickets: 9, classificados_pela_ia: 54 },
  pendentes: 8,
  nao_classificados_pela_ia: 6,
}

/** O período sem ticket nenhum, como o contrato manda a rota responder: 200,
 * mediana nula, listas completas em zero e contagens em zero. Não é falha. */
export const INDICADORES_VAZIOS: Indicadores = {
  ...INDICADORES_DO_CONTRATO,
  tickets_no_periodo: 0,
  tempo_ate_resolver: { mediana_segundos: null, tickets: 0 },
  volume_por_categoria: INDICADORES_DO_CONTRATO.volume_por_categoria.map(
    (linha) => ({ ...linha, tickets: 0 })
  ),
  volume_por_prioridade: INDICADORES_DO_CONTRATO.volume_por_prioridade.map(
    (linha) => ({ ...linha, tickets: 0 })
  ),
  corrigidos_pela_equipe: { tickets: 0, classificados_pela_ia: 0 },
  pendentes: 0,
  nao_classificados_pela_ia: 0,
}

export function indicadoresFalsos(
  mudancas: Partial<Indicadores> = {}
): Indicadores {
  return { ...INDICADORES_DO_CONTRATO, ...mudancas }
}
