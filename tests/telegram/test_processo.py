from datetime import UTC, datetime, timedelta
from urllib.error import URLError

import pytest
from sqlalchemy import select

from app.db.modelos import Mensagem, Ticket
from app.formatos import AutorMensagem, EstadoDeEnvio
from app.telegram.cliente import ClienteTelegram, FalhaTelegram
from app.telegram.entrada import receber
from app.telegram.envio import (
    ERRO_INCERTO,
    enviar_proxima,
    recuperar_envios_interrompidos,
    reservar,
)


def mensagem(
    numero: int, texto: str | None = "Preciso de ajuda", chat: int = 74001
) -> dict:
    dados = {
        "chat": {"id": chat, "type": "private"},
        "message_id": numero,
        "from": {"first_name": "Ana", "last_name": "Maria"},
    }
    if texto is not None:
        dados["text"] = texto
    return dados


class ClienteFalso:
    def __init__(self, falhas=()):
        self.falhas = list(falhas)
        self.enviados = []

    def enviar(self, chat_id, texto):
        self.enviados.append((chat_id, texto))
        if self.falhas:
            raise self.falhas.pop(0)
        return 1000 + len(self.enviados)


def consultar(sessoes, modelo):
    with sessoes() as sessao:
        return list(sessao.scalars(select(modelo).order_by(modelo.id)))


def test_ticket_nasce_uma_vez_e_duplicata_nao_muda_conversa(sessoes):
    assert receber(sessoes, mensagem(1))
    assert receber(sessoes, mensagem(1))
    tickets = consultar(sessoes, Ticket)
    falas = consultar(sessoes, Mensagem)
    assert len(tickets) == 1
    assert tickets[0].nome == "Ana Maria"
    assert tickets[0].email is None
    assert [fala.autor for fala in falas] == [
        AutorMensagem.CLIENTE,
        AutorMensagem.SISTEMA,
    ]
    assert falas[1].envio_estado == EstadoDeEnvio.PENDENTE


def test_acumula_ate_4000_sem_perder_a_conversa(sessoes):
    receber(sessoes, mensagem(1, "a" * 3900))
    receber(sessoes, mensagem(2, "b" * 500))
    ticket = consultar(sessoes, Ticket)[0]
    falas = consultar(sessoes, Mensagem)
    assert len(ticket.mensagem) == 4000
    assert falas[-1].texto == "b" * 500
    assert ticket.proxima_tentativa_em <= ticket.criado_em + timedelta(seconds=60)


def test_mensagem_nao_altera_classificacao_ja_iniciada(sessoes):
    receber(sessoes, mensagem(1, "primeira"))
    with sessoes.begin() as sessao:
        ticket = sessao.scalar(select(Ticket))
        ticket.tentativas = 1
    receber(sessoes, mensagem(2, "segunda"))
    assert consultar(sessoes, Ticket)[0].mensagem == "primeira"
    assert len(consultar(sessoes, Mensagem)) == 3


def test_outro_formato_e_grupo(sessoes):
    grupo = mensagem(1)
    grupo["chat"]["type"] = "group"
    assert receber(sessoes, grupo) is False
    receber(sessoes, mensagem(2, None))
    falas = consultar(sessoes, Mensagem)
    assert [fala.autor for fala in falas] == [
        AutorMensagem.CLIENTE,
        AutorMensagem.SISTEMA,
        AutorMensagem.SISTEMA,
    ]
    assert "texto" in falas[-1].texto.lower()


def test_fila_preserva_ordem_no_chat_e_outro_chat_avanca(sessoes):
    receber(sessoes, mensagem(1))
    receber(sessoes, mensagem(2, "Outra dúvida"))
    receber(sessoes, mensagem(1, "Olá", chat=74002))
    primeiro = reservar(sessoes)
    assert primeiro is not None
    # A confirmação do segundo chat fica livre enquanto a primeira está enviando.
    segundo = reservar(sessoes)
    with sessoes() as sessao:
        assert sessao.get(Mensagem, segundo).telegram_chat_id == 74002
    assert reservar(sessoes) is None


def test_429_aguarda_retry_after_e_nao_deixa_proxima_ultrapassar(sessoes):
    receber(sessoes, mensagem(1))
    receber(sessoes, mensagem(2, "Segunda"))
    cliente = ClienteFalso([FalhaTelegram(429, 37)])
    assert enviar_proxima(sessoes, cliente)
    falas = consultar(sessoes, Mensagem)
    confirmacao = falas[1]
    assert confirmacao.envio_estado == EstadoDeEnvio.PENDENTE
    assert confirmacao.envio_tentativas == 1
    assert confirmacao.envio_proxima_tentativa_em >= datetime.now(UTC) + timedelta(
        seconds=35
    )
    assert reservar(sessoes) is None


def test_5xx_tenta_tres_vezes_e_libera_a_proxima(sessoes):
    receber(sessoes, mensagem(1))
    receber(sessoes, mensagem(2, None))
    cliente = ClienteFalso([FalhaTelegram(503)] * 3)
    inicio = datetime.now(UTC)
    for segundos in (0, 2, 6):
        assert enviar_proxima(
            sessoes, cliente, agora=inicio + timedelta(seconds=segundos)
        )
    falas = consultar(sessoes, Mensagem)
    assert falas[1].envio_estado == EstadoDeEnvio.FALHOU
    assert falas[1].envio_tentativas == 3
    assert len(cliente.enviados) == 3
    assert reservar(sessoes) is not None


def test_resultado_incerto_e_queda_nao_reenviam(sessoes):
    receber(sessoes, mensagem(1))
    cliente = ClienteFalso([RuntimeError("segredo-interno")])
    enviar_proxima(sessoes, cliente)
    assert consultar(sessoes, Mensagem)[1].envio_erro == ERRO_INCERTO
    with sessoes.begin() as sessao:
        fala = sessao.scalars(
            select(Mensagem).where(Mensagem.envio_estado == EstadoDeEnvio.FALHOU)
        ).one()
        fala.envio_estado = EstadoDeEnvio.ENVIANDO
    recuperar_envios_interrompidos(sessoes)
    assert consultar(sessoes, Mensagem)[1].envio_erro == ERRO_INCERTO


def test_token_nao_vaza_em_erro_ou_banco(monkeypatch, sessoes):
    marcador = "TOKEN_FICTICIO_NUNCA_LOGAR"
    url = "https://api.telegram.org/bot" + marcador + "/sendMessage"

    def falhar(_pedido, timeout):
        raise URLError(url)

    monkeypatch.setattr("app.telegram.cliente.urlopen", falhar)
    cliente_http = ClienteTelegram(marcador)
    with pytest.raises(FalhaTelegram) as capturado:
        cliente_http.enviar(74001, "teste")
    assert marcador not in str(capturado.value)
    receber(sessoes, mensagem(1))
    cliente = ClienteFalso([RuntimeError(url)])
    enviar_proxima(sessoes, cliente)
    assert all(
        marcador not in str(fala.envio_erro) for fala in consultar(sessoes, Mensagem)
    )


def test_start_responde_sem_criar_ticket(sessoes):
    from app.telegram.ciclo import executar
    from app.telegram.entrada import BOAS_VINDAS

    class ClienteDePolling(ClienteFalso):
        def __init__(self):
            super().__init__()
            self.chamadas = 0
            self.offsets = []

        def atualizacoes(self, offset):
            self.chamadas += 1
            self.offsets.append(offset)
            if self.chamadas == 1:
                return [{"update_id": 42, "message": mensagem(1, "/start")}]
            return []

    cliente = ClienteDePolling()
    executar(sessoes, cliente, lambda: cliente.chamadas >= 2)
    assert cliente.enviados == [(74001, BOAS_VINDAS)]
    assert cliente.offsets == [None, 43]
    assert consultar(sessoes, Ticket) == []


def test_segunda_instancia_nao_obtem_advisory_lock(banco_teste):
    from app.iniciar_telegram import obter_trava

    with banco_teste.connect() as primeira, banco_teste.connect() as segunda:
        assert obter_trava(primeira)
        assert not obter_trava(segunda)


def test_erro_do_polling_nao_vaza_token_em_log(monkeypatch, sessoes, caplog):
    from app.telegram.ciclo import executar

    marcador = "TOKEN_FICTICIO_NUNCA_LOGAR"

    class ClienteComFalha:
        chamadas = 0

        def atualizacoes(self, _offset):
            self.chamadas += 1
            raise URLError("https://api.telegram.org/bot" + marcador)

    cliente = ClienteComFalha()
    monkeypatch.setattr("app.telegram.ciclo.sleep", lambda _segundos: None)
    executar(sessoes, cliente, lambda: cliente.chamadas >= 1)
    assert marcador not in caplog.text


def test_resposta_perdida_depois_da_conexao_e_envio_incerto(monkeypatch):
    class RespostaQueCai:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self):
            raise OSError("a resposta sumiu")

    monkeypatch.setattr(
        "app.telegram.cliente.urlopen", lambda _pedido, timeout: RespostaQueCai()
    )
    with pytest.raises(FalhaTelegram) as capturado:
        ClienteTelegram("TOKEN_FICTICIO").enviar(74001, "teste")
    assert capturado.value.incerto


def test_bot_bloqueado_falha_sem_nova_tentativa(sessoes):
    receber(sessoes, mensagem(1))
    assert enviar_proxima(sessoes, ClienteFalso([FalhaTelegram(403)]))
    confirmacao = consultar(sessoes, Mensagem)[1]
    assert confirmacao.envio_estado == EstadoDeEnvio.FALHOU
    assert confirmacao.envio_tentativas == 1
    assert confirmacao.envio_proxima_tentativa_em is None


def test_envio_confirmado_guarda_id_do_telegram(sessoes):
    receber(sessoes, mensagem(1))
    assert enviar_proxima(sessoes, ClienteFalso())
    confirmacao = consultar(sessoes, Mensagem)[1]
    assert confirmacao.envio_estado == EstadoDeEnvio.ENVIADO
    assert confirmacao.telegram_message_id == 1001
    assert confirmacao.envio_proxima_tentativa_em is None


def test_polling_repete_update_quando_gravacao_falha(monkeypatch, sessoes):
    from app.telegram import ciclo
    from app.telegram.ciclo import executar

    class ClienteDePolling:
        def __init__(self):
            self.offsets = []

        def enviar(self, _chat_id, _texto):
            return 1001

        def atualizacoes(self, offset):
            self.offsets.append(offset)
            if len(self.offsets) <= 2:
                return [{"update_id": 7, "message": mensagem(1)}]
            return []

    cliente = ClienteDePolling()
    receber_real = ciclo.receber
    tentativas = 0

    def receber_com_falha(sessoes, dados):
        nonlocal tentativas
        tentativas += 1
        if tentativas == 1:
            raise RuntimeError("falha antes do commit")
        return receber_real(sessoes, dados)

    monkeypatch.setattr(ciclo, "receber", receber_com_falha)
    monkeypatch.setattr(ciclo, "sleep", lambda _segundos: None)
    executar(sessoes, cliente, lambda: len(cliente.offsets) >= 3)
    assert cliente.offsets == [None, None, 8]
    assert len(consultar(sessoes, Ticket)) == 1


def test_cliente_pede_apenas_atualizacoes_message(monkeypatch):
    class Resposta:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self):
            return b'{"ok": true, "result": []}'

    def responder(pedido, timeout):
        corpo = pedido.data.decode()
        assert "allowed_updates=%5B%22message%22%5D" in corpo
        assert "offset=15" in corpo
        assert timeout == 20
        return Resposta()

    monkeypatch.setattr("app.telegram.cliente.urlopen", responder)
    assert ClienteTelegram("TOKEN_FICTICIO").atualizacoes(15) == []


def test_falha_no_start_nao_bloqueia_mensagem_seguinte(sessoes, caplog):
    from app.telegram.ciclo import executar
    from app.telegram.entrada import BOAS_VINDAS

    marcador = "TOKEN_FICTICIO_NUNCA_LOGAR"

    class ClienteDePolling:
        def __init__(self):
            self.offsets = []
            self.enviados = []

        def atualizacoes(self, offset):
            self.offsets.append(offset)
            if len(self.offsets) == 1:
                return [
                    {"update_id": 50, "message": mensagem(1, "/start")},
                    {"update_id": 51, "message": mensagem(2, "Preciso de ajuda")},
                ]
            return []

        def enviar(self, chat_id, texto):
            self.enviados.append((chat_id, texto))
            if texto == BOAS_VINDAS:
                raise RuntimeError("https://api.telegram.org/bot" + marcador)
            return 1002

    cliente = ClienteDePolling()
    executar(sessoes, cliente, lambda: len(cliente.offsets) >= 2)
    assert cliente.offsets == [None, 52]
    assert len(consultar(sessoes, Ticket)) == 1
    assert consultar(sessoes, Mensagem)[0].texto == "Preciso de ajuda"
    assert "RuntimeError" in caplog.text
    assert marcador not in caplog.text
