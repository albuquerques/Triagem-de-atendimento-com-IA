import pytest
from pydantic import ValidationError

from app.config import DURACAO_RESERVA_SEGUNDOS, Configuracao, ler_configuracao


def test_padroes_da_classificacao():
    configuracao = Configuracao()

    assert configuracao.ia_cliente == "falso"
    assert configuracao.ia_modelo == "gemini-3.5-flash-lite"
    assert configuracao.intervalo_entre_chamadas_segundos == 0
    assert configuracao.worker_primeiro_reagendamento_segundos == 30
    assert configuracao.worker_reagendamento_segundos == 300
    assert configuracao.ia_timeout_total_segundos == 60
    assert configuracao.ia_timeout_chamada_segundos == 30


def test_intervalo_padrao_do_gemini():
    assert Configuracao(ia_cliente="gemini").intervalo_entre_chamadas_segundos == 4


@pytest.mark.parametrize(("valor", "segundos"), [("0", 0), ("4.5", 4.5), ("12", 12)])
def test_intervalo_entre_chamadas_configuravel(monkeypatch, valor, segundos):
    monkeypatch.setenv("IA_CLIENTE", "gemini")
    monkeypatch.setenv("IA_INTERVALO_MINIMO_SEGUNDOS", valor)

    assert ler_configuracao().intervalo_entre_chamadas_segundos == segundos


@pytest.mark.parametrize("valor", ["-1", "inf", "nan", "inválido"])
def test_rejeita_intervalo_invalido(monkeypatch, valor):
    monkeypatch.setenv("IA_INTERVALO_MINIMO_SEGUNDOS", valor)

    with pytest.raises(ValidationError, match="ia_intervalo_minimo_segundos"):
        ler_configuracao()


def test_prazos_configuraveis(monkeypatch):
    monkeypatch.setenv("WORKER_PRIMEIRO_REAGENDAMENTO_SEGUNDOS", "15")
    monkeypatch.setenv("WORKER_REAGENDAMENTO_SEGUNDOS", "120")
    monkeypatch.setenv("IA_TIMEOUT_TOTAL_SEGUNDOS", "75")

    configuracao = ler_configuracao()

    assert configuracao.worker_primeiro_reagendamento_segundos == 15
    assert configuracao.worker_reagendamento_segundos == 120
    assert configuracao.ia_timeout_total_segundos == 75
    assert 2 * configuracao.ia_timeout_chamada_segundos == 75


@pytest.mark.parametrize("segundos", [0, -1, DURACAO_RESERVA_SEGUNDOS, 301])
def test_rejeita_timeout_fora_da_reserva(monkeypatch, segundos):
    monkeypatch.setenv("IA_TIMEOUT_TOTAL_SEGUNDOS", str(segundos))

    with pytest.raises(ValidationError, match="ia_timeout_total_segundos"):
        ler_configuracao()


@pytest.mark.parametrize(("tentativa", "segundos"), [(1, 30), (2, 300), (3, 300)])
def test_a_primeira_nova_tentativa_vem_antes_das_outras(tentativa, segundos):
    """O Telegram é uma conversa, e as falhas da IA costumam ser curtas."""
    assert Configuracao().reagendamento_segundos(tentativa) == segundos
