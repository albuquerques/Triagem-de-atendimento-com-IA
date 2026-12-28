/** Limites de tamanho dos campos enviados pelas telas.
 *
 * São os mesmos de `app/api/esquemas.py`, conferidos por
 * `tests/api/test_limites.py`. A tela avisa antes do envio e a API é quem
 * decide, então os dois lados precisam dos mesmos números.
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
