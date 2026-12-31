from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.config import Configuracao
from app.db.modelos import Mensagem, TentativaIA, Ticket
from app.formatos import AutorMensagem
from app.telegram.entrada import AVISO_LIMITE, receber
from app.telegram.envio import enviar_proxima


def mensagem(numero, chat=7001):
    return {
        "chat": {"id": chat, "type": "private"},
        "message_id": numero,
        "from": {"first_name": "Cliente fictício"},
        "text": f"Mensagem {numero}",
    }


class TelegramFalso:
    def __init__(self):
        self.enviados = []

    def enviar(self, chat_id, texto):
        self.enviados.append((chat_id, texto))
        return len(self.enviados) + 100


def test_limite_isola_chat_e_emite_um_aviso_por_janela(sessoes):
    assert AVISO_LIMITE == (
        "Você enviou muitas mensagens nesta hora. As próximas mensagens não serão "
        "registradas. Tente novamente mais tarde."
    )
    config = Configuracao(telegram_limite_mensagens_hora=2)
    inicio = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    for numero in (1, 2):
        assert receber(
            sessoes, mensagem(numero), config, agora=inicio + timedelta(minutes=1)
        )
    for numero in (3, 4, 5):
        assert receber(
            sessoes, mensagem(numero), config, agora=inicio + timedelta(minutes=2)
        )
    assert receber(
        sessoes, mensagem(1, chat=7002), config, agora=inicio + timedelta(minutes=2)
    )

    with sessoes() as sessao:
        assert sessao.scalar(select(func.count(Ticket.id))) == 2
        assert sessao.scalar(select(func.count(TentativaIA.id))) == 0
        falas = sessao.scalars(
            select(Mensagem).where(Mensagem.telegram_chat_id == 7001)
        ).all()
        assert len([fala for fala in falas if fala.autor == AutorMensagem.CLIENTE]) == 2
        assert len([fala for fala in falas if fala.texto == AVISO_LIMITE]) == 1

    cliente = TelegramFalso()
    while enviar_proxima(sessoes, cliente):
        pass
    assert cliente.enviados.count((7001, AVISO_LIMITE)) == 1

    proxima = inicio + timedelta(hours=1, minutes=1)
    for numero in (6, 7, 8, 9):
        assert receber(sessoes, mensagem(numero), config, agora=proxima)
    with sessoes() as sessao:
        avisos = sessao.scalar(
            select(func.count(Mensagem.id)).where(Mensagem.texto == AVISO_LIMITE)
        )
        assert avisos == 2
