"""As telas repetem os limites da API para avisar antes do envio.

Vale para o formulário público, para a classificação manual do detalhe e para o
artigo da base de conhecimento. Os dois lados precisam dos mesmos números: um
limite só na tela deixaria passar envios que a API recusa, e um limite maior na
tela só mostraria o erro depois da viagem até o servidor.
"""

import re
from pathlib import Path

import pytest

from app.api.esquemas import LIMITES

LIMITES_DA_TELA = (
    Path(__file__).resolve().parents[2] / "frontend" / "src" / "api" / "limites.ts"
)
DECLARACAO = re.compile(
    r"^export const (?P<nome>[A-Z_]+) = (?P<valor>\d+)$", re.MULTILINE
)
NOMES = {
    "nome": "NOME_MAXIMO",
    "email": "EMAIL_MAXIMO",
    "mensagem": "MENSAGEM_MAXIMA",
    "assunto": "ASSUNTO_MAXIMO",
    "resposta_sugerida": "RESPOSTA_MAXIMA",
    "texto": "TEXTO_MAXIMO",
    "titulo": "TITULO_DE_ARTIGO_MAXIMO",
    "conteudo": "CONTEUDO_DE_ARTIGO_MAXIMO",
}


@pytest.fixture(scope="module")
def limites_da_tela() -> dict[str, int]:
    texto = LIMITES_DA_TELA.read_text(encoding="utf-8")
    return {
        achado["nome"]: int(achado["valor"]) for achado in DECLARACAO.finditer(texto)
    }


@pytest.mark.parametrize("campo", sorted(LIMITES))
def test_a_tela_usa_os_limites_da_api(limites_da_tela, campo):
    assert limites_da_tela.get(NOMES[campo]) == LIMITES[campo]
