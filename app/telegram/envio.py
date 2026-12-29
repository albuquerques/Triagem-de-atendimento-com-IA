"""Fila de saída: ordem por chat e estado durável antes da chamada externa."""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, exists, select, update
from sqlalchemy.orm import Session, aliased, sessionmaker

from app.db.modelos import Mensagem
from app.formatos import EstadoDeEnvio
from app.telegram.cliente import FalhaTelegram

ERRO_INCERTO = "O envio pode ter sido entregue. Confira antes de reenviar."
logger = logging.getLogger(__name__)


def recuperar_envios_interrompidos(sessoes: sessionmaker[Session]) -> None:
    with sessoes.begin() as sessao:
        sessao.execute(
            update(Mensagem)
            .where(Mensagem.envio_estado == EstadoDeEnvio.ENVIANDO)
            .values(
                envio_estado=EstadoDeEnvio.FALHOU,
                envio_proxima_tentativa_em=None,
                envio_erro=ERRO_INCERTO,
            )
        )


def reservar(
    sessoes: sessionmaker[Session], agora: datetime | None = None
) -> int | None:
    instante = agora or datetime.now(UTC)
    anterior = aliased(Mensagem)
    with sessoes.begin() as sessao:
        mensagem = sessao.scalar(
            select(Mensagem)
            .where(
                Mensagem.envio_estado == EstadoDeEnvio.PENDENTE,
                Mensagem.envio_proxima_tentativa_em <= instante,
                ~exists().where(
                    and_(
                        anterior.telegram_chat_id == Mensagem.telegram_chat_id,
                        anterior.id < Mensagem.id,
                        anterior.envio_estado.in_(
                            (EstadoDeEnvio.PENDENTE, EstadoDeEnvio.ENVIANDO)
                        ),
                    )
                ),
            )
            .order_by(Mensagem.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if mensagem is None:
            return None
        mensagem.envio_estado = EstadoDeEnvio.ENVIANDO
        mensagem.envio_tentativas += 1
        sessao.flush()
        return mensagem.id


def enviar_reservada(
    sessoes: sessionmaker[Session],
    cliente,
    mensagem_id: int,
    agora: datetime | None = None,
) -> None:
    with sessoes() as sessao:
        mensagem = sessao.get(Mensagem, mensagem_id)
        chat_id, texto = mensagem.telegram_chat_id, mensagem.texto
    try:
        telegram_id = cliente.enviar(chat_id, texto)
    except Exception as falha:  # noqa: BLE001 - resultado desconhecido pode ter saído
        erro = (
            falha if isinstance(falha, FalhaTelegram) else FalhaTelegram(incerto=True)
        )
        if erro.codigo is not None:
            logger.warning("Falha no envio do Telegram (HTTP %s).", erro.codigo)
        else:
            logger.warning("Falha no envio do Telegram (%s).", type(erro).__name__)
        with sessoes.begin() as sessao:
            mensagem = sessao.get(Mensagem, mensagem_id, with_for_update=True)
            definitivo = erro.incerto or (
                erro.codigo is not None
                and 400 <= erro.codigo < 500
                and erro.codigo != 429
            )
            if definitivo or mensagem.envio_tentativas >= 3:
                mensagem.envio_estado = EstadoDeEnvio.FALHOU
                mensagem.envio_proxima_tentativa_em = None
            else:
                atraso = (
                    erro.retry_after
                    if erro.codigo == 429
                    else 2**mensagem.envio_tentativas
                )
                mensagem.envio_estado = EstadoDeEnvio.PENDENTE
                mensagem.envio_proxima_tentativa_em = (
                    agora or datetime.now(UTC)
                ) + timedelta(seconds=max(1, int(atraso or 1)))
            mensagem.envio_erro = str(erro)
        return
    with sessoes.begin() as sessao:
        mensagem = sessao.get(Mensagem, mensagem_id, with_for_update=True)
        mensagem.envio_estado = EstadoDeEnvio.ENVIADO
        mensagem.telegram_message_id = telegram_id
        mensagem.envio_proxima_tentativa_em = None
        mensagem.envio_erro = None


def enviar_proxima(
    sessoes: sessionmaker[Session], cliente, agora: datetime | None = None
) -> bool:
    mensagem_id = reservar(sessoes, agora=agora)
    if mensagem_id is None:
        return False
    enviar_reservada(sessoes, cliente, mensagem_id, agora=agora)
    return True
