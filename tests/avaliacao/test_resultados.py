"""Registro JSONL: grava na hora, retoma de onde parou e conta a cota do dia."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from app.formatos import Categoria, Prioridade
from avaliacao.resultados import (
    Registro,
    RegistroCorrompido,
    Resultado,
    chamadas_no_dia,
    classificados,
    vigentes,
)

ONTEM = datetime(2026, 12, 21, 23, 30, tzinfo=UTC)
HOJE = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)


def resultado(
    exemplo: str,
    *,
    modelo: str = "gemini-3.8-flash",
    momento: datetime = HOJE,
    erro: str | None = None,
    categoria: Categoria | None = Categoria.FINANCEIRO,
    prioridade: Prioridade | None = Prioridade.ALTA,
    segundos: float = 1.5,
    tokens: tuple[int, int, int] | None = None,
) -> Resultado:
    entrada, saida, total = tokens or (None, None, None)
    return Resultado(
        modelo=modelo,
        exemplo=exemplo,
        momento=momento,
        segundos=segundos,
        categoria=None if erro else categoria,
        prioridade=None if erro else prioridade,
        erro=erro,
        tokens_entrada=entrada,
        tokens_saida=saida,
        tokens_total=total,
    )


def test_registro_vazio_quando_o_arquivo_nao_existe(registro):
    assert registro.ler() == []


def test_grava_e_rele_preservando_os_campos(registro):
    gravado = resultado("M001", tokens=(10, 4, 14), segundos=2.25)

    registro.anotar(gravado)

    (lido,) = registro.ler()
    assert lido == gravado


def test_cada_resultado_chega_ao_disco_antes_do_proximo(registro):
    """A gravação é por chamada: uma interrupção perde no máximo a última."""
    registro.anotar(resultado("M001"))
    assert len(Registro(registro.caminho).ler()) == 1

    registro.anotar(resultado("M002"))
    assert len(Registro(registro.caminho).ler()) == 2


def test_falha_mantem_a_categoria_nula_e_a_mensagem(registro):
    registro.anotar(resultado("M001", erro="api_indisponivel: cota"))

    (lido,) = registro.ler()
    assert lido.classificou is False
    assert lido.categoria is None
    assert lido.erro == "api_indisponivel: cota"


def test_so_o_que_foi_classificado_conta_como_concluido():
    """Um exemplo que falhou volta para a fila da próxima execução."""
    guardados = [
        resultado("M001"),
        resultado("M002", erro="api_indisponivel: cota"),
        resultado("M003", modelo="z-ai/glm-5.3-flash"),
    ]

    assert classificados(guardados, "gemini-3.8-flash") == {"M001"}


def test_a_cota_do_dia_conta_tambem_as_falhas():
    """Chamar já consome a cota, mesmo quando a resposta não serve."""
    guardados = [
        resultado("M001", momento=HOJE),
        resultado("M002", momento=HOJE, erro="api_indisponivel: cota"),
        resultado("M003", momento=ONTEM),
        resultado("M004", momento=HOJE, modelo="z-ai/glm-5.3-flash"),
    ]

    assert chamadas_no_dia(guardados, "gemini-3.8-flash", HOJE.date()) == 2
    assert chamadas_no_dia(guardados, "gemini-3.8-flash", ONTEM.date()) == 1


def test_a_cota_usa_o_dia_em_utc():
    """Um resultado de outro fuso cai no dia UTC a que pertence."""
    fuso = datetime(2026, 12, 22, 21, 0, tzinfo=UTC).astimezone()
    guardados = [resultado("M001", momento=fuso)]

    assert (
        chamadas_no_dia(guardados, "gemini-3.8-flash", fuso.astimezone(UTC).date()) == 1
    )


def test_vale_a_ultima_tentativa_de_cada_exemplo():
    """Uma falha refeita não pode continuar pesando no acerto."""
    guardados = [
        resultado("M001", momento=HOJE, erro="api_indisponivel: cota"),
        resultado("M001", momento=HOJE + timedelta(days=1)),
        resultado("M002", momento=HOJE),
    ]

    ultimos = {item.exemplo: item for item in vigentes(guardados)}
    assert ultimos["M001"].classificou is True
    assert len(ultimos) == 2


def test_modelos_diferentes_nao_se_misturam():
    guardados = [
        resultado("M001", modelo="gemini-3.8-flash"),
        resultado("M001", modelo="z-ai/glm-5.3-flash"),
    ]

    assert len(list(vigentes(guardados))) == 2


def test_linha_ilegivel_para_a_leitura_em_vez_de_sumir(registro):
    """Perder resultado em silêncio seria pior do que pedir ajuda."""
    registro.anotar(resultado("M001"))
    with registro.caminho.open("a", encoding="utf-8") as aberto:
        aberto.write("{isto não é json}\n")

    with pytest.raises(RegistroCorrompido, match="Linha 2"):
        registro.ler()


def test_linha_em_branco_e_ignorada(registro):
    registro.anotar(resultado("M001"))
    with registro.caminho.open("a", encoding="utf-8") as aberto:
        aberto.write("\n")

    assert len(registro.ler()) == 1


def test_cria_a_pasta_do_registro_quando_preciso(tmp_path):
    registro = Registro(tmp_path / "nova" / "resultados.jsonl")

    registro.anotar(resultado("M001"))

    assert registro.caminho.exists()


def test_prompt_2_legado_nao_pula_prompt_3(registro):
    antigo = resultado("M001")
    novo = resultado("M001")
    novo = Resultado(**{**novo.__dict__, "versao_prompt": "3"})
    registro.anotar(antigo)
    assert classificados(registro.ler(), antigo.modelo, "3") == set()
    registro.anotar(novo)
    assert classificados(registro.ler(), antigo.modelo, "3") == {"M001"}
    assert len(list(vigentes(registro.ler()))) == 2


def test_linha_antiga_sem_resposta_sugerida_continua_legivel(registro):
    """As rodadas de dezembro foram gravadas antes do campo existir.

    Elas são o comparativo dos prompts 2 e 3: se deixassem de ser lidas, o
    relatório perderia a única base de comparação que já foi paga em cota.
    """
    antiga = {
        "modelo": "gemini-3.5-flash-lite",
        "exemplo": "M001",
        "momento": HOJE.isoformat(),
        "segundos": 1.5,
        "categoria": "financeiro",
        "prioridade": "alta",
        "erro": None,
        "tokens_entrada": 900,
        "tokens_saida": 100,
        "tokens_total": 1000,
        "versao_prompt": "3",
        "artigos_oferecidos": ["reembolso-de-assinatura"],
        "artigos_usados": ["reembolso-de-assinatura"],
    }
    registro.caminho.parent.mkdir(parents=True, exist_ok=True)
    registro.caminho.write_text(
        json.dumps(antiga, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    (lido,) = registro.ler()

    assert lido.resposta_sugerida is None
    assert lido.versao_prompt == "3"
    assert lido.artigos_usados == ("reembolso-de-assinatura",)
    assert lido.classificou


def test_resposta_sugerida_sobrevive_a_ida_e_volta(registro):
    texto = "A nossa equipe vai confirmar essa informação e retorna em breve."
    registro.anotar(
        Resultado(**{**resultado("M002").__dict__, "resposta_sugerida": texto})
    )

    (lido,) = registro.ler()

    assert lido.resposta_sugerida == texto
    assert json.loads(registro.caminho.read_text("utf-8"))["resposta_sugerida"] == texto
