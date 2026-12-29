"""Long polling curto com confirmação somente após a transação de entrada."""

import logging
from collections.abc import Callable
from time import sleep

from sqlalchemy.orm import Session, sessionmaker

from app.telegram.cliente import FalhaTelegram
from app.telegram.entrada import AVISO_DIRETO, BOAS_VINDAS, FORMATO_INVALIDO, receber
from app.telegram.envio import enviar_proxima, recuperar_envios_interrompidos

logger = logging.getLogger(__name__)


def _tipo_seguro(falha: Exception) -> str:
    tipo = type(falha).__name__
    if isinstance(falha, FalhaTelegram) and falha.codigo is not None:
        return f"{tipo} HTTP {falha.codigo}"
    return tipo


def _enviar_direto(cliente, chat_id: int, texto: str) -> None:
    try:
        cliente.enviar(chat_id, texto)
    except Exception as falha:  # noqa: BLE001 - aviso sem ticket é melhor esforço
        logger.error(
            "Falha ao enviar aviso direto do Telegram (%s).", _tipo_seguro(falha)
        )


def executar(
    sessoes: sessionmaker[Session], cliente, parar: Callable[[], bool]
) -> None:
    offset = None
    while not parar():
        try:
            # O ciclo é sequencial e a instância tem advisory lock: no topo
            # não há envio legítimo em andamento. Não paralelizar sem rever isto.
            recuperar_envios_interrompidos(sessoes)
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
                        _enviar_direto(cliente, chat["id"], BOAS_VINDAS)
                    else:
                        resultado = receber(sessoes, mensagem)
                        if resultado == AVISO_DIRETO:
                            _enviar_direto(cliente, chat["id"], FORMATO_INVALIDO)
                # O próximo getUpdates com offset confirma este update. Para
                # mensagens válidas, só ocorre depois do commit de receber().
                offset = atualizacao["update_id"] + 1
        except Exception as falha:  # noqa: BLE001 - nunca expor URL com token
            # Exceções HTTP podem conter a URL com token; nunca renderize o erro.
            logger.error(
                "Falha no ciclo do Telegram (%s); nova tentativa em breve.",
                _tipo_seguro(falha),
            )
            sleep(2)
