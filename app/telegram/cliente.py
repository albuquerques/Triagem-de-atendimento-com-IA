"""Cliente HTTP mínimo da API do bot; erros públicos nunca incluem a URL."""

import json
from dataclasses import dataclass
from socket import gaierror
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class FalhaTelegram(Exception):
    codigo: int | None = None
    retry_after: int | None = None
    incerto: bool = False

    def __str__(self) -> str:
        if self.incerto:
            return "O envio pode ter sido entregue. Confira antes de reenviar."
        if self.codigo:
            return f"Telegram respondeu HTTP {self.codigo}."
        return "Não foi possível conectar ao Telegram."


class ClienteTelegram:
    def __init__(self, token: str):
        if not token.strip():
            raise ValueError("TELEGRAM_BOT_TOKEN não foi configurado.")
        self._url = f"https://api.telegram.org/bot{token}/"

    def _chamar(self, metodo: str, dados: dict) -> dict:
        corpo = urlencode(dados).encode()
        pedido = Request(self._url + metodo, data=corpo, method="POST")
        try:
            resposta = urlopen(pedido, timeout=20)
        except HTTPError as erro:
            if erro.code == 401:
                raise SystemExit(
                    "TELEGRAM_BOT_TOKEN inválido. Corrija o token no .env local."
                ) from None
            retry_after = None
            try:
                detalhe = json.loads(erro.read())
                retry_after = (detalhe.get("parameters") or {}).get("retry_after")
            except (ValueError, TypeError, AttributeError, OSError):
                pass
            raise FalhaTelegram(erro.code, retry_after) from None
        except URLError as erro:
            # Só DNS e conexão recusada provam que nenhum byte foi enviado.
            if isinstance(erro.reason, (gaierror, ConnectionRefusedError)):
                raise FalhaTelegram() from None
            raise FalhaTelegram(incerto=True) from None
        except OSError as erro:
            if isinstance(erro, (gaierror, ConnectionRefusedError)):
                raise FalhaTelegram() from None
            raise FalhaTelegram(incerto=True) from None
        try:
            with resposta:
                bruto = resposta.read()
        except (URLError, OSError):
            raise FalhaTelegram(incerto=True) from None
        try:
            resultado = json.loads(bruto)
            if resultado.get("ok") is not True:
                if resultado.get("error_code") == 401:
                    raise SystemExit(
                        "TELEGRAM_BOT_TOKEN inválido. Corrija o token no .env local."
                    ) from None
                raise FalhaTelegram(
                    int(resultado.get("error_code", 502)),
                    (resultado.get("parameters") or {}).get("retry_after"),
                )
            return resultado["result"]
        except (ValueError, TypeError, KeyError):
            raise FalhaTelegram(incerto=True) from None

    def atualizacoes(self, offset: int | None) -> list[dict]:
        dados = {"timeout": 5, "allowed_updates": json.dumps(["message"])}
        if offset is not None:
            dados["offset"] = offset
        return self._chamar("getUpdates", dados)

    def enviar(self, chat_id: int, texto: str) -> int:
        resultado = self._chamar("sendMessage", {"chat_id": chat_id, "text": texto})
        try:
            return int(resultado["message_id"])
        except (TypeError, ValueError, KeyError):
            raise FalhaTelegram(incerto=True) from None
