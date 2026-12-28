"""Long polling curto com confirmação somente após a transação de entrada."""

import logging
from collections.abc import Callable
from time import sleep

from sqlalchemy.orm import Session, sessionmaker

from app.telegram.entrada import BOAS_VINDAS, receber
from app.telegram.envio import enviar_proxima, recuperar_envios_interrompidos

logger = logging.getLogger(__name__)


def executar(
    sessoes: sessionmaker[Session], cliente, parar: Callable[[], bool]
) -> None:
    recuperar_envios_interrompidos(sessoes)
    offset = None
    while not parar():
        try:
            while enviar_proxima(sessoes, cliente):
                if parar():
                    return
            atualizacoes = cliente.atualizacoes(offset)
            for atualizacao in atualizacoes:
                mensagem = atualizacao.get("message")
                if isinstance(mensagem, dict):
                    chat = mensagem.get("chat") or {}
                    conteudo = mensagem.get("text")
                    comando = (
                        conteudo.strip().split(maxsplit=1)[0:1]
                        if isinstance(conteudo, str)
                        else []
                    )
                    if chat.get("type") == "private" and comando == ["/start"]:
                        cliente.enviar(chat["id"], BOAS_VINDAS)
                    else:
                        receber(sessoes, mensagem)
                # O próximo getUpdates com offset confirma este update. Para
                # mensagens válidas, só ocorre depois do commit de receber().
                offset = atualizacao["update_id"] + 1
        except Exception:  # noqa: BLE001 - nunca expor exceção que possa incluir o token
            # Exceções HTTP podem conter a URL com token; nunca renderize o erro.
            logger.error("Falha no ciclo do Telegram; nova tentativa em breve.")
            sleep(2)
