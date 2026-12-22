"""Ponto de entrada do processo do worker."""

import logging
from signal import SIGINT, SIGTERM, signal

from sqlalchemy.orm import sessionmaker

from app.config import ler_configuracao
from app.db.conexao import criar_engine
from app.ia.falso import ClienteIAFalso
from app.worker.ciclo import executar_worker


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    configuracao = ler_configuracao()
    parar = False

    def solicitar_encerramento(_sinal, _frame):
        nonlocal parar
        parar = True

    signal(SIGINT, solicitar_encerramento)
    signal(SIGTERM, solicitar_encerramento)
    banco = criar_engine()
    try:
        executar_worker(
            sessionmaker(banco), ClienteIAFalso(), configuracao, lambda: parar
        )
    finally:
        banco.dispose()


if __name__ == "__main__":
    main()
