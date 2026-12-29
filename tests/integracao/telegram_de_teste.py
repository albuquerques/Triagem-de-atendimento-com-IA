"""Ponto de entrada do processo do Telegram usado só pelos testes de ponta a ponta.

Repete o arranjo de `app/iniciar_telegram.py` e troca uma única coisa: o endereço
da API do bot, que passa a ser o servidor local do teste. Nada em `app/` muda, e
o ciclo, a entrada e a fila de envio exercitados são os de produção.

`T19_TELEGRAM_URL` traz o endereço do servidor falso. O token é fictício e serve
só para compor o caminho, como na API de verdade.
"""

import logging
from os import environ
from signal import SIGINT, SIGTERM, signal

from sqlalchemy.orm import sessionmaker

from app.db.conexao import criar_engine
from app.iniciar_telegram import obter_trava
from app.telegram.ciclo import executar
from app.telegram.cliente import ClienteTelegram

TOKEN_FICTICIO = "T19-TOKEN-FICTICIO"


class ClienteLocal(ClienteTelegram):
    """O cliente de produção apontado para o servidor do teste."""

    def __init__(self, base: str, token: str) -> None:
        super().__init__(token)
        self._url = f"{base.rstrip('/')}/bot{token}/"


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    parar = False

    def solicitar_parada(_sinal, _frame):
        nonlocal parar
        parar = True

    signal(SIGINT, solicitar_parada)
    signal(SIGTERM, solicitar_parada)
    cliente = ClienteLocal(environ["T19_TELEGRAM_URL"], TOKEN_FICTICIO)
    banco = criar_engine()
    try:
        with banco.connect() as conexao:
            if not obter_trava(conexao):
                raise SystemExit("Já existe um processo do Telegram ativo neste banco.")
            executar(sessionmaker(banco), cliente, lambda: parar)
    finally:
        banco.dispose()


if __name__ == "__main__":
    main()
