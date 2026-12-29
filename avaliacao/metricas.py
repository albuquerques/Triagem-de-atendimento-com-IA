"""Taxas de acerto, tempo e tokens por modelo.

Toda taxa anda junto do seu denominador: com 50 exemplos divididos em cinco
categorias e três prioridades, uma porcentagem sozinha esconde que a conta pode
ter saído de três exemplos. O denominador de cada categoria é o número de
exemplos cujo rótulo é aquela categoria, entre os que o modelo já tentou.

Uma chamada que falhou conta no denominador e nunca como acerto: o modelo teve a
sua vez naquele exemplo e não produziu classificação.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from app.formatos import Categoria, Prioridade
from avaliacao.exemplos import Exemplo
from avaliacao.resultados import Resultado, vigentes


@dataclass(frozen=True)
class Acerto:
    """Acertos sobre tentativas, com a taxa só quando há o que dividir."""

    acertos: int = 0
    total: int = 0

    @property
    def taxa(self) -> float | None:
        return self.acertos / self.total if self.total else None


@dataclass(frozen=True)
class MetricasDoModelo:
    """Resumo de um modelo sobre os exemplos que ele já tentou."""

    modelo: str
    tentados: int = 0
    falhas: int = 0
    pendentes: int = 0
    categoria: Acerto = field(default_factory=Acerto)
    prioridade: Acerto = field(default_factory=Acerto)
    por_categoria: dict[Categoria, Acerto] = field(default_factory=dict)
    por_prioridade: dict[Prioridade, Acerto] = field(default_factory=dict)
    segundos_total: float = 0.0
    tokens_entrada: int = 0
    tokens_saida: int = 0
    tokens_total: int = 0
    chamadas_com_tokens: int = 0

    @property
    def classificados(self) -> int:
        return self.tentados - self.falhas

    @property
    def segundos_medio(self) -> float | None:
        return self.segundos_total / self.tentados if self.tentados else None

    @property
    def tokens_medio(self) -> float | None:
        if not self.chamadas_com_tokens:
            return None
        return self.tokens_total / self.chamadas_com_tokens


def _contar(pares: Iterable[tuple[bool, object]]) -> dict[object, Acerto]:
    parciais: dict[object, list[int]] = {}
    for acertou, esperado in pares:
        soma = parciais.setdefault(esperado, [0, 0])
        soma[0] += int(acertou)
        soma[1] += 1
    return {
        esperado: Acerto(acertos, total)
        for esperado, (acertos, total) in parciais.items()
    }


def calcular_do_modelo(
    modelo: str,
    exemplos: Sequence[Exemplo],
    resultados: Iterable[Resultado],
    versao_prompt: str = "2",
) -> MetricasDoModelo:
    """Resume um modelo a partir do último resultado de cada exemplo."""
    gabarito = {exemplo.id: exemplo for exemplo in exemplos}
    # Um resultado de exemplo que saiu do CSV fica de fora: o gabarito dele não
    # existe mais e contá-lo distorceria o denominador.
    do_modelo = [
        resultado
        for resultado in vigentes(resultados)
        if resultado.modelo == modelo
        and resultado.versao_prompt == versao_prompt
        and resultado.exemplo in gabarito
    ]

    acertos_categoria = 0
    acertos_prioridade = 0
    falhas = 0
    segundos = 0.0
    entrada = saida = total = com_tokens = 0
    pares_categoria: list[tuple[bool, object]] = []
    pares_prioridade: list[tuple[bool, object]] = []

    for resultado in do_modelo:
        esperado = gabarito[resultado.exemplo]
        segundos += resultado.segundos

        if resultado.tokens_total is not None:
            com_tokens += 1
            entrada += resultado.tokens_entrada or 0
            saida += resultado.tokens_saida or 0
            total += resultado.tokens_total

        if not resultado.classificou:
            falhas += 1

        # A falha entra nos pares com acerto falso: o exemplo foi tentado.
        certa = resultado.categoria == esperado.categoria
        certo_grau = resultado.prioridade == esperado.prioridade
        acertos_categoria += int(certa)
        acertos_prioridade += int(certo_grau)
        pares_categoria.append((certa, esperado.categoria))
        pares_prioridade.append((certo_grau, esperado.prioridade))

    tentados = len(do_modelo)
    return MetricasDoModelo(
        modelo=modelo,
        tentados=tentados,
        falhas=falhas,
        pendentes=len(exemplos) - len({r.exemplo for r in do_modelo if r.classificou}),
        categoria=Acerto(acertos_categoria, tentados),
        prioridade=Acerto(acertos_prioridade, tentados),
        por_categoria=_ordenar(_contar(pares_categoria), Categoria),
        por_prioridade=_ordenar(_contar(pares_prioridade), Prioridade),
        segundos_total=segundos,
        tokens_entrada=entrada,
        tokens_saida=saida,
        tokens_total=total,
        chamadas_com_tokens=com_tokens,
    )


def _ordenar(contagem: dict[object, Acerto], valores) -> dict:
    """Todos os rótulos na ordem do enum, inclusive os sem exemplo.

    Um rótulo sem exemplo aparece como `0/0`, que diz que o conjunto não cobre
    aquele caso — informação diferente de uma taxa baixa.
    """
    return {valor: contagem.get(valor, Acerto()) for valor in valores}


def calcular(
    modelos: Sequence[str],
    exemplos: Sequence[Exemplo],
    resultados: Iterable[Resultado],
    versao_prompt: str = "2",
) -> list[MetricasDoModelo]:
    """Resume cada modelo na ordem pedida, sobre os mesmos exemplos."""
    guardados = list(resultados)
    return [
        calcular_do_modelo(modelo, exemplos, guardados, versao_prompt)
        for modelo in modelos
    ]
