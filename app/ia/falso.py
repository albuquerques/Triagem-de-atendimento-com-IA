"""Cliente de IA determinístico para testes e desenvolvimento local."""

from collections import deque
from collections.abc import Iterable, Sequence

from app.conhecimento.busca import ArtigoEncontrado
from app.formatos import Categoria, Prioridade
from app.ia.contrato import APIIndisponivel, ClassificacaoIA, RespostaInvalida

RESPOSTA_PADRAO = ClassificacaoIA(
    categoria=Categoria.OUTROS,
    prioridade=Prioridade.MEDIA,
    assunto="Solicitação de atendimento",
    resposta_sugerida="Recebemos sua mensagem e vamos analisá-la.",
    modelo="falso",
    versao_prompt="falso",
)


class ClienteIAFalso:
    def __init__(
        self,
        respostas: Iterable[ClassificacaoIA | RespostaInvalida | APIIndisponivel] = (),
    ) -> None:
        self._respostas = deque(respostas)

    def classificar(
        self,
        mensagem: str,
        *,
        timeout_segundos: float,
        artigos: Sequence[ArtigoEncontrado] = (),
    ) -> ClassificacaoIA:
        resposta = self._respostas.popleft() if self._respostas else RESPOSTA_PADRAO
        if isinstance(resposta, Exception):
            raise resposta
        return resposta.model_copy(
            update={"artigos_usados": [artigos[0].id] if artigos else []}
        )
