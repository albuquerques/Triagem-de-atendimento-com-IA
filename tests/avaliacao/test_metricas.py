"""Cálculo das taxas de acerto, do tempo e dos tokens.

É o que a T12 pede que o Pytest verifique. Os casos abaixo fixam as regras que
o relatório depende: o denominador de cada rótulo, a falha que nunca vira
acerto, a repetição que vale pela última tentativa e a soma de tokens só sobre
as chamadas que informaram contagem.
"""

from datetime import UTC, datetime, timedelta

from app.formatos import Categoria, Prioridade
from avaliacao.metricas import Acerto, calcular, calcular_do_modelo
from avaliacao.resultados import Resultado

MODELO = "gemini-3.8-flash"
QUANDO = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)


def resultado(
    exemplo: str,
    categoria: Categoria | None,
    prioridade: Prioridade | None,
    *,
    modelo: str = MODELO,
    erro: str | None = None,
    segundos: float = 1.0,
    tokens: tuple[int, int, int] | None = None,
    momento: datetime = QUANDO,
) -> Resultado:
    entrada, saida, total = tokens or (None, None, None)
    return Resultado(
        modelo=modelo,
        exemplo=exemplo,
        momento=momento,
        segundos=segundos,
        categoria=categoria,
        prioridade=prioridade,
        erro=erro,
        tokens_entrada=entrada,
        tokens_saida=saida,
        tokens_total=total,
    )


def test_acerto_sem_tentativa_nao_tem_taxa():
    """Zero sobre zero não é zero por cento: é ausência de medida."""
    assert Acerto().taxa is None
    assert Acerto(0, 4).taxa == 0.0
    assert Acerto(2, 4).taxa == 0.5


def test_conta_acerto_de_categoria_e_de_prioridade_em_separado(exemplos):
    guardados = [
        # Categoria certa, prioridade errada.
        resultado("M001", Categoria.FINANCEIRO, Prioridade.BAIXA),
        # As duas certas.
        resultado("M002", Categoria.ACESSO_CONTA, Prioridade.MEDIA),
        # As duas erradas.
        resultado("M003", Categoria.FINANCEIRO, Prioridade.ALTA),
    ]

    medidas = calcular_do_modelo(MODELO, exemplos, guardados)

    assert medidas.categoria == Acerto(2, 3)
    assert medidas.prioridade == Acerto(1, 3)


def test_cada_rotulo_traz_o_seu_denominador(exemplos):
    guardados = [
        resultado("M001", Categoria.FINANCEIRO, Prioridade.ALTA),
        resultado("M002", Categoria.FINANCEIRO, Prioridade.MEDIA),
        resultado("M003", Categoria.OUTROS, Prioridade.BAIXA),
    ]

    medidas = calcular_do_modelo(MODELO, exemplos, guardados)

    assert medidas.por_categoria[Categoria.FINANCEIRO] == Acerto(1, 1)
    assert medidas.por_categoria[Categoria.ACESSO_CONTA] == Acerto(0, 1)
    assert medidas.por_categoria[Categoria.OUTROS] == Acerto(1, 1)
    assert medidas.por_prioridade[Prioridade.ALTA] == Acerto(1, 1)


def test_rotulo_sem_exemplo_aparece_como_zero_sobre_zero(exemplos):
    """Distingue `o conjunto não cobre isso` de `o modelo errou tudo`."""
    guardados = [resultado("M001", Categoria.FINANCEIRO, Prioridade.ALTA)]

    medidas = calcular_do_modelo(MODELO, exemplos, guardados)

    assert medidas.por_categoria[Categoria.CANCELAMENTO] == Acerto(0, 0)
    assert medidas.por_categoria[Categoria.CANCELAMENTO].taxa is None


def test_falha_entra_no_denominador_e_nunca_como_acerto(exemplos):
    guardados = [
        resultado("M001", Categoria.FINANCEIRO, Prioridade.ALTA),
        resultado("M002", None, None, erro="api_indisponivel: cota"),
    ]

    medidas = calcular_do_modelo(MODELO, exemplos, guardados)

    assert medidas.tentados == 2
    assert medidas.falhas == 1
    assert medidas.classificados == 1
    assert medidas.categoria == Acerto(1, 2)
    assert medidas.por_categoria[Categoria.ACESSO_CONTA] == Acerto(0, 1)


def test_a_repeticao_vale_pela_ultima_tentativa(exemplos):
    guardados = [
        resultado("M001", None, None, erro="api_indisponivel: cota"),
        resultado(
            "M001",
            Categoria.FINANCEIRO,
            Prioridade.ALTA,
            momento=QUANDO + timedelta(days=1),
        ),
    ]

    medidas = calcular_do_modelo(MODELO, exemplos, guardados)

    assert medidas.tentados == 1
    assert medidas.falhas == 0
    assert medidas.categoria == Acerto(1, 1)


def test_conta_quantos_exemplos_ainda_faltam(exemplos):
    guardados = [
        resultado("M001", Categoria.FINANCEIRO, Prioridade.ALTA),
        resultado("M002", None, None, erro="api_indisponivel: cota"),
    ]

    medidas = calcular_do_modelo(MODELO, exemplos, guardados)

    # O que falhou volta para a fila, então pendem M002 e M003.
    assert medidas.pendentes == 2


def test_ignora_resultado_de_exemplo_que_saiu_do_conjunto(exemplos):
    guardados = [
        resultado("M001", Categoria.FINANCEIRO, Prioridade.ALTA),
        resultado("M999", Categoria.OUTROS, Prioridade.BAIXA),
    ]

    medidas = calcular_do_modelo(MODELO, exemplos, guardados)

    assert medidas.tentados == 1


def test_ignora_resultado_de_outro_modelo(exemplos):
    guardados = [
        resultado("M001", Categoria.FINANCEIRO, Prioridade.ALTA),
        resultado("M002", Categoria.ACESSO_CONTA, Prioridade.MEDIA, modelo="outro"),
    ]

    assert calcular_do_modelo(MODELO, exemplos, guardados).tentados == 1


def test_soma_tempo_total_e_medio(exemplos):
    guardados = [
        resultado("M001", Categoria.FINANCEIRO, Prioridade.ALTA, segundos=1.0),
        resultado("M002", Categoria.ACESSO_CONTA, Prioridade.MEDIA, segundos=3.0),
    ]

    medidas = calcular_do_modelo(MODELO, exemplos, guardados)

    assert medidas.segundos_total == 4.0
    assert medidas.segundos_medio == 2.0


def test_tempo_medio_nao_existe_sem_tentativa(exemplos):
    assert calcular_do_modelo(MODELO, exemplos, []).segundos_medio is None


def test_soma_tokens_so_de_quem_informou(exemplos):
    """O cliente falso não informa tokens; somar zero inventaria uma medida."""
    guardados = [
        resultado("M001", Categoria.FINANCEIRO, Prioridade.ALTA, tokens=(10, 4, 14)),
        resultado("M002", Categoria.ACESSO_CONTA, Prioridade.MEDIA, tokens=(20, 6, 26)),
        resultado("M003", Categoria.OUTROS, Prioridade.BAIXA),
    ]

    medidas = calcular_do_modelo(MODELO, exemplos, guardados)

    assert medidas.chamadas_com_tokens == 2
    assert medidas.tokens_entrada == 30
    assert medidas.tokens_saida == 10
    assert medidas.tokens_total == 40
    assert medidas.tokens_medio == 20.0


def test_sem_token_nenhum_a_media_nao_existe(exemplos):
    guardados = [resultado("M001", Categoria.FINANCEIRO, Prioridade.ALTA)]

    assert calcular_do_modelo(MODELO, exemplos, guardados).tokens_medio is None


def test_modelo_sem_resultado_vem_zerado(exemplos):
    medidas = calcular_do_modelo(MODELO, exemplos, [])

    assert medidas.tentados == 0
    assert medidas.pendentes == len(exemplos)
    assert medidas.categoria.taxa is None


def test_calcular_respeita_a_ordem_dos_modelos(exemplos):
    guardados = [
        resultado("M001", Categoria.FINANCEIRO, Prioridade.ALTA, modelo="um"),
        resultado("M002", Categoria.ACESSO_CONTA, Prioridade.MEDIA, modelo="dois"),
    ]

    medidas = calcular(["dois", "um"], exemplos, guardados)

    assert [medida.modelo for medida in medidas] == ["dois", "um"]
    assert medidas[0].tentados == medidas[1].tentados == 1


def test_calcular_aceita_um_iterador_so_uma_vez(exemplos):
    """Os resultados chegam de uma leitura; consumi-los no primeiro modelo
    deixaria os demais zerados."""
    guardados = iter(
        [resultado("M001", Categoria.FINANCEIRO, Prioridade.ALTA, modelo="um")]
    )

    medidas = calcular(["um", "dois"], exemplos, guardados)

    assert medidas[0].tentados == 1
    assert medidas[1].tentados == 0
