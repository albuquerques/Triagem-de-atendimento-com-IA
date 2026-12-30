"""Laço de execução com o cliente falso: cota do dia, retomada e falhas.

Nenhum teste toca rede nem lê chave: o cliente é construído pelo próprio teste.
"""

import json
from datetime import UTC, datetime, timedelta

import pytest

from app.formatos import Categoria, Prioridade
from app.ia.contrato import APIIndisponivel, RespostaInvalida, TempoLimiteIA
from app.ia.falso import RESPOSTA_PADRAO, ClienteIAFalso
from avaliacao.execucao import MAXIMO_FALHAS_SEGUIDAS, executar
from avaliacao.exemplos import Exemplo
from avaliacao.metricas import Acerto, calcular_do_modelo
from avaliacao.modelos import ModeloAvaliado, ProvedorIndisponivel
from avaliacao.resultados import chamadas_no_dia, classificados

HOJE = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)


def modelo(identificador: str = "modelo-teste", **mudancas) -> ModeloAvaliado:
    padroes = {
        "nome": "Modelo de teste",
        "identificador": identificador,
        "provedor": "falso",
        "chamadas_por_dia": 10,
        "intervalo_segundos": 0.0,
    }
    return ModeloAvaliado(**{**padroes, **mudancas})


def rodar(exemplos, modelos, registro, *, respostas=None, **extras):
    """Executa com um cliente falso novo para cada modelo."""

    def construir(_modelo):
        return ClienteIAFalso(list(respostas) if respostas else [])

    return executar(
        exemplos,
        modelos,
        registro,
        construir=extras.pop("construir", construir),
        dormir=extras.pop("dormir", lambda _segundos: None),
        agora=extras.pop("agora", lambda: HOJE),
        **extras,
    )


def test_classifica_todos_os_exemplos(exemplos, registro):
    resumo = rodar(exemplos, [modelo()], registro)

    (item,) = resumo.por_modelo
    assert item.chamadas == 3
    assert item.classificadas == 3
    assert item.pendentes == 0
    assert len(registro.ler()) == 3


def test_todos_os_modelos_recebem_os_mesmos_exemplos(exemplos, registro):
    modelos = [modelo("um"), modelo("dois"), modelo("tres")]

    rodar(exemplos, modelos, registro)

    guardados = registro.ler()
    for identificador in ("um", "dois", "tres"):
        assert classificados(guardados, identificador) == {"M001", "M002", "M003"}


def test_para_na_cota_do_dia_e_diz_quanto_falta(exemplos, registro):
    """Com 20 por dia e 50 exemplos, o Gemini 3.8 Flash leva três dias."""
    resumo = rodar(exemplos, [modelo(chamadas_por_dia=2)], registro)

    (item,) = resumo.por_modelo
    assert item.chamadas == 2
    assert item.pendentes == 1
    assert "limite de 2 chamadas por dia" in item.motivo_da_parada


def test_a_execucao_seguinte_no_mesmo_dia_nao_chama_de_novo(exemplos, registro):
    escolhido = modelo(chamadas_por_dia=2)
    rodar(exemplos, [escolhido], registro)

    resumo = rodar(exemplos, [escolhido], registro)

    (item,) = resumo.por_modelo
    assert item.chamadas == 0
    assert "cota do dia esgotada" in item.motivo_da_parada
    assert len(registro.ler()) == 2


def test_retoma_no_dia_seguinte_de_onde_parou(exemplos, registro):
    escolhido = modelo(chamadas_por_dia=2)
    rodar(exemplos, [escolhido], registro)

    amanha = HOJE + timedelta(days=1)
    resumo = rodar(exemplos, [escolhido], registro, agora=lambda: amanha)

    (item,) = resumo.por_modelo
    assert item.chamadas == 1
    assert item.pendentes == 0
    # Nenhum exemplo foi chamado duas vezes.
    assert sorted(r.exemplo for r in registro.ler()) == ["M001", "M002", "M003"]


def test_nao_repete_o_que_ja_foi_classificado(exemplos, registro):
    rodar(exemplos, [modelo()], registro)

    resumo = rodar(
        exemplos, [modelo()], registro, agora=lambda: HOJE + timedelta(days=1)
    )

    (item,) = resumo.por_modelo
    assert item.chamadas == 0
    assert "todos os exemplos já foram classificados" in item.motivo_da_parada


@pytest.mark.parametrize(
    "falha",
    [
        RespostaInvalida("json torto"),
        APIIndisponivel("fora do ar"),
        TempoLimiteIA("tarde"),
    ],
)
def test_uma_falha_vira_registro_e_a_avaliacao_continua(exemplos, registro, falha):
    resumo = rodar(exemplos, [modelo()], registro, respostas=[falha])

    (item,) = resumo.por_modelo
    assert item.chamadas == 3
    assert item.falhas == 1
    assert item.classificadas == 2
    (primeiro,) = [r for r in registro.ler() if r.exemplo == "M001"]
    assert primeiro.classificou is False


def test_o_exemplo_que_falhou_volta_na_execucao_seguinte(exemplos, registro):
    rodar(exemplos, [modelo()], registro, respostas=[APIIndisponivel("fora do ar")])

    resumo = rodar(
        exemplos, [modelo()], registro, agora=lambda: HOJE + timedelta(days=1)
    )

    (item,) = resumo.por_modelo
    assert item.chamadas == 1
    assert classificados(registro.ler(), "modelo-teste") == {"M001", "M002", "M003"}


def test_a_falha_consome_a_cota_do_dia(exemplos, registro):
    """A cota é gasta ao chamar, mesmo quando a resposta não serve."""
    rodar(exemplos, [modelo()], registro, respostas=[APIIndisponivel("fora do ar")])

    assert chamadas_no_dia(registro.ler(), "modelo-teste", HOJE.date()) == 3


def test_desiste_do_modelo_depois_de_falhas_de_api_seguidas(registro):
    """Em geral é a cota que acabou; insistir só gastaria o resto."""
    oito = [
        Exemplo(
            f"M{numero:03d}", f"Mensagem {numero}.", Categoria.OUTROS, Prioridade.BAIXA
        )
        for numero in range(1, 9)
    ]
    falhas = [APIIndisponivel("cota") for _ in oito]

    resumo = rodar(oito, [modelo()], registro, respostas=falhas)

    (item,) = resumo.por_modelo
    assert item.chamadas == MAXIMO_FALHAS_SEGUIDAS
    assert "falhas de API seguidas" in item.motivo_da_parada


def test_json_invalido_nao_conta_como_falha_seguida_de_api(exemplos, registro):
    """Resposta torta é problema do modelo, não sinal de cota esgotada."""
    tortas = [RespostaInvalida("json torto") for _ in range(3)]

    resumo = rodar(exemplos, [modelo()], registro, respostas=tortas)

    (item,) = resumo.por_modelo
    assert item.chamadas == 3
    assert "falhas de API seguidas" not in item.motivo_da_parada


def test_espera_entre_as_chamadas_menos_antes_da_primeira(exemplos, registro):
    esperas: list[float] = []

    rodar(
        exemplos,
        [modelo(intervalo_segundos=4.0)],
        registro,
        dormir=esperas.append,
    )

    assert esperas == [4.0, 4.0]


def test_registra_os_tokens_de_quem_informa(exemplos, registro, cliente_com_tokens):
    rodar(
        exemplos,
        [modelo()],
        registro,
        construir=lambda _modelo: cliente_com_tokens([], tokens=(10, 4, 14)),
    )

    medidas = calcular_do_modelo("modelo-teste", exemplos, registro.ler())
    assert medidas.chamadas_com_tokens == 3
    assert medidas.tokens_total == 42


def test_sem_tokens_o_relatorio_nao_inventa_zero(exemplos, registro):
    rodar(exemplos, [modelo()], registro)

    medidas = calcular_do_modelo("modelo-teste", exemplos, registro.ler())
    assert medidas.chamadas_com_tokens == 0
    assert medidas.tokens_medio is None


def test_mede_o_tempo_de_cada_chamada(exemplos, registro):
    rodar(exemplos, [modelo()], registro)

    assert all(resultado.segundos >= 0 for resultado in registro.ler())


def test_o_calculo_fecha_com_o_que_o_cliente_falso_respondeu(
    exemplos, registro, classificacao
):
    """Ponta a ponta: as respostas do cliente falso viram taxas conferíveis."""
    respostas = [
        # M001 espera financeiro/alta: as duas certas.
        classificacao(Categoria.FINANCEIRO, Prioridade.ALTA),
        # M002 espera acesso_conta/media: categoria certa, prioridade errada.
        classificacao(Categoria.ACESSO_CONTA, Prioridade.BAIXA),
        # M003 espera outros/baixa: as duas erradas.
        classificacao(Categoria.FINANCEIRO, Prioridade.ALTA),
    ]

    rodar(exemplos, [modelo()], registro, respostas=respostas)

    medidas = calcular_do_modelo("modelo-teste", exemplos, registro.ler())
    assert medidas.categoria == Acerto(2, 3)
    assert medidas.prioridade == Acerto(1, 3)
    assert medidas.por_categoria[Categoria.FINANCEIRO] == Acerto(1, 1)
    assert medidas.por_categoria[Categoria.OUTROS] == Acerto(0, 1)
    assert medidas.por_prioridade[Prioridade.ALTA] == Acerto(1, 1)
    assert medidas.por_prioridade[Prioridade.BAIXA] == Acerto(0, 1)


def test_provedor_sem_chave_nao_derruba_os_outros_modelos(exemplos, registro):
    def construir(escolhido):
        if escolhido.identificador == "sem-chave":
            raise ProvedorIndisponivel("Defina NVIDIA_API_KEY no ambiente.")
        return ClienteIAFalso()

    resumo = rodar(
        exemplos,
        [modelo("sem-chave"), modelo("com-cliente")],
        registro,
        construir=construir,
    )

    primeiro, segundo = resumo.por_modelo
    assert primeiro.chamadas == 0
    assert "NVIDIA_API_KEY" in primeiro.motivo_da_parada
    assert segundo.classificadas == 3


def test_cota_do_dia_soma_prompts_mas_retomada_nao(exemplos, registro):
    from avaliacao.resultados import Resultado

    historico = [
        Resultado(
            "modelo-teste",
            f"antigo-{n}",
            HOJE,
            0.1,
            Categoria.OUTROS,
            Prioridade.MEDIA,
            versao_prompt="2",
        )
        for n in range(20)
    ]
    assert chamadas_no_dia(historico, "modelo-teste", HOJE.date()) == 20
    resumo = rodar(
        exemplos,
        [modelo(chamadas_por_dia=20)],
        registro,
        versao_prompt="3",
        historico_cota=historico,
    )
    assert resumo.chamadas == 0
    assert resumo.pendentes == 3
    assert "cota do dia esgotada" in resumo.por_modelo[0].motivo_da_parada
    assert classificados(historico, "modelo-teste", "3") == set()


def test_rodada_das_mensagens_grava_a_resposta_sugerida(exemplos, registro):
    """O texto sugerido é o único lugar onde a política inventada aparece.

    Acerto de categoria não enxerga uma resposta que afirma política que regra
    nenhuma sustenta, e reler o texto depois da rodada não gasta chamada.
    """
    rodar(exemplos, [modelo()], registro)

    gravados = registro.ler()
    assert gravados
    assert all(r.pergunta is None for r in gravados)
    assert {r.resposta_sugerida for r in gravados} == {
        RESPOSTA_PADRAO.resposta_sugerida
    }
    linhas = registro.caminho.read_text("utf-8").splitlines()
    bruto = [json.loads(linha) for linha in linhas]
    assert all(
        d["resposta_sugerida"] == RESPOSTA_PADRAO.resposta_sugerida for d in bruto
    )
    # A sondagem tem campos próprios; a rodada das mensagens não os grava.
    assert all("pergunta" not in d and "regras_usadas" not in d for d in bruto)


def test_falha_grava_a_linha_sem_resposta_sugerida(exemplos, registro):
    rodar(exemplos, [modelo()], registro, respostas=[APIIndisponivel("fora do ar")])

    primeiro, *_ = registro.ler()
    assert primeiro.erro is not None
    assert primeiro.resposta_sugerida is None
