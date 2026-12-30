"""Adaptador do Gemini para a interface síncrona do worker."""

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from json import JSONDecodeError
from math import ceil
from re import fullmatch

import httpx
from google import genai
from google.genai import errors, types
from pydantic import ValidationError

from app.conhecimento.busca import ArtigoEncontrado
from app.ia.contrato import (
    APIIndisponivel,
    ClassificacaoIA,
    ConteudoClassificacao,
    ConteudoClassificacaoV2,
    RespostaInvalida,
    TempoLimiteIA,
)
from app.ia.prompt import (
    PROMPT_CLASSIFICACAO,
    PROMPT_CLASSIFICACAO_V2,
    PROMPT_CLASSIFICACAO_V4,
    VERSAO_PROMPT,
    VERSOES_DE_PROMPT,
    montar_entrada,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class UsoTokens:
    entrada: int | None
    saida: int | None
    raciocinio: int | None
    total: int | None


class ClienteIAGemini:
    def __init__(
        self, *, modelo: str, chave_api: str, versao_prompt: str = VERSAO_PROMPT
    ) -> None:
        self._chave_api = chave_api.strip()
        if not self._chave_api:
            raise ValueError(
                "Defina GEMINI_API_KEY no ambiente do worker para usar Gemini."
            )
        self._modelo = modelo
        if versao_prompt not in VERSOES_DE_PROMPT:
            raise ValueError("Versão de prompt desconhecida.")
        self._versao_prompt = versao_prompt
        # Disponível após cada chamada do cliente síncrono, inclusive JSON inválido.
        self.ultimo_uso_tokens: UsoTokens | None = None

    def classificar(
        self,
        mensagem: str,
        *,
        timeout_segundos: float,
        artigos: Sequence[ArtigoEncontrado] = (),
    ) -> ClassificacaoIA:
        self.ultimo_uso_tokens = None
        if timeout_segundos <= 0:
            raise TempoLimiteIA("Prazo esgotado antes de chamar o Gemini.")

        try:
            resposta = asyncio.run(self._gerar(mensagem, timeout_segundos, artigos))
        except (TimeoutError, httpx.TimeoutException):
            raise TempoLimiteIA("A chamada ao Gemini excedeu o prazo.") from None
        except errors.APIError as erro:
            codigo = (
                erro.code
                if type(erro.code) is int and 100 <= erro.code <= 599
                else None
            )
            status = (
                erro.status
                if isinstance(erro.status, str)
                and fullmatch(r"[A-Z][A-Z0-9_]{0,63}", erro.status)
                else "UNKNOWN"
            )
            logger.warning("Gemini HTTP %s %s", codigo or "?", status)
            if erro.code in (408, 504) or erro.status == "DEADLINE_EXCEEDED":
                raise TempoLimiteIA(
                    "A chamada ao Gemini excedeu o prazo.",
                    codigo_http=codigo,
                    status_provedor=status,
                ) from None
            raise APIIndisponivel(
                "O Gemini não pôde processar a chamada.",
                codigo_http=codigo,
                status_provedor=status,
            ) from None
        except httpx.TransportError:
            raise APIIndisponivel("Falha de transporte ao chamar o Gemini.") from None
        except (JSONDecodeError, ValidationError):
            raise RespostaInvalida("O Gemini retornou uma resposta inválida.") from None

        uso = resposta.usage_metadata
        if uso is not None:
            self.ultimo_uso_tokens = UsoTokens(
                entrada=uso.prompt_token_count,
                saida=uso.candidates_token_count,
                raciocinio=uso.thoughts_token_count,
                total=uso.total_token_count,
            )

        try:
            if resposta.candidates and resposta.candidates[0].finish_reason not in (
                None,
                types.FinishReason.STOP,
            ):
                raise RespostaInvalida("O Gemini não concluiu a classificação.")
            schema = (
                ConteudoClassificacao
                if self._versao_prompt in ("3", "4")
                else ConteudoClassificacaoV2
            )
            conteudo = schema.model_validate_json(resposta.text or "")
        except ValidationError:
            raise RespostaInvalida(
                "O Gemini não retornou uma classificação válida."
            ) from None

        return ClassificacaoIA(
            **conteudo.model_dump(),
            modelo=self._modelo,
            versao_prompt=self._versao_prompt,
        )

    async def _gerar(
        self,
        mensagem: str,
        timeout_segundos: float,
        artigos: Sequence[ArtigoEncontrado],
    ) -> types.GenerateContentResponse:
        # O timeout externo inclui a requisição inteira. O do SDK é em milissegundos.
        async with asyncio.timeout(timeout_segundos):
            with genai.Client(
                vertexai=False,
                api_key=self._chave_api,
                http_options=types.HttpOptions(
                    timeout=ceil(timeout_segundos * 1000),
                    retry_options=types.HttpRetryOptions(attempts=1),
                    async_client_args={"follow_redirects": False},
                ),
            ) as sdk:
                async with sdk.aio as cliente:
                    return await cliente.models.generate_content(
                        model=self._modelo,
                        contents=(
                            montar_entrada(mensagem, artigos)
                            if self._versao_prompt in ("3", "4")
                            else mensagem
                        ),
                        config=types.GenerateContentConfig(
                            system_instruction=(
                                PROMPT_CLASSIFICACAO_V2
                                if self._versao_prompt == "2"
                                else (
                                    PROMPT_CLASSIFICACAO_V4
                                    if self._versao_prompt == "4"
                                    else PROMPT_CLASSIFICACAO
                                )
                            ),
                            response_mime_type="application/json",
                            response_json_schema=(
                                ConteudoClassificacao
                                if self._versao_prompt in ("3", "4")
                                else ConteudoClassificacaoV2
                            ).model_json_schema(),
                            automatic_function_calling=types.AutomaticFunctionCallingConfig(
                                disable=True
                            ),
                            automatic_continuation=False,
                        ),
                    )
