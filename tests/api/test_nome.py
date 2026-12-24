"""O nome do sistema aparece nos três lugares que o guia visual pede.

A tela e o título da página ficam no frontend, mas a conferência é feita aqui
junto com o título da API para os três não saírem do lugar separadamente.
"""

import re
from pathlib import Path

import pytest

from app.main import app

NOME = "Encaminha"
RAIZ = Path(__file__).resolve().parents[2]
PAGINA = RAIZ / "frontend" / "index.html"
MARCA = RAIZ / "frontend" / "src" / "componentes" / "marca.tsx"


def test_o_titulo_da_api_traz_o_nome():
    assert app.title == NOME


def test_o_titulo_da_pagina_traz_o_nome():
    titulo = re.search(r"<title>(.*?)</title>", PAGINA.read_text(encoding="utf-8"))

    assert titulo is not None
    assert titulo[1] == NOME


def test_a_marca_das_telas_traz_o_nome():
    declarado = re.search(
        r'export const NOME_DO_SISTEMA = "(.*?)"', MARCA.read_text(encoding="utf-8")
    )

    assert declarado is not None
    assert declarado[1] == NOME


@pytest.mark.parametrize("arquivo", [PAGINA, MARCA])
def test_o_nome_antigo_saiu_das_telas(arquivo):
    assert "Triagem de Atendimento" not in arquivo.read_text(encoding="utf-8")
