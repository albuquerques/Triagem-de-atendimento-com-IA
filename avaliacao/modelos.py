"""Os modelos comparados e os limites que a execução precisa respeitar.

Há dois limites por modelo. O do dia decide quantos exemplos cabem em uma
execução: só o do Gemini 3.8 Flash vem da tarefa, com 20 chamadas por dia, que é
o que faz os 50 exemplos levarem três dias; o dos outros é um padrão
conservador, ajustável por `--limite`. O intervalo entre inícios de chamada
segura a cota por minuto da camada gratuita, confirmada por Ricardo para os dois
Gemini e ainda desconhecida para o GLM.
"""

from collections.abc import Callable
from dataclasses import dataclass
from os import environ

from app.ia.contrato import ClienteIA
from app.ia.prompt import VERSAO_PROMPT

# Caber em uma execução só não é o objetivo: o padrão é conservador de
# propósito, para uma cota menor do que a esperada não virar uma enxurrada de
# falhas. `--limite` sobe o valor quando a cota do dia for conhecida.
LIMITE_PADRAO = 50


@dataclass(frozen=True)
class ModeloAvaliado:
    """Um modelo do comparativo, com o nome que aparece no relatório."""

    nome: str
    identificador: str
    provedor: str
    chamadas_por_dia: int
    # Espera entre os inícios de duas chamadas, para não estourar o limite por
    # minuto das camadas gratuitas. Em uma janela de 60 s cabem
    # `60 // intervalo_segundos + 1` chamadas, que é o que precisa caber na cota.
    intervalo_segundos: float
    # Cota por minuto da camada gratuita, quando confirmada. Nula enquanto não
    # se sabe qual é, e aí o intervalo é só um padrão conservador.
    chamadas_por_minuto: int | None = None

    def com_limite(self, chamadas_por_dia: int) -> "ModeloAvaliado":
        return ModeloAvaliado(
            nome=self.nome,
            identificador=self.identificador,
            provedor=self.provedor,
            chamadas_por_dia=chamadas_por_dia,
            intervalo_segundos=self.intervalo_segundos,
            chamadas_por_minuto=self.chamadas_por_minuto,
        )


GEMINI_38_FLASH = ModeloAvaliado(
    nome="Gemini 3.8 Flash",
    identificador="gemini-3.8-flash",
    provedor="gemini",
    # Da T12: com 20 por dia, os 50 exemplos levam três dias.
    chamadas_por_dia=20,
    # 13 s deixa cinco inícios em um minuto, a cota inteira. Com 12 s caberia um
    # sexto início na mesma janela.
    intervalo_segundos=13.0,
    chamadas_por_minuto=5,
)
GEMINI_35_FLASH_LITE = ModeloAvaliado(
    nome="Gemini 3.5 Flash-Lite",
    identificador="gemini-3.5-flash-lite",
    provedor="gemini",
    # A cota do dia é de 500, bem acima dos 50 exemplos; o padrão basta.
    chamadas_por_dia=LIMITE_PADRAO,
    intervalo_segundos=4.5,
    chamadas_por_minuto=15,
)
GLM_53_FLASH = ModeloAvaliado(
    nome="GLM-5.3-Flash",
    identificador="z-ai/glm-5.3-flash",
    # API gratuita da NVIDIA, usada só para avaliação.
    provedor="nvidia",
    chamadas_por_dia=LIMITE_PADRAO,
    # Sem cota confirmada, o intervalo fica conservador de propósito.
    intervalo_segundos=2.0,
)

MODELOS = (GEMINI_38_FLASH, GEMINI_35_FLASH_LITE, GLM_53_FLASH)
POR_IDENTIFICADOR = {modelo.identificador: modelo for modelo in MODELOS}

CriadorDeCliente = Callable[[ModeloAvaliado], ClienteIA]


class ProvedorIndisponivel(Exception):
    """Falta o que é preciso para falar com o provedor deste modelo."""


def _chave(variavel: str, provedor: str) -> str:
    """Lê a chave do ambiente na hora de chamar, e nunca de um arquivo.

    O valor não aparece em log nem em mensagem de erro: só se sabe se está
    preenchido.
    """
    chave = environ.get(variavel, "").strip()
    if not chave:
        raise ProvedorIndisponivel(
            f"Defina {variavel} no ambiente para avaliar os modelos de {provedor}."
        )
    return chave


def criar_cliente(
    modelo: ModeloAvaliado, versao_prompt: str = VERSAO_PROMPT
) -> ClienteIA:
    """Monta o cliente do modelo, importando o SDK só quando ele for usado.

    A importação preguiçosa deixa o restante do script, e os seus testes com o
    cliente falso, rodarem sem os pacotes dos provedores instalados.
    """
    if modelo.provedor == "gemini":
        from app.ia.gemini import ClienteIAGemini

        return ClienteIAGemini(
            modelo=modelo.identificador,
            chave_api=_chave("GEMINI_API_KEY", "Gemini"),
            versao_prompt=versao_prompt,
        )

    if modelo.provedor == "nvidia":
        try:
            from app.ia.glm import ClienteIAGlm
        except ImportError:
            # Sem o cliente, este modelo fica de fora da rodada e os outros dois
            # seguem normalmente, em vez de a execução inteira parar.
            raise ProvedorIndisponivel(
                "O cliente do GLM ainda não existe em app/ia/glm.py; "
                f"{modelo.nome} fica de fora enquanto isso."
            ) from None

        return ClienteIAGlm(
            modelo=modelo.identificador, chave_api=_chave("NVIDIA_API_KEY", "NVIDIA")
        )

    raise ProvedorIndisponivel(f"Provedor desconhecido: {modelo.provedor}.")
