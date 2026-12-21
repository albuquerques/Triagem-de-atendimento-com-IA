import pytest
from pydantic import ValidationError

from app.config import DURACAO_RESERVA_SEGUNDOS, Configuracao, ler_configuracao


def test_padroes_da_classificacao():
    configuracao = Configuracao()

    assert configuracao.ia_cliente == "falso"
    assert configuracao.worker_reagendamento_segundos == 300
    assert configuracao.ia_timeout_total_segundos == 60
    assert configuracao.ia_timeout_chamada_segundos == 30


def test_prazos_configuraveis(monkeypatch):
    monkeypatch.setenv("WORKER_REAGENDAMENTO_SEGUNDOS", "120")
    monkeypatch.setenv("IA_TIMEOUT_TOTAL_SEGUNDOS", "75")

    configuracao = ler_configuracao()

    assert configuracao.worker_reagendamento_segundos == 120
    assert configuracao.ia_timeout_total_segundos == 75
    assert 2 * configuracao.ia_timeout_chamada_segundos == 75


@pytest.mark.parametrize("segundos", [0, -1, DURACAO_RESERVA_SEGUNDOS, 301])
def test_rejeita_timeout_fora_da_reserva(monkeypatch, segundos):
    monkeypatch.setenv("IA_TIMEOUT_TOTAL_SEGUNDOS", str(segundos))

    with pytest.raises(ValidationError, match="ia_timeout_total_segundos"):
        ler_configuracao()
