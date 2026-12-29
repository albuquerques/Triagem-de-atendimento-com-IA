from datetime import UTC, datetime

from app.conhecimento.busca import ArtigoEncontrado
from app.formatos import Categoria, Prioridade
from app.ia.falso import ClienteIAFalso
from avaliacao.busca import medir_busca_registrada, medir_uso
from avaliacao.execucao import executar
from avaliacao.exemplos import Exemplo
from avaliacao.metricas import Acerto, calcular_do_modelo
from avaliacao.modelos import ModeloAvaliado
from avaliacao.resultados import Resultado


def test_versoes_e_regra_usada_medidas_separadamente(registro):
    exemplos = [
        Exemplo("M001", "Cobrança em dobro", Categoria.FINANCEIRO, Prioridade.ALTA)
    ]
    modelo = ModeloAvaliado("Falso", "falso", "falso", 10, 0)
    antigo = Resultado(
        "falso", "M001", datetime.now(UTC), 0.1, Categoria.FINANCEIRO, Prioridade.ALTA
    )
    registro.anotar(antigo)

    def buscar(_mensagem):
        return (
            [
                ArtigoEncontrado(1, "Cobrança", "Verificar cobrança"),
                ArtigoEncontrado(2, "Outra", "Outra regra"),
            ],
            {1: "cobranca", 2: "outra"},
        )

    resumo = executar(
        exemplos,
        [modelo],
        registro,
        construir=lambda _: ClienteIAFalso(),
        versao_prompt="3",
        buscar=buscar,
        dormir=lambda _: None,
    )
    assert resumo.chamadas == 1
    assert calcular_do_modelo(
        "falso", exemplos, registro.ler(), "2"
    ).categoria == Acerto(1, 1)
    assert calcular_do_modelo(
        "falso", exemplos, registro.ler(), "3"
    ).categoria == Acerto(0, 1)
    assert medir_busca_registrada(
        exemplos, {"M001": {"cobranca"}}, registro.ler(), "falso"
    ) == Acerto(1, 1)
    assert medir_uso(
        exemplos, {"M001": {"cobranca"}}, registro.ler(), "falso"
    ) == Acerto(1, 1)
