/** Limites de tamanho dos campos do formulário.
 *
 * São os mesmos de `app/api/esquemas.py`, conferidos por
 * `tests/api/test_limites.py`. A tela avisa antes do envio e a API é quem
 * decide, então os dois lados precisam dos mesmos números.
 */

export const NOME_MAXIMO = 120
export const EMAIL_MAXIMO = 254
export const MENSAGEM_MAXIMA = 4000
