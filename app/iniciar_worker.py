"""Ponto de entrada do processo do worker."""

import logging
from os import getenv
from signal import SIGINT, SIGTERM, signal

from sqlalchemy.orm import sessionmaker

from app.config import Configuracao, ler_configuracao
from app.db.conexao import criar_engine
from app.ia.contrato import ClienteIA
from app.ia.falso import ClienteIAFalso
from app.worker.ciclo import executar_worker


def criar_cliente_ia(configuracao: Configuracao) -> ClienteIA:
    if configuracao.ia_cliente == "falso":
        return ClienteIAFalso()

    from app.ia.gemini import ClienteIAGemini

    return ClienteIAGemini(
        modelo=configuracao.ia_modelo, chave_api=getenv("GEMINI_API_KEY", "")
    )


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    configuracao = ler_configuracao()
    cliente = criar_cliente_ia(configuracao)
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
