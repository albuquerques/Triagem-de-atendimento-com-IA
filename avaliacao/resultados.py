"""Registro das chamadas, em JSONL, para salvar na hora e retomar depois.

Cada chamada vira uma linha gravada e descarregada no disco assim que a resposta
chega. Com 20 chamadas por dia no Gemini 3.8 Flash, os 50 exemplos levam três
dias: o que já foi medido não pode depender de o processo chegar ao fim.

Uma linha por chamada, e não por exemplo: uma falha de rede fica registrada,
conta no limite do dia e continua à vista no relatório, enquanto o exemplo volta
para a fila da próxima execução.
"""

import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from app.formatos import Categoria, Prioridade

CAMINHO_PADRAO = Path(__file__).resolve().parent / "resultados.jsonl"


@dataclass(frozen=True)
class Resultado:
    """O que uma chamada a um modelo produziu para um exemplo."""

    modelo: str
    exemplo: str
    momento: datetime
    segundos: float
    categoria: Categoria | None = None
    prioridade: Prioridade | None = None
    erro: str | None = None
    tokens_entrada: int | None = None
    tokens_saida: int | None = None
    tokens_total: int | None = None
    versao_prompt: str = "2"
    artigos_oferecidos: tuple[str, ...] = ()
    artigos_usados: tuple[str, ...] = ()
    pergunta: str | None = None
    regras_oferecidas: tuple[dict[str, str], ...] = ()
    regras_usadas: tuple[dict[str, str], ...] = ()
    resposta_sugerida: str | None = None

    @property
    def classificou(self) -> bool:
        return self.erro is None

    def em_json(self) -> dict[str, object]:
        dados = {
            "modelo": self.modelo,
            "exemplo": self.exemplo,
            "momento": self.momento.isoformat(),
            "segundos": round(self.segundos, 6),
            "categoria": self.categoria.value if self.categoria else None,
            "prioridade": self.prioridade.value if self.prioridade else None,
            "erro": self.erro,
            "tokens_entrada": self.tokens_entrada,
            "tokens_saida": self.tokens_saida,
            "tokens_total": self.tokens_total,
            "versao_prompt": self.versao_prompt,
            "artigos_oferecidos": self.artigos_oferecidos,
            "artigos_usados": self.artigos_usados,
            # Desde a rodada do prompt 4, a rodada das 50 mensagens também grava
            # o texto sugerido: é nele que mora o defeito que acerto de
            # categoria não enxerga, e relê-lo depois não gasta chamada nenhuma.
            "resposta_sugerida": self.resposta_sugerida,
        }
        if self.pergunta is not None:
            dados.update(
                pergunta=self.pergunta,
                regras_oferecidas=self.regras_oferecidas,
                regras_usadas=self.regras_usadas,
            )
        return dados


class RegistroCorrompido(Exception):
    """Uma linha do arquivo não pôde ser lida; apagá-la devolve o registro."""


def _de_json(dados: dict[str, object]) -> Resultado:
    categoria = dados.get("categoria")
    prioridade = dados.get("prioridade")

    return Resultado(
        modelo=str(dados["modelo"]),
        exemplo=str(dados["exemplo"]),
        momento=datetime.fromisoformat(str(dados["momento"])),
        segundos=float(dados["segundos"]),  # type: ignore[arg-type]
        categoria=Categoria(categoria) if categoria else None,
        prioridade=Prioridade(prioridade) if prioridade else None,
        erro=str(dados["erro"]) if dados.get("erro") else None,
        tokens_entrada=_inteiro(dados.get("tokens_entrada")),
        tokens_saida=_inteiro(dados.get("tokens_saida")),
        tokens_total=_inteiro(dados.get("tokens_total")),
        versao_prompt=str(dados.get("versao_prompt", "2")),
        artigos_oferecidos=tuple(dados.get("artigos_oferecidos") or ()),
        artigos_usados=tuple(dados.get("artigos_usados") or ()),
        pergunta=str(dados["pergunta"]) if dados.get("pergunta") is not None else None,
        regras_oferecidas=tuple(dados.get("regras_oferecidas") or ()),
        regras_usadas=tuple(dados.get("regras_usadas") or ()),
        resposta_sugerida=(
            str(dados["resposta_sugerida"])
            if dados.get("resposta_sugerida") is not None
            else None
        ),
    )


def _inteiro(valor: object) -> int | None:
    return None if valor is None else int(valor)  # type: ignore[arg-type]


class Registro:
    """Arquivo JSONL de resultados, aberto só o tempo de cada escrita."""

    def __init__(self, caminho: Path | str = CAMINHO_PADRAO) -> None:
        self.caminho = Path(caminho)

    def ler(self) -> list[Resultado]:
        if not self.caminho.exists():
            return []

        lidos: list[Resultado] = []
        with self.caminho.open(encoding="utf-8") as aberto:
            for numero, linha in enumerate(aberto, start=1):
                if not linha.strip():
                    continue
                try:
                    lidos.append(_de_json(json.loads(linha)))
                except (ValueError, KeyError, TypeError) as erro:
                    raise RegistroCorrompido(
                        f"Linha {numero} de {self.caminho} não pôde ser lida: {erro}"
                    ) from None
        return lidos

    def anotar(self, resultado: Resultado) -> None:
        """Acrescenta o resultado e descarrega no disco antes de seguir.

        A próxima chamada só começa depois disso, então uma interrupção perde no
        máximo a chamada em curso.
        """
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        linha = json.dumps(resultado.em_json(), ensure_ascii=False)
        with self.caminho.open("a", encoding="utf-8") as aberto:
            aberto.write(f"{linha}\n")
            aberto.flush()


def classificados(
    resultados: Iterable[Resultado], modelo: str, versao_prompt: str = "2"
) -> set[str]:
    """Exemplos que o modelo já classificou, e que a retomada pode pular.

    Uma falha não entra: o exemplo volta para a fila da execução seguinte.
    """
    return {
        resultado.exemplo
        for resultado in resultados
        if resultado.modelo == modelo
        and resultado.versao_prompt == versao_prompt
        and resultado.classificou
    }


def chamadas_no_dia(resultados: Iterable[Resultado], modelo: str, dia: date) -> int:
    """Chamadas que o modelo fez no dia, para respeitar a cota gratuita.

    Conta falhas e ambas as versões do prompt: a cota pertence ao modelo,
    não ao arquivo de resultados nem à versão do prompt.
    """
    return sum(
        1
        for resultado in resultados
        if resultado.modelo == modelo
        and resultado.momento.astimezone(UTC).date() == dia
    )


def vigentes(resultados: Iterable[Resultado]) -> Iterator[Resultado]:
    """O último resultado de cada par modelo e exemplo.

    Um exemplo que falhou e foi refeito aparece duas vezes no arquivo; para as
    taxas de acerto vale a última tentativa, e não a falha já superada.
    """
    ultimos: dict[tuple[str, str, str], Resultado] = {}
    for resultado in resultados:
        ultimos[(resultado.modelo, resultado.versao_prompt, resultado.exemplo)] = (
            resultado
        )
    return iter(ultimos.values())
