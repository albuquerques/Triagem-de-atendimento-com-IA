"""Configuração compartilhada pelos dois processos."""

from os import environ
from typing import Annotated, Literal

from pydantic import BaseModel, Field, PositiveInt

from app.ia.contrato import TextoObrigatorio

DURACAO_RESERVA_SEGUNDOS = 300
MAXIMO_TENTATIVAS = 3
IntervaloSegundos = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class Configuracao(BaseModel):
    ia_cliente: Literal["falso", "gemini"] = "falso"
    ia_modelo: TextoObrigatorio = "gemini-3.5-flash-lite"
    ia_intervalo_minimo_segundos: IntervaloSegundos | None = None
    worker_intervalo_consulta_segundos: PositiveInt = 2
    # A primeira nova tentativa vem logo porque a maior parte das falhas da IA
    # é curta, e no Telegram o cliente está do outro lado esperando.
    worker_primeiro_reagendamento_segundos: PositiveInt = 30
    worker_reagendamento_segundos: PositiveInt = 300
    ia_timeout_total_segundos: int = Field(
        default=60, gt=0, lt=DURACAO_RESERVA_SEGUNDOS
    )
    ia_teto_diario_chamadas: PositiveInt = 400
    telegram_limite_mensagens_hora: PositiveInt = 20

    @property
    def intervalo_entre_chamadas_segundos(self) -> float:
        if self.ia_intervalo_minimo_segundos is not None:
            return self.ia_intervalo_minimo_segundos
        return 4 if self.ia_cliente == "gemini" else 0

    @property
    def ia_timeout_chamada_segundos(self) -> float:
        return self.ia_timeout_total_segundos / 2

    def reagendamento_segundos(self, tentativa: int) -> int:
        """Quanto esperar depois da tentativa informada, que é contada a partir de 1.

        A primeira espera pouco: o Telegram é uma conversa, e a maior parte das
        falhas da IA passa em segundos. Da segunda em diante vale o intervalo
        cheio, porque a essa altura a indisponibilidade já não parece passageira.
        """
        if tentativa <= 1:
            return self.worker_primeiro_reagendamento_segundos
        return self.worker_reagendamento_segundos


def ler_configuracao() -> Configuracao:
    return Configuracao.model_validate(
        {
            campo: environ[campo.upper()]
            for campo in Configuracao.model_fields
            if campo.upper() in environ
        }
    )
