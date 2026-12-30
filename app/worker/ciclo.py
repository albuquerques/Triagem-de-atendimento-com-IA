"""Consulta contínua à fila e encerramento entre tickets."""

import logging
from collections.abc import Callable
from time import monotonic

from sqlalchemy.orm import Session, sessionmaker

from app.config import Configuracao
from app.ia.contrato import ClienteIA
from app.worker.fila import reservar_ticket
from app.worker.processamento import IntervaloChamadas, aguardar_ate, processar_ticket

logger = logging.getLogger(__name__)


def executar_worker(
    sessoes: sessionmaker[Session],
    cliente: ClienteIA,
    configuracao: Configuracao,
    parar: Callable[[], bool],
) -> None:
    intervalo = IntervaloChamadas(configuracao.intervalo_entre_chamadas_segundos)
    # Entre tickets, cumpra o intervalo antes de consumir uma nova reserva.
    while aguardar_ate(intervalo.proxima_chamada_em, parar):
        reserva = None
        try:
            reserva = reservar_ticket(sessoes, configuracao=configuracao)
            if reserva is not None:
                processar_ticket(
                    sessoes,
                    cliente,
                    configuracao,
                    reserva,
                    intervalo=intervalo,
                    parar=parar,
                )
                continue
        except Exception:
            if reserva is None:
                logger.exception("Falha ao consultar a fila de tickets")
            else:
                logger.exception("Falha ao processar o ticket %s", reserva.ticket_id)

        aguardar_ate(
            monotonic() + configuracao.worker_intervalo_consulta_segundos, parar
        )
