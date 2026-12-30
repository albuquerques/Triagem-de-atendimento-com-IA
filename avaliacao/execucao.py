"""Laço de chamadas: respeita a cota do dia, grava na hora e retoma depois.

Cada modelo recebe os mesmos exemplos, na mesma ordem. O que já foi
classificado é pulado; o que falhou volta para a fila. Quando a cota do dia
acaba, a execução termina sem erro e diz quanto falta para o dia seguinte.
"""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from app.conhecimento.busca import ArtigoEncontrado
from app.ia.contrato import APIIndisponivel, ClienteIA, RespostaInvalida
from avaliacao.exemplos import Exemplo
from avaliacao.modelos import (
    CriadorDeCliente,
    ModeloAvaliado,
    ProvedorIndisponivel,
    criar_cliente,
)
from avaliacao.resultados import Registro, Resultado, chamadas_no_dia, classificados

TIMEOUT_PADRAO_SEGUNDOS = 60.0
# Depois de três falhas de API seguidas, insistir só gasta cota: normalmente é a
# cota do dia que acabou, e o erro chega como indisponibilidade.
MAXIMO_FALHAS_SEGUIDAS = 3
BuscaParaAvaliacao = Callable[[str], tuple[list[ArtigoEncontrado], dict[int, str]]]


@dataclass
class ResumoDoModelo:
    """O que a execução de hoje fez com um modelo."""

    modelo: ModeloAvaliado
    chamadas: int = 0
    classificadas: int = 0
    falhas: int = 0
    pendentes: int = 0
    motivo_da_parada: str = ""


@dataclass
class ResumoDaExecucao:
    por_modelo: list[ResumoDoModelo] = field(default_factory=list)

    @property
    def chamadas(self) -> int:
        return sum(resumo.chamadas for resumo in self.por_modelo)

    @property
    def pendentes(self) -> int:
        return sum(resumo.pendentes for resumo in self.por_modelo)


def _uso_de_tokens(cliente: ClienteIA) -> tuple[int | None, int | None, int | None]:
    """Lê os tokens da última chamada, quando o cliente os publica.

    O cliente falso não publica, e nesse caso o relatório mostra que não há
    contagem em vez de somar zero.
    """
    uso = getattr(cliente, "ultimo_uso_tokens", None)
    if uso is None:
        return None, None, None
    return (
        getattr(uso, "entrada", None),
        getattr(uso, "saida", None),
        getattr(uso, "total", None),
    )


def _chamar(
    cliente: ClienteIA,
    exemplo: Exemplo,
    modelo: ModeloAvaliado,
    timeout: float,
    agora: Callable[[], datetime],
    versao_prompt: str = "2",
    buscar: BuscaParaAvaliacao | None = None,
) -> Resultado:
    """Faz uma chamada e devolve o resultado, com erro em vez de exceção.

    Uma falha de um exemplo não derruba a avaliação inteira: ela vira um
    registro, entra na conta do dia e aparece no relatório.
    """
    comeco = time.monotonic()
    erro: str | None = None
    classificacao = None
    artigos, chaves = buscar(exemplo.mensagem) if buscar is not None else ([], {})

    try:
        classificacao = cliente.classificar(
            exemplo.mensagem, timeout_segundos=timeout, artigos=artigos
        )
    except RespostaInvalida as falha:
        erro = f"resposta_invalida: {falha}"
    except APIIndisponivel as falha:
        erro = f"api_indisponivel: {falha}"
        if falha.codigo_http is not None:
            erro += f" HTTP {falha.codigo_http} {falha.status_provedor}"

    entrada, saida, total = _uso_de_tokens(cliente)
    return Resultado(
        modelo=modelo.identificador,
        exemplo=exemplo.id,
        momento=agora(),
        segundos=time.monotonic() - comeco,
        categoria=classificacao.categoria if classificacao else None,
        prioridade=classificacao.prioridade if classificacao else None,
        erro=erro,
        tokens_entrada=entrada,
        tokens_saida=saida,
        tokens_total=total,
        versao_prompt=versao_prompt,
        artigos_oferecidos=tuple(chaves[a.id] for a in artigos),
        artigos_usados=tuple(
            chaves[i] for i in classificacao.artigos_usados if i in chaves
        )
        if classificacao
        else (),
        resposta_sugerida=classificacao.resposta_sugerida if classificacao else None,
    )


def _executar_modelo(
    modelo: ModeloAvaliado,
    exemplos: Sequence[Exemplo],
    registro: Registro,
    construir: CriadorDeCliente,
    *,
    timeout: float,
    dormir: Callable[[float], None],
    agora: Callable[[], datetime],
    hoje: date,
    versao_prompt: str,
    buscar: BuscaParaAvaliacao | None,
    historico_cota: Sequence[Resultado],
) -> ResumoDoModelo:
    resumo = ResumoDoModelo(modelo=modelo)
    ja_feitos = classificados(registro.ler(), modelo.identificador, versao_prompt)
    faltando = [exemplo for exemplo in exemplos if exemplo.id not in ja_feitos]
    resumo.pendentes = len(faltando)

    if not faltando:
        resumo.motivo_da_parada = "todos os exemplos já foram classificados"
        return resumo

    gastas = chamadas_no_dia(
        [*registro.ler(), *historico_cota], modelo.identificador, hoje
    )
    disponiveis = modelo.chamadas_por_dia - gastas
    if disponiveis <= 0:
        resumo.motivo_da_parada = (
            f"cota do dia esgotada ({gastas}/{modelo.chamadas_por_dia} chamadas)"
        )
        return resumo

    try:
        cliente = construir(modelo)
    except ProvedorIndisponivel as falha:
        resumo.motivo_da_parada = str(falha)
        return resumo

    seguidas = 0
    for posicao, exemplo in enumerate(faltando[:disponiveis]):
        # A espera fica entre os inícios de duas chamadas, não antes da primeira.
        if posicao and modelo.intervalo_segundos > 0:
            dormir(modelo.intervalo_segundos)

        resultado = _chamar(
            cliente, exemplo, modelo, timeout, agora, versao_prompt, buscar
        )
        registro.anotar(resultado)
        resumo.chamadas += 1

        if resultado.classificou:
            resumo.classificadas += 1
            resumo.pendentes -= 1
            seguidas = 0
            continue

        resumo.falhas += 1
        seguidas = seguidas + 1 if resultado.erro and "api_" in resultado.erro else 0
        if seguidas >= MAXIMO_FALHAS_SEGUIDAS:
            resumo.motivo_da_parada = (
                f"{seguidas} falhas de API seguidas; o resto fica para a próxima "
                "execução"
            )
            return resumo

    if resumo.pendentes:
        resumo.motivo_da_parada = (
            f"limite de {modelo.chamadas_por_dia} chamadas por dia alcançado"
        )
    else:
        resumo.motivo_da_parada = "todos os exemplos foram classificados"
    return resumo


def executar(
    exemplos: Sequence[Exemplo],
    modelos: Sequence[ModeloAvaliado],
    registro: Registro,
    *,
    construir: CriadorDeCliente = criar_cliente,
    timeout: float = TIMEOUT_PADRAO_SEGUNDOS,
    dormir: Callable[[float], None] = time.sleep,
    agora: Callable[[], datetime] = lambda: datetime.now(UTC),
    versao_prompt: str = "2",
    buscar: BuscaParaAvaliacao | None = None,
    historico_cota: Sequence[Resultado] = (),
) -> ResumoDaExecucao:
    """Roda a rodada de hoje para cada modelo, na ordem informada."""
    hoje = agora().astimezone(UTC).date()
    return ResumoDaExecucao(
        por_modelo=[
            _executar_modelo(
                modelo,
                exemplos,
                registro,
                construir,
                timeout=timeout,
                dormir=dormir,
                agora=agora,
                hoje=hoje,
                versao_prompt=versao_prompt,
                buscar=buscar,
                historico_cota=historico_cota,
            )
            for modelo in modelos
        ]
    )
