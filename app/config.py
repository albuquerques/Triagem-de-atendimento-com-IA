"""Configuração compartilhada pelos dois processos."""

from os import environ
from typing import Annotated, Literal

from pydantic import BaseModel, Field, PositiveInt, field_validator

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
    # `local` ou `publicado`. Decide junto três coisas que mudam quando o sistema
    # sai da máquina: o `Secure` no cookie, o desligamento de `/docs`, `/redoc` e
    # `/openapi.json`, e a leitura do cabeçalho do proxy. São três trincos da
    # mesma porta, e separá-los deixaria publicar com um deles esquecido.
    ambiente: Literal["local", "publicado"] = "local"
    sessao_validade_horas: PositiveInt = 24 * 7
    # Dois contadores, nunca um só. Um limite apenas por usuário deixaria
    # qualquer pessoa, de qualquer lugar, travar o acesso do dono do sistema só
    # errando a senha dele cinco vezes.
    login_falhas_por_usuario_ip: PositiveInt = 5
    login_falhas_por_ip: PositiveInt = 20
    login_janela_minutos: PositiveInt = 15
    formulario_tickets_por_ip: PositiveInt = 5
    formulario_janela_minutos: PositiveInt = 60
    # Quem pode escrever pela API. Vazia em `local`, o padrão aceita `localhost`
    # e `127.0.0.1` em qualquer porta: no desenvolvimento o Vite encaminha
    # `/api` com `changeOrigin: false`, então o `Origin` que chega é o do
    # servidor dele, e uma lista que só conhecesse o endereço da API responderia
    # 403 em todo login local. Em `publicado` ela é obrigatória.
    origens_permitidas: tuple[str, ...] = ()
    # Sem ele, o endereço sai da conexão e o `X-Forwarded-For` é **ignorado por
    # completo**: qualquer um manda esse cabeçalho, e aceitá-lo sempre daria a
    # cada requisição um balde novo de limite. Ligá-lo afirma duas coisas sobre
    # a rede: há **exatamente um** proxy à frente, e a API **não é alcançável
    # sem passar por ele**. Sem a segunda, quem chamar direto escreve o
    # cabeçalho inteiro e escolhe o próprio balde — e isso nenhuma regra de
    # leitura conserta. `app/api/acesso.py` explica a conta.
    proxy_confiavel: bool = False
    # Liga a demonstração para recrutadores: o painel abre **sem login** e
    # **toda escrita é recusada no servidor**. Só é seguro por causa da trava de
    # `DEMONSTRACAO_DATABASE_URL`, em `app/demonstracao/banco.py`: sem ela, esta
    # variável ligada por engano no serviço de sempre abriria o painel real, com
    # dados reais, sem login. Com ela, o engano vira um processo que não inicia.
    modo_demonstracao: bool = False

    @field_validator("origens_permitidas", mode="before")
    @classmethod
    def _separar_origens(cls, valor: object) -> object:
        """A variável de ambiente é uma linha só, separada por vírgula."""
        if isinstance(valor, str):
            return tuple(parte.strip() for parte in valor.split(",") if parte.strip())
        return valor

    @property
    def cookie_seguro(self) -> bool:
        """Em `http://localhost` o navegador recusaria o cookie com `Secure`."""
        return self.ambiente == "publicado"

    @property
    def documentacao_ligada(self) -> bool:
        """`/docs`, `/redoc` e `/openapi.json` publicam o desenho inteiro da API."""
        return self.ambiente == "local"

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
