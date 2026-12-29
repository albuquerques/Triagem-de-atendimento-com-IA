/** Limites de tamanho dos campos enviados pelas telas.
 *
 * São os mesmos de `app/api/esquemas.py`, conferidos por
 * `tests/api/test_limites.py`. A tela avisa antes do envio e a API é quem
 * decide, então os dois lados precisam dos mesmos números: um limite novo entra
 * aqui, no `LIMITES` da API e no mapa `NOMES` do teste de paridade.
 */

/** Formulário público. */
export const NOME_MAXIMO = 120
export const EMAIL_MAXIMO = 254
export const MENSAGEM_MAXIMA = 4000

/** Classificação manual no detalhe. */
export const ASSUNTO_MAXIMO = 120
export const RESPOSTA_MAXIMA = 4000

/** Mensagem da conversa. É o limite do próprio Telegram. */
export const TEXTO_MAXIMO = 4096

/** Artigo da base de conhecimento. O título cabe em uma linha da lista, e o
 * conteúdo é uma regra curta, que ainda precisa caber no prompt ao lado de
 * outras duas. */
export const TITULO_DE_ARTIGO_MAXIMO = 120
export const CONTEUDO_DE_ARTIGO_MAXIMO = 2000
