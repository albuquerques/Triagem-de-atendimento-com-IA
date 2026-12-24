"""Os três modelos do comparativo e a construção dos clientes.

Nenhum teste chama API nem lê chave de verdade: o que se verifica é o que o
script decide antes de qualquer chamada.
"""

import pytest

from avaliacao.modelos import (
    GEMINI_35_FLASH_LITE,
    GEMINI_38_FLASH,
    GLM_53_FLASH,
    MODELOS,
    ProvedorIndisponivel,
    criar_cliente,
)


def test_compara_os_tres_modelos_da_tarefa():
    assert [modelo.identificador for modelo in MODELOS] == [
        "gemini-3.8-flash",
        "gemini-3.5-flash-lite",
        "z-ai/glm-5.3-flash",
    ]


def chamadas_em_um_minuto(intervalo: float) -> int:
    """Quantas chamadas começam em uma janela de 60 s aberta em uma delas."""
    return int(60 // intervalo) + 1


@pytest.mark.parametrize(
    "modelo",
    [GEMINI_38_FLASH, GEMINI_35_FLASH_LITE],
    ids=lambda modelo: modelo.identificador,
)
def test_o_intervalo_respeita_a_cota_por_minuto(modelo):
    """O intervalo entre inícios é o que segura a cota da camada gratuita."""
    assert modelo.chamadas_por_minuto is not None
    assert (
        chamadas_em_um_minuto(modelo.intervalo_segundos) <= modelo.chamadas_por_minuto
    )


def test_os_intervalos_saem_das_cotas_confirmadas():
    """Cotas confirmadas por Ricardo: 5/min no 3.8 Flash e 15/min no 3.5 Flash-Lite."""
    assert GEMINI_38_FLASH.chamadas_por_minuto == 5
    assert GEMINI_38_FLASH.intervalo_segundos == 13.0
    assert GEMINI_35_FLASH_LITE.chamadas_por_minuto == 15
    assert GEMINI_35_FLASH_LITE.intervalo_segundos == 4.5


def test_um_intervalo_mais_curto_estouraria_a_cota():
    """Mostra por que 13 s e 4,5 s, e não 12 s e 4 s: cabe um início a mais."""
    assert chamadas_em_um_minuto(12.0) > GEMINI_38_FLASH.chamadas_por_minuto
    assert chamadas_em_um_minuto(4.0) > GEMINI_35_FLASH_LITE.chamadas_por_minuto


def test_o_glm_ainda_nao_tem_cota_por_minuto_confirmada():
    assert GLM_53_FLASH.chamadas_por_minuto is None


def test_o_limite_do_gemini_38_vem_da_tarefa():
    """20 por dia é o que faz os 50 exemplos levarem três dias."""
    assert GEMINI_38_FLASH.chamadas_por_dia == 20
    assert -(-50 // GEMINI_38_FLASH.chamadas_por_dia) == 3


def test_o_limite_pode_ser_trocado_sem_mexer_no_resto():
    ajustado = GEMINI_35_FLASH_LITE.com_limite(10)

    assert ajustado.chamadas_por_dia == 10
    assert ajustado.identificador == GEMINI_35_FLASH_LITE.identificador
    assert ajustado.intervalo_segundos == GEMINI_35_FLASH_LITE.intervalo_segundos
    assert ajustado.chamadas_por_minuto == GEMINI_35_FLASH_LITE.chamadas_por_minuto
    # O original não muda: os modelos são compartilhados entre as execuções.
    assert GEMINI_35_FLASH_LITE.chamadas_por_dia != 10


def test_sem_chave_o_provedor_e_recusado_antes_de_chamar(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with pytest.raises(ProvedorIndisponivel, match="GEMINI_API_KEY"):
        criar_cliente(GEMINI_38_FLASH)


def test_chave_em_branco_vale_como_ausente(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "   ")

    with pytest.raises(ProvedorIndisponivel, match="GEMINI_API_KEY"):
        criar_cliente(GEMINI_38_FLASH)


def test_o_glm_avisa_que_o_cliente_ainda_nao_existe(monkeypatch):
    """Decisão da T12: o script entra sem o cliente do GLM.

    O modelo continua declarado no comparativo, mas a rodada dele para com um
    aviso claro, sem derrubar os dois Gemini.
    """
    monkeypatch.setenv("NVIDIA_API_KEY", "valor-ficticio")

    with pytest.raises(ProvedorIndisponivel, match="app/ia/glm.py"):
        criar_cliente(GLM_53_FLASH)


def test_provedor_desconhecido_nao_passa_calado():
    inventado = GLM_53_FLASH.__class__(
        nome="Inventado",
        identificador="x",
        provedor="ninguem",
        chamadas_por_dia=1,
        intervalo_segundos=0.0,
    )

    with pytest.raises(ProvedorIndisponivel, match="Provedor desconhecido"):
        criar_cliente(inventado)
