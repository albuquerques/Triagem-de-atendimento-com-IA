"""Servidor HTTP local que imita a API do bot do Telegram.

Vive no processo do Pytest e atende o processo do Telegram por TCP, como a API
de verdade atenderia. O teste enfileira o que o cliente mandou e lê o que o bot
respondeu sem olhar o banco, que é a prova de que a mensagem saiu mesmo.

O `offset` segue a semântica do Telegram: ele confirma tudo com `update_id`
menor, e o que não foi confirmado é entregue de novo. É o que permite testar a
queda do processo antes da confirmação.
"""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Lock, Thread
from urllib.parse import parse_qs


class TelegramFalso:
    def __init__(self) -> None:
        self._trava = Lock()
        self._atualizacoes: list[dict] = []
        self._confirmado = 0
        self._proximo_update = 1
        self._proxima_mensagem = 1000
        self.enviadas: list[dict] = []
        """Cada sendMessage que chegou, na ordem, mesmo os sem resposta."""
        self.perder_resposta = False
        """Fecha a conexão depois de receber o envio, sem responder."""
        self.pediu_confirmacao = Event()
        """Marcado quando chega um getUpdates que confirma o que já foi entregue."""
        self.voltas = 0
        """Quantos getUpdates chegaram: uma volta do ciclo do processo."""

        self._servidor = ThreadingHTTPServer(("127.0.0.1", 0), _criar_rota(self))
        self._thread = Thread(target=self._servidor.serve_forever, daemon=True)
        self._thread.start()

    @property
    def endereco(self) -> str:
        porta = self._servidor.server_address[1]
        return f"http://127.0.0.1:{porta}"

    def receber_do_cliente(self, texto: str | None, *, chat: int, **extras) -> int:
        """Enfileira uma mensagem como se o cliente a tivesse enviado ao bot."""
        with self._trava:
            update_id = self._proximo_update
            self._proximo_update += 1
            mensagem = {
                "message_id": len(self._atualizacoes) + 1,
                "chat": {"id": chat, "type": "private"},
                "from": {"first_name": "Mariana", "last_name": "Lopes"},
                **extras,
            }
            if texto is not None:
                mensagem["text"] = texto
            self._atualizacoes.append({"update_id": update_id, "message": mensagem})
            return update_id

    def textos_enviados(self) -> list[str]:
        return [envio["text"] for envio in self.enviadas]

    def encerrar(self) -> None:
        self._servidor.shutdown()
        self._servidor.server_close()

    # Usados pelo manipulador HTTP.

    def _get_updates(self, dados: dict) -> list[dict]:
        with self._trava:
            self.voltas += 1
            offset = int(dados.get("offset", [0])[0])
            if offset > self._confirmado:
                self._confirmado = offset
                self.pediu_confirmacao.set()
            return [
                atualizacao
                for atualizacao in self._atualizacoes
                if atualizacao["update_id"] >= self._confirmado
            ]

    def _send_message(self, dados: dict) -> dict:
        with self._trava:
            envio = {
                "chat_id": int(dados["chat_id"][0]),
                "text": dados["text"][0],
            }
            self.enviadas.append(envio)
            self._proxima_mensagem += 1
            return {"message_id": self._proxima_mensagem, **envio}


def _criar_rota(falso: TelegramFalso):
    class Rota(BaseHTTPRequestHandler):
        def log_message(self, *_args) -> None:
            """Silencia o log do servidor, que iria para o stderr do Pytest."""

        def do_POST(self) -> None:
            tamanho = int(self.headers.get("Content-Length", 0))
            dados = parse_qs(self.rfile.read(tamanho).decode())
            metodo = self.path.rsplit("/", 1)[-1]

            if metodo == "getUpdates":
                self._responder(falso._get_updates(dados))
                return
            if metodo == "sendMessage":
                resultado = falso._send_message(dados)
                if falso.perder_resposta:
                    # A mensagem saiu e a resposta se perdeu: do lado do cliente
                    # é indistinguível de uma entrega que não aconteceu.
                    self.close_connection = True
                    self.wfile.close()
                    return
                self._responder(resultado)
                return
            self.send_error(404)

        def _responder(self, resultado) -> None:
            corpo = json.dumps({"ok": True, "result": resultado}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

    return Rota
