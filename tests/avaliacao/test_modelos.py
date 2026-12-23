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


def test_o_limite_do_gemini_38_vem_da_tarefa():
    """20 por dia é o que faz os 50 exemplos levarem três dias."""
    assert GEMINI_38_FLASH.chamadas_por_dia == 20
    assert -(-50 // GEMINI_38_FLASH.chamadas_por_dia) == 3


def test_o_limite_pode_ser_trocado_sem_mexer_no_resto():
    ajustado = GEMINI_35_FLASH_LITE.com_limite(10)

    assert ajustado.chamadas_por_dia == 10
    assert ajustado.identificador == GEMINI_35_FLASH_LITE.identificador
    assert ajustado.intervalo_segundos == GEMINI_35_FLASH_LITE.intervalo_segundos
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
