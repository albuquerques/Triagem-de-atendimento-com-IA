"""Ponto de entrada do worker usado só pelos testes de ponta a ponta.

Repete o arranjo de `app/iniciar_worker.py` e troca apenas o cliente de IA por
um roteiro lido do ambiente. As respostas continuam vindo do cliente falso; o
roteiro acrescenta as pausas que o cliente falso não tem como oferecer e que os
testes usam para agir no meio de uma classificação, seja derrubando o processo,
seja gravando uma correção manual antes de a chamada retornar.

`T13_ROTEIRO` traz uma ação por chamada à IA, separadas por vírgula:

- `sucesso` — devolve a resposta padrão do cliente falso;
- `invalida` — levanta `RespostaInvalida`, como um JSON fora do formato;
- `indisponivel` — levanta `APIIndisponivel`, como a API de IA fora do ar;
- `travar` — fica na chamada até o teste encerrar o processo à força;
- `esperar` — fica na chamada até o teste criar o arquivo de `T13_LIBERAR`.

Esgotado o roteiro, as chamadas seguintes têm sucesso. Cada chamada é anotada em
`T13_CHAMADAS` assim que começa, para o teste saber que pode agir.

As regras da base de conhecimento que o worker entrega em cada chamada são
anotadas em `T23_ARTIGOS`, uma linha JSON por chamada. É por esse arquivo que os
testes da v1.2 conferem o que **chegou à IA**, e não apenas o que ficou gravado
depois: as duas coisas podem divergir, e a que o critério pede é a primeira.
"""

import json
import logging
from collections import deque
from collections.abc import Iterable, Sequence
from os import environ
from pathlib import Path
from signal import SIGINT, SIGTERM, signal
from time import monotonic, sleep

from sqlalchemy.orm import sessionmaker

from app.config import ler_configuracao
from app.conhecimento.busca import ArtigoEncontrado
from app.db.conexao import criar_engine
from app.ia.contrato import APIIndisponivel, ClassificacaoIA, RespostaInvalida
from app.ia.falso import RESPOSTA_PADRAO, ClienteIAFalso
from app.worker.ciclo import executar_worker

ACOES_COM_PAUSA = frozenset({"travar", "esperar"})
INTERVALO_DA_PAUSA_SEGUNDOS = 0.02
ESPERA_MAXIMA_PADRAO_SEGUNDOS = 30.0


def _resposta(acao: str) -> ClassificacaoIA | RespostaInvalida | APIIndisponivel:
    """Traduz a ação do roteiro para o que o cliente falso devolve na chamada."""
    match acao:
        case "invalida":
            return RespostaInvalida("Conteúdo fora do formato de classificação")
        case "indisponivel":
            return APIIndisponivel("API de IA fora do ar")
        case _:
            return RESPOSTA_PADRAO


class ClienteComRoteiro:
    """Cliente falso com roteiro e pausas.

    A resposta de cada chamada sai do `ClienteIAFalso`, na ordem do roteiro. A
    ação `travar` nunca chega a consumi-la, porque a pausa só termina quando o
    teste derruba o processo.
    """

    def __init__(
        self,
        roteiro: Iterable[str],
        *,
        chamadas: Path,
        liberar: Path,
        artigos: Path,
        espera_maxima: float,
    ) -> None:
        acoes = list(roteiro)
        self._acoes = deque(acoes)
        self._falso = ClienteIAFalso(_resposta(acao) for acao in acoes)
        self._chamadas = chamadas
        self._liberar = liberar
        self._artigos = artigos
        self._espera_maxima = espera_maxima

    def classificar(
        self,
        mensagem: str,
        *,
        timeout_segundos: float,
        artigos: Sequence[ArtigoEncontrado] = (),
    ) -> ClassificacaoIA:
        acao = self._acoes.popleft() if self._acoes else "sucesso"
        self._anotar(acao)
        self._anotar_artigos(mensagem, artigos)
        self._pausar(acao)
        return self._falso.classificar(
            mensagem, timeout_segundos=timeout_segundos, artigos=artigos
        )

    def _anotar(self, acao: str) -> None:
        """Registra o começo da chamada antes de qualquer pausa."""
        with self._chamadas.open("a", encoding="utf-8") as arquivo:
            arquivo.write(f"{acao}\n")

    def _anotar_artigos(
        self, mensagem: str, artigos: Sequence[ArtigoEncontrado]
    ) -> None:
        """Grava as regras desta chamada, inclusive quando não veio nenhuma.

        A lista vazia é anotada de propósito: ela é a diferença entre a mensagem
        que não casou com regra nenhuma e a chamada que nem chegou a acontecer.
        """
        linha = json.dumps(
            {
                "mensagem": mensagem,
                "artigos": [
                    {"id": artigo.id, "titulo": artigo.titulo} for artigo in artigos
                ],
            },
            ensure_ascii=False,
        )
        with self._artigos.open("a", encoding="utf-8") as arquivo:
            arquivo.write(f"{linha}\n")

    def _pausar(self, acao: str) -> None:
        if acao not in ACOES_COM_PAUSA:
            return

        limite = monotonic() + self._espera_maxima
        while monotonic() < limite:
            if acao == "esperar" and self._liberar.exists():
                return
            sleep(INTERVALO_DA_PAUSA_SEGUNDOS)

        raise TimeoutError(
            f"A pausa '{acao}' passou de {self._espera_maxima} s sem o teste agir."
        )


def criar_cliente() -> ClienteComRoteiro:
    roteiro = [acao for acao in environ.get("T13_ROTEIRO", "").split(",") if acao]
    return ClienteComRoteiro(
        roteiro,
        chamadas=Path(environ["T13_CHAMADAS"]),
        liberar=Path(environ["T13_LIBERAR"]),
        artigos=Path(environ["T23_ARTIGOS"]),
        espera_maxima=float(
            environ.get("T13_ESPERA_MAXIMA", ESPERA_MAXIMA_PADRAO_SEGUNDOS)
        ),
    )


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    configuracao = ler_configuracao()
    cliente = criar_cliente()
    parar = False

    def solicitar_encerramento(_sinal, _frame):
        nonlocal parar
        parar = True

    signal(SIGINT, solicitar_encerramento)
    signal(SIGTERM, solicitar_encerramento)
    banco = criar_engine()
    try:
        executar_worker(sessionmaker(banco), cliente, configuracao, lambda: parar)
    finally:
        banco.dispose()


if __name__ == "__main__":
    main()
