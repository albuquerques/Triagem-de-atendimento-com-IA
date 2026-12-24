"""Leitura do conjunto: a recusa enquanto faltar rótulo é o ponto central."""

from collections import Counter

import pytest

from app.formatos import Categoria, Prioridade
from avaliacao.exemplos import (
    CAMINHO_PADRAO,
    TOTAL_ESPERADO,
    EstruturaInvalida,
    RotulosIncompletos,
    carregar_exemplos,
)


def test_conjunto_rotulado_vira_exemplos(conjunto_completo):
    exemplos = carregar_exemplos(conjunto_completo)

    assert len(exemplos) == TOTAL_ESPERADO
    assert exemplos[0].id == "M001"
    assert exemplos[0].categoria == Categoria.FINANCEIRO
    assert exemplos[0].prioridade == Prioridade.BAIXA


@pytest.mark.parametrize(
    ("categoria", "prioridade"),
    [("", "alta"), ("financeiro", ""), ("", ""), ("   ", "alta")],
)
def test_recusa_enquanto_faltar_rotulo(escrever_csv, linha, categoria, prioridade):
    """Basta uma linha sem categoria ou sem prioridade para o conjunto parar."""
    linhas = [linha(numero) for numero in range(1, TOTAL_ESPERADO + 1)]
    linhas[6]["categoria"] = categoria
    linhas[6]["prioridade"] = prioridade

    with pytest.raises(RotulosIncompletos) as recusa:
        carregar_exemplos(escrever_csv(linhas))

    assert recusa.value.faltando == ["M007"]
    assert recusa.value.invalidos == []


def test_a_recusa_lista_todos_os_ids_faltantes(escrever_csv, linha):
    linhas = [linha(numero) for numero in range(1, TOTAL_ESPERADO + 1)]
    for posicao in (0, 9, 49):
        linhas[posicao]["prioridade"] = ""

    with pytest.raises(RotulosIncompletos) as recusa:
        carregar_exemplos(escrever_csv(linhas))

    assert recusa.value.faltando == ["M001", "M010", "M050"]
    assert "M001, M010, M050" in str(recusa.value)


def test_recusa_rotulo_que_nao_existe(escrever_csv, linha):
    linhas = [linha(numero) for numero in range(1, TOTAL_ESPERADO + 1)]
    linhas[1]["categoria"] = "suporte"
    linhas[2]["prioridade"] = "urgente"

    with pytest.raises(RotulosIncompletos) as recusa:
        carregar_exemplos(escrever_csv(linhas))

    assert recusa.value.invalidos == ["M002", "M003"]
    assert "rótulo desconhecido" in str(recusa.value)


def test_a_recusa_separa_o_que_falta_do_que_esta_errado(escrever_csv, linha):
    linhas = [linha(numero) for numero in range(1, TOTAL_ESPERADO + 1)]
    linhas[0]["categoria"] = ""
    linhas[1]["categoria"] = "suporte"

    with pytest.raises(RotulosIncompletos) as recusa:
        carregar_exemplos(escrever_csv(linhas))

    assert recusa.value.faltando == ["M001"]
    assert recusa.value.invalidos == ["M002"]


def test_o_conjunto_versionado_esta_rotulado():
    """Com os rótulos revisados por Ricardo, o CSV do projeto já pode ser avaliado."""
    exemplos = carregar_exemplos(CAMINHO_PADRAO)

    assert len(exemplos) == TOTAL_ESPERADO
    assert [exemplo.id for exemplo in exemplos] == [
        f"M{numero:03d}" for numero in range(1, TOTAL_ESPERADO + 1)
    ]


def test_os_totais_do_conjunto_versionado_sao_os_revisados():
    """Os totais por categoria e por prioridade conferidos por Ricardo na T12."""
    exemplos = carregar_exemplos(CAMINHO_PADRAO)

    assert Counter(exemplo.categoria for exemplo in exemplos) == {
        Categoria.FINANCEIRO: 11,
        Categoria.ACESSO_CONTA: 8,
        Categoria.CANCELAMENTO: 8,
        Categoria.PROBLEMA_TECNICO: 12,
        Categoria.OUTROS: 11,
    }
    assert Counter(exemplo.prioridade for exemplo in exemplos) == {
        Prioridade.ALTA: 14,
        Prioridade.MEDIA: 20,
        Prioridade.BAIXA: 16,
    }


def test_exige_as_cinquenta_mensagens(escrever_csv, linha):
    poucas = [linha(numero) for numero in range(1, 10)]

    with pytest.raises(EstruturaInvalida, match="precisa ter 50"):
        carregar_exemplos(escrever_csv(poucas))


def test_recusa_cabecalho_diferente(escrever_csv):
    cabecalho = ("id", "texto", "categoria", "prioridade")
    linhas = [
        {"id": "M001", "texto": "Oi.", "categoria": "outros", "prioridade": "baixa"}
    ]

    with pytest.raises(EstruturaInvalida, match="cabeçalho"):
        carregar_exemplos(escrever_csv(linhas, cabecalho))


def test_recusa_id_repetido(escrever_csv, linha):
    linhas = [linha(numero) for numero in range(1, TOTAL_ESPERADO + 1)]
    linhas[3]["id"] = linhas[2]["id"]

    with pytest.raises(EstruturaInvalida, match="repetido"):
        carregar_exemplos(escrever_csv(linhas))


def test_recusa_mensagem_vazia(escrever_csv, linha):
    linhas = [linha(numero) for numero in range(1, TOTAL_ESPERADO + 1)]
    linhas[4]["mensagem"] = "   "

    with pytest.raises(EstruturaInvalida, match="Mensagem vazia em: M005"):
        carregar_exemplos(escrever_csv(linhas))


def test_recusa_linha_com_colunas_a_mais(tmp_path, conjunto_completo):
    """O CSV é preenchido à mão, e uma vírgula a mais não pode passar calada."""
    quebrado = tmp_path / "quebrado.csv"
    linhas = conjunto_completo.read_text(encoding="utf-8").splitlines()
    linhas[3] = f"{linhas[3]},sobrando"
    quebrado.write_text("\n".join(linhas) + "\n", encoding="utf-8")

    with pytest.raises(EstruturaInvalida, match="número de colunas"):
        carregar_exemplos(quebrado)


def test_apara_o_espaco_em_volta_do_rotulo(escrever_csv, linha):
    linhas = [linha(numero) for numero in range(1, TOTAL_ESPERADO + 1)]
    linhas[0]["categoria"] = "  financeiro  "
    linhas[0]["prioridade"] = " alta "

    exemplos = carregar_exemplos(escrever_csv(linhas))

    assert exemplos[0].categoria == Categoria.FINANCEIRO
    assert exemplos[0].prioridade == Prioridade.ALTA
