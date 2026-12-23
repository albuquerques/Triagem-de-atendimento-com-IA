"""Relatório em texto do comparativo.

Cada taxa vem escrita como `acertos/total`, com a porcentagem ao lado. Um rótulo
sem exemplo aparece como `0/0 —`, que diz que o conjunto não cobre aquele caso,
e não que o modelo errou tudo.
"""

from collections.abc import Sequence

from app.formatos import Categoria, Prioridade
from avaliacao.execucao import ResumoDaExecucao
from avaliacao.metricas import Acerto, MetricasDoModelo
from avaliacao.modelos import ModeloAvaliado

SEM_VALOR = "—"

ROTULOS_DE_CATEGORIA = {
    Categoria.FINANCEIRO: "Financeiro",
    Categoria.ACESSO_CONTA: "Acesso à conta",
    Categoria.CANCELAMENTO: "Cancelamento",
    Categoria.PROBLEMA_TECNICO: "Problema técnico",
    Categoria.OUTROS: "Outros",
}
ROTULOS_DE_PRIORIDADE = {
    Prioridade.ALTA: "Alta",
    Prioridade.MEDIA: "Média",
    Prioridade.BAIXA: "Baixa",
}


def formatar_acerto(acerto: Acerto) -> str:
    """`acertos/total` com a porcentagem, ou só a fração quando não há divisão."""
    if acerto.taxa is None:
        return f"{acerto.acertos}/{acerto.total} {SEM_VALOR}"
    return f"{acerto.acertos}/{acerto.total} ({acerto.taxa:.0%})"


def _linha(rotulo: str, valor: str, largura: int = 22) -> str:
    return f"  {rotulo.ljust(largura)} {valor}"


def _tempo(metricas: MetricasDoModelo) -> str:
    if metricas.segundos_medio is None:
        return SEM_VALOR
    return (
        f"{metricas.segundos_total:.1f} s no total, "
        f"{metricas.segundos_medio:.2f} s por chamada"
    )


def _tokens(metricas: MetricasDoModelo) -> str:
    if not metricas.chamadas_com_tokens:
        return f"{SEM_VALOR} (o cliente não informa tokens)"
    return (
        f"{metricas.tokens_total} no total "
        f"({metricas.tokens_entrada} de entrada, {metricas.tokens_saida} de saída), "
        f"{metricas.tokens_medio:.0f} por chamada em "
        f"{metricas.chamadas_com_tokens} chamada(s)"
    )


def _bloco_do_modelo(metricas: MetricasDoModelo, nome: str) -> list[str]:
    linhas = [
        f"{nome}  [{metricas.modelo}]",
        _linha("Exemplos tentados", str(metricas.tentados)),
        _linha(
            "Classificados",
            f"{metricas.classificados} ({metricas.falhas} falha(s) de chamada)",
        ),
        _linha("Ainda pendentes", str(metricas.pendentes)),
        _linha("Acerto de categoria", formatar_acerto(metricas.categoria)),
        _linha("Acerto de prioridade", formatar_acerto(metricas.prioridade)),
        _linha("Tempo", _tempo(metricas)),
        _linha("Tokens", _tokens(metricas)),
        "  Por categoria:",
    ]
    linhas += [
        _linha(f"  {ROTULOS_DE_CATEGORIA[valor]}", formatar_acerto(acerto))
        for valor, acerto in metricas.por_categoria.items()
    ]
    linhas.append("  Por prioridade:")
    linhas += [
        _linha(f"  {ROTULOS_DE_PRIORIDADE[valor]}", formatar_acerto(acerto))
        for valor, acerto in metricas.por_prioridade.items()
    ]
    return linhas


def montar_relatorio(
    metricas: Sequence[MetricasDoModelo],
    modelos: Sequence[ModeloAvaliado],
    total_de_exemplos: int,
) -> str:
    """Texto do comparativo, um bloco por modelo, sobre os mesmos exemplos."""
    nomes = {modelo.identificador: modelo.nome for modelo in modelos}
    linhas = [
        "Avaliação dos modelos de classificação",
        f"{total_de_exemplos} exemplo(s) rotulado(s), os mesmos para todos os modelos.",
        "",
    ]

    for medida in metricas:
        linhas += _bloco_do_modelo(medida, nomes.get(medida.modelo, medida.modelo))
        linhas.append("")

    if all(medida.tentados == 0 for medida in metricas):
        linhas.append("Nenhuma chamada registrada ainda.")

    return "\n".join(linhas).rstrip() + "\n"


def montar_resumo_da_execucao(resumo: ResumoDaExecucao) -> str:
    """O que esta execução fez, antes do comparativo acumulado."""
    linhas = ["Execução de hoje"]

    for item in resumo.por_modelo:
        feito = (
            f"{item.chamadas} chamada(s), {item.classificadas} classificada(s), "
            f"{item.falhas} falha(s)"
        )
        linhas.append(_linha(item.modelo.nome, feito, largura=24))
        if item.motivo_da_parada:
            linhas.append(_linha("", f"↳ {item.motivo_da_parada}", largura=24))
        if item.pendentes:
            linhas.append(
                _linha("", f"↳ faltam {item.pendentes} exemplo(s)", largura=24)
            )

    if not resumo.chamadas:
        linhas.append("  Nenhuma chamada foi feita nesta execução.")

    return "\n".join(linhas) + "\n"
