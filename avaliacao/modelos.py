"""Os modelos comparados e os limites que a execução precisa respeitar.

Só o limite do Gemini 3.8 Flash vem da tarefa: 20 chamadas por dia, que é o que
faz os 50 exemplos levarem três dias. Os outros dois têm padrões conservadores,
ajustáveis pela linha de comando enquanto a cota de cada um não é confirmada.
"""

from collections.abc import Callable
from dataclasses import dataclass
from os import environ

from app.ia.contrato import ClienteIA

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
    # minuto das camadas gratuitas.
    intervalo_segundos: float

    def com_limite(self, chamadas_por_dia: int) -> "ModeloAvaliado":
        return ModeloAvaliado(
            nome=self.nome,
            identificador=self.identificador,
            provedor=self.provedor,
            chamadas_por_dia=chamadas_por_dia,
            intervalo_segundos=self.intervalo_segundos,
        )


GEMINI_38_FLASH = ModeloAvaliado(
    nome="Gemini 3.8 Flash",
    identificador="gemini-3.8-flash",
    provedor="gemini",
    # Da T12: com 20 por dia, os 50 exemplos levam três dias.
    chamadas_por_dia=20,
    intervalo_segundos=4.0,
)
GEMINI_35_FLASH_LITE = ModeloAvaliado(
    nome="Gemini 3.5 Flash-Lite",
    identificador="gemini-3.5-flash-lite",
    provedor="gemini",
    chamadas_por_dia=LIMITE_PADRAO,
    intervalo_segundos=4.0,
)
GLM_53_FLASH = ModeloAvaliado(
    nome="GLM-5.3-Flash",
    identificador="z-ai/glm-5.3-flash",
    # API gratuita da NVIDIA, usada só para avaliação.
    provedor="nvidia",
    chamadas_por_dia=LIMITE_PADRAO,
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


def criar_cliente(modelo: ModeloAvaliado) -> ClienteIA:
    """Monta o cliente do modelo, importando o SDK só quando ele for usado.

    A importação preguiçosa deixa o restante do script, e os seus testes com o
    cliente falso, rodarem sem os pacotes dos provedores instalados.
    """
    if modelo.provedor == "gemini":
        from app.ia.gemini import ClienteIAGemini

        return ClienteIAGemini(
            modelo=modelo.identificador, chave_api=_chave("GEMINI_API_KEY", "Gemini")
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
