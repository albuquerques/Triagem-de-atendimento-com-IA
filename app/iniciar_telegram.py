"""Processo exclusivo para receber e enviar mensagens do bot."""

import logging
from os import getenv
from signal import SIGINT, SIGTERM, signal

from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.db.conexao import criar_engine
from app.telegram.ciclo import executar
from app.telegram.cliente import ClienteTelegram

TRAVA_PROCESSO = 81721317


def obter_trava(conexao) -> bool:
    disponivel = conexao.scalar(
        text("SELECT pg_try_advisory_lock(:chave)"), {"chave": TRAVA_PROCESSO}
    )
    conexao.commit()
    return bool(disponivel)


def main() -> None:
    token = getenv("TELEGRAM_BOT_TOKEN", "")
    if not token.strip():
        raise SystemExit(
            "TELEGRAM_BOT_TOKEN não foi configurado. Configure o token no .env local."
        )
    logging.basicConfig(level=logging.INFO)
    parar = False

    def solicitar_parada(_sinal, _frame):
        nonlocal parar
        parar = True

    signal(SIGINT, solicitar_parada)
    signal(SIGTERM, solicitar_parada)
    banco = criar_engine()
    try:
        with banco.connect() as conexao:
            if not obter_trava(conexao):
                raise SystemExit("Já existe um processo do Telegram ativo neste banco.")
            executar(sessionmaker(banco), ClienteTelegram(token), lambda: parar)
    finally:
        banco.dispose()


if __name__ == "__main__":
    main()
