"""Interface síncrona para classificar mensagens."""

from collections.abc import Sequence
from typing import Annotated, Protocol

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.conhecimento.busca import ArtigoEncontrado
from app.formatos import Categoria, Prioridade

TextoObrigatorio = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1)
]


class ConteudoClassificacaoV2(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    categoria: Categoria
    prioridade: Prioridade
    assunto: TextoObrigatorio
    resposta_sugerida: TextoObrigatorio


class ConteudoClassificacao(ConteudoClassificacaoV2):
    artigos_usados: list[int]


class ClassificacaoIA(ConteudoClassificacao):
    # Respostas montadas localmente pelo cliente falso podem não usar regras.
    artigos_usados: list[int] = Field(default_factory=list)
    modelo: TextoObrigatorio
    versao_prompt: TextoObrigatorio


class RespostaInvalida(Exception):
    """O conteúdo devolvido não tem o formato de classificação."""


class APIIndisponivel(Exception):
    """A chamada à API de IA falhou."""


class TempoLimiteIA(APIIndisponivel):
    """A chamada à API de IA ultrapassou o tempo disponível."""


class ClienteIA(Protocol):
    def classificar(
        self,
        mensagem: str,
        *,
        timeout_segundos: float,
        artigos: Sequence[ArtigoEncontrado] = (),
    ) -> ClassificacaoIA: ...
