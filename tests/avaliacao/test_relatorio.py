"""Relatório: toda taxa aparece com o seu denominador."""

from app.formatos import Categoria, Prioridade
from avaliacao.execucao import ResumoDaExecucao, ResumoDoModelo
from avaliacao.metricas import Acerto, MetricasDoModelo
from avaliacao.modelos import GEMINI_38_FLASH, MODELOS
from avaliacao.relatorio import (
    formatar_acerto,
    montar_relatorio,
    montar_resumo_da_execucao,
)


def medidas(**mudancas) -> MetricasDoModelo:
    padroes = {
        "modelo": "gemini-3.8-flash",
        "tentados": 10,
        "falhas": 1,
        "pendentes": 40,
        "categoria": Acerto(7, 10),
        "prioridade": Acerto(6, 10),
        "por_categoria": {
            Categoria.FINANCEIRO: Acerto(3, 4),
            Categoria.ACESSO_CONTA: Acerto(2, 3),
            Categoria.CANCELAMENTO: Acerto(0, 0),
            Categoria.PROBLEMA_TECNICO: Acerto(1, 2),
            Categoria.OUTROS: Acerto(1, 1),
        },
        "por_prioridade": {
            Prioridade.ALTA: Acerto(4, 5),
            Prioridade.MEDIA: Acerto(1, 3),
            Prioridade.BAIXA: Acerto(1, 2),
        },
        "segundos_total": 12.5,
        "tokens_entrada": 100,
        "tokens_saida": 40,
        "tokens_total": 140,
        "chamadas_com_tokens": 10,
    }
    return MetricasDoModelo(**{**padroes, **mudancas})


def test_acerto_sai_como_fracao_e_porcentagem():
    assert formatar_acerto(Acerto(3, 4)) == "3/4 (75%)"
    assert formatar_acerto(Acerto(0, 4)) == "0/4 (0%)"


def test_rotulo_sem_exemplo_nao_vira_zero_por_cento():
    """`0/0 —` diz que o conjunto não cobre o caso, não que o modelo errou."""
    assert formatar_acerto(Acerto(0, 0)) == "0/0 —"


def test_o_relatorio_mostra_todo_denominador():
    texto = montar_relatorio([medidas()], MODELOS, 50)

    assert "Acerto de categoria    7/10 (70%)" in texto
    assert "Acerto de prioridade   6/10 (60%)" in texto
    assert "Financeiro           3/4 (75%)" in texto
    assert "Cancelamento         0/0 —" in texto
    assert "Alta                 4/5 (80%)" in texto


def test_o_relatorio_traz_tempo_e_tokens():
    texto = montar_relatorio([medidas()], MODELOS, 50)

    assert "12.5 s no total" in texto
    assert "1.25 s por chamada" in texto
    assert "140 no total" in texto
    assert "100 de entrada, 40 de saída" in texto


def test_sem_contagem_de_tokens_o_relatorio_diz_isso():
    """O cliente falso não informa tokens; somar zero seria inventar medida."""
    texto = montar_relatorio(
        [
            medidas(
                tokens_entrada=0, tokens_saida=0, tokens_total=0, chamadas_com_tokens=0
            )
        ],
        MODELOS,
        50,
    )

    assert "o cliente não informa tokens" in texto


def test_o_relatorio_usa_o_nome_de_cada_modelo():
    texto = montar_relatorio([medidas()], MODELOS, 50)

    assert "Gemini 3.8 Flash  [gemini-3.8-flash]" in texto


def test_o_relatorio_conta_falhas_e_pendentes():
    texto = montar_relatorio([medidas()], MODELOS, 50)

    assert "9 (1 falha(s) de chamada)" in texto
    assert "Ainda pendentes        40" in texto


def test_relatorio_sem_nenhuma_chamada_avisa():
    texto = montar_relatorio(
        [
            MetricasDoModelo(modelo=modelo.identificador, pendentes=50)
            for modelo in MODELOS
        ],
        MODELOS,
        50,
    )

    assert "Nenhuma chamada registrada ainda." in texto


def test_o_resumo_da_execucao_diz_o_motivo_da_parada():
    resumo = ResumoDaExecucao(
        por_modelo=[
            ResumoDoModelo(
                modelo=GEMINI_38_FLASH,
                chamadas=20,
                classificadas=20,
                pendentes=30,
                motivo_da_parada="limite de 20 chamadas por dia alcançado",
            )
        ]
    )

    texto = montar_resumo_da_execucao(resumo)

    assert "20 chamada(s), 20 classificada(s), 0 falha(s)" in texto
    assert "limite de 20 chamadas por dia alcançado" in texto
    assert "faltam 30 exemplo(s)" in texto


def test_o_resumo_avisa_quando_nada_foi_chamado():
    resumo = ResumoDaExecucao(
        por_modelo=[ResumoDoModelo(modelo=GEMINI_38_FLASH, motivo_da_parada="cota")]
    )

    assert "Nenhuma chamada foi feita nesta execução." in montar_resumo_da_execucao(
        resumo
    )
