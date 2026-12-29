"""Contrato da chamada à IA quando a busca não encontra regras."""

from contextlib import contextmanager
from datetime import UTC, datetime
from time import monotonic
from types import SimpleNamespace

from app.ia.falso import RESPOSTA_PADRAO
from app.worker.fila import ReservaTicket
from app.worker.processamento import IntervaloChamadas, _chamar_ia


def test_chamada_passa_artigos_vazios_explicitamente():
    recebidos = []

    class Cliente:
        def classificar(self, mensagem, *, timeout_segundos, artigos):
            recebidos.append(artigos)
            return RESPOSTA_PADRAO

    class Sessoes:
        @contextmanager
        def begin(self):
            yield SimpleNamespace(add=lambda _tentativa: None)

    artigos = []
    reserva = ReservaTicket(1, "Mensagem fictícia", 1, datetime.now(UTC))
    _chamar_ia(
        Sessoes(),
        Cliente(),
        reserva,
        monotonic() + 10,
        5,
        IntervaloChamadas(0),
        artigos,
    )

    assert recebidos == [artigos]
