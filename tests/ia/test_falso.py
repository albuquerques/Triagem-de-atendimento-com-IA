import pytest
from pydantic import ValidationError

from app.formatos import Categoria, Prioridade
from app.ia.contrato import (
    APIIndisponivel,
    ClassificacaoIA,
    RespostaInvalida,
    TempoLimiteIA,
)
from app.ia.falso import ClienteIAFalso


def test_cliente_falso_classifica_sem_rede():
    resposta = ClienteIAFalso().classificar("Mensagem fictícia", timeout_segundos=30)

    assert resposta.categoria == Categoria.OUTROS
    assert resposta.prioridade == Prioridade.MEDIA
    assert resposta.modelo == resposta.versao_prompt == "falso"


def test_cliente_falso_simula_o_caso_misto_na_ordem():
    cliente = ClienteIAFalso(
        [RespostaInvalida("JSON inválido"), TempoLimiteIA("Tempo esgotado")]
    )

    with pytest.raises(RespostaInvalida):
        cliente.classificar("Mensagem fictícia", timeout_segundos=30)
    with pytest.raises(TempoLimiteIA):
        cliente.classificar("Mensagem fictícia", timeout_segundos=30)

    assert cliente.classificar("Mensagem fictícia", timeout_segundos=30).modelo == "falso"


def test_cliente_falso_simula_api_indisponivel():
    cliente = ClienteIAFalso([APIIndisponivel("Serviço indisponível")])

    with pytest.raises(APIIndisponivel, match="Serviço indisponível"):
        cliente.classificar("Mensagem fictícia", timeout_segundos=30)


def test_contrato_validado_rejeita_categoria_desconhecida():
    with pytest.raises(ValidationError, match="categoria"):
        ClassificacaoIA.model_validate(
            {
                "categoria": "qualquer",
                "prioridade": "alta",
                "assunto": "Assunto",
                "resposta_sugerida": "Resposta",
                "modelo": "falso",
                "versao_prompt": "falso",
            }
        )


@pytest.mark.parametrize("campos_resposta", [{}, {"resposta_sugerida": None}])
def test_contrato_da_ia_exige_resposta_sugerida(campos_resposta):
    with pytest.raises(ValidationError, match="resposta_sugerida"):
        ClassificacaoIA.model_validate(
            {
                "categoria": "outros",
                "prioridade": "alta",
                "assunto": "Assunto",
                "modelo": "falso",
                "versao_prompt": "falso",
                **campos_resposta,
            }
        )
