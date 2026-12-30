"""Linha de comando: a recusa é a primeira coisa, e nada é chamado antes dela."""

from inspect import signature

import pytest

import avaliacao.__main__ as comando
from app.ia.prompt import VERSAO_PROMPT
from avaliacao.__main__ import RECUSA, principal
from avaliacao.exemplos import CAMINHO_PADRAO, TOTAL_ESPERADO
from avaliacao.modelos import criar_cliente
from avaliacao.resultados import Registro


def rodar(capsys, *argumentos) -> tuple[int, str, str]:
    codigo = principal([*argumentos, "--versao-prompt", "2"])
    capturado = capsys.readouterr()
    return codigo, capturado.out, capturado.err


def test_o_conjunto_versionado_passa_na_conferencia(capsys, tmp_path):
    """Com os rótulos preenchidos, o comando passa da conferência do conjunto.

    `--so-relatorio` deixa confirmar isso sem gastar chamada nenhuma.
    """
    resultados = tmp_path / "resultados.jsonl"

    codigo, saida, erros = rodar(
        capsys,
        "--mensagens",
        str(CAMINHO_PADRAO),
        "--resultados",
        str(resultados),
        "--so-relatorio",
    )

    assert codigo == 0
    assert "o conjunto ainda não está pronto" not in erros
    assert "Nenhuma chamada registrada ainda." in saida
    assert not resultados.exists()


def test_a_recusa_lista_os_ids_que_faltam(capsys, escrever_csv, linha, tmp_path):
    linhas = [linha(numero) for numero in range(1, TOTAL_ESPERADO + 1)]
    linhas[1]["categoria"] = ""
    linhas[8]["prioridade"] = ""

    codigo, _, erros = rodar(
        capsys,
        "--mensagens",
        str(escrever_csv(linhas)),
        "--resultados",
        str(tmp_path / "r.jsonl"),
        "--cliente",
        "falso",
    )

    assert codigo == RECUSA
    assert "Preencha `categoria` e `prioridade` nestes ids:" in erros
    assert "M002, M009" in erros


def test_a_recusa_separa_o_rotulo_errado(capsys, escrever_csv, linha, tmp_path):
    linhas = [linha(numero) for numero in range(1, TOTAL_ESPERADO + 1)]
    linhas[0]["prioridade"] = "urgentissima"

    codigo, _, erros = rodar(
        capsys,
        "--mensagens",
        str(escrever_csv(linhas)),
        "--resultados",
        str(tmp_path / "r.jsonl"),
    )

    assert codigo == RECUSA
    assert "Corrija o rótulo destes ids:" in erros
    assert "M001" in erros


def test_avisa_quando_o_arquivo_nao_existe(capsys, tmp_path):
    codigo, _, erros = rodar(capsys, "--mensagens", str(tmp_path / "sumiu.csv"))

    assert codigo == RECUSA
    assert "Não encontrei o conjunto" in erros


def test_o_ensaio_com_cliente_falso_roda_sem_rede(capsys, conjunto_completo, tmp_path):
    resultados = tmp_path / "resultados.jsonl"

    codigo, saida, _ = rodar(
        capsys,
        "--mensagens",
        str(conjunto_completo),
        "--resultados",
        str(resultados),
        "--cliente",
        "falso",
    )

    assert codigo == 0
    assert "Execução de hoje" in saida
    assert "Avaliação dos modelos de classificação" in saida
    # Gemini 3.8 Flash para em 20 por dia; os outros vão até o fim.
    assert len(Registro(resultados).ler()) == 20 + TOTAL_ESPERADO * 2


def test_ensaio_padrao_nao_altera_resultados_reais(
    capsys, conjunto_completo, tmp_path, monkeypatch
):
    real = tmp_path / "resultados.jsonl"
    ensaio = tmp_path / "resultados-ensaio.jsonl"
    ensaio_prompt_3 = tmp_path / "resultados-ensaio-prompt-3.jsonl"
    ensaio_prompt_4 = tmp_path / "resultados-ensaio-prompt-4.jsonl"
    real.write_text('{"registro":"real"}\n', encoding="utf-8")
    monkeypatch.setattr(comando, "REGISTRO_PADRAO", real)
    monkeypatch.setattr(comando, "REGISTRO_ENSAIO", ensaio)
    monkeypatch.setattr(comando, "REGISTRO_ENSAIO_PROMPT_3", ensaio_prompt_3)
    monkeypatch.setattr(comando, "REGISTRO_ENSAIO_PROMPT_4", ensaio_prompt_4)
    monkeypatch.setattr(
        comando,
        "REGISTROS_SEM_REGRA",
        {
            "falso": {
                versao: tmp_path / f"sem-regra-{versao}.jsonl"
                for versao in ("2", "3", "4")
            },
            "real": comando.REGISTROS_SEM_REGRA["real"],
        },
    )

    codigo, _, _ = rodar(
        capsys, "--mensagens", str(conjunto_completo), "--cliente", "falso"
    )

    assert codigo == 0
    assert real.read_text(encoding="utf-8") == '{"registro":"real"}\n'
    assert len(Registro(ensaio).ler()) == 20 + TOTAL_ESPERADO * 2


def test_o_limite_do_dia_pode_ser_ajustado(capsys, conjunto_completo, tmp_path):
    resultados = tmp_path / "resultados.jsonl"

    codigo, _, _ = rodar(
        capsys,
        "--mensagens",
        str(conjunto_completo),
        "--resultados",
        str(resultados),
        "--cliente",
        "falso",
        "--limite",
        "gemini-3.8-flash=5",
        "--limite",
        "gemini-3.5-flash-lite=5",
        "--limite",
        "z-ai/glm-5.3-flash=5",
    )

    assert codigo == 0
    assert len(Registro(resultados).ler()) == 15


def test_limite_malformado_para_o_comando(capsys, conjunto_completo, tmp_path):
    with pytest.raises(SystemExit, match="--limite espera MODELO=N"):
        principal(
            [
                "--mensagens",
                str(conjunto_completo),
                "--resultados",
                str(tmp_path / "r.jsonl"),
                "--limite",
                "modelo-inventado=5",
            ]
        )


def test_so_relatorio_nao_chama_nada(capsys, conjunto_completo, tmp_path):
    resultados = tmp_path / "resultados.jsonl"

    codigo, saida, _ = rodar(
        capsys,
        "--mensagens",
        str(conjunto_completo),
        "--resultados",
        str(resultados),
        "--so-relatorio",
    )

    assert codigo == 0
    assert "Execução de hoje" not in saida
    assert "Nenhuma chamada registrada ainda." in saida
    assert not resultados.exists()


def test_a_segunda_execucao_relata_sem_repetir_chamada(
    capsys, conjunto_completo, tmp_path
):
    resultados = tmp_path / "resultados.jsonl"
    argumentos = (
        "--mensagens",
        str(conjunto_completo),
        "--resultados",
        str(resultados),
        "--cliente",
        "falso",
    )
    rodar(capsys, *argumentos)
    gravadas = len(Registro(resultados).ler())

    codigo, saida, _ = rodar(capsys, *argumentos)

    assert codigo == 0
    assert "Nenhuma chamada foi feita nesta execução." in saida
    assert len(Registro(resultados).ler()) == gravadas


def test_registro_corrompido_para_o_comando(capsys, conjunto_completo, tmp_path):
    resultados = tmp_path / "resultados.jsonl"
    resultados.write_text("isto não é json\n", encoding="utf-8")

    codigo, _, erros = rodar(
        capsys,
        "--mensagens",
        str(conjunto_completo),
        "--resultados",
        str(resultados),
        "--so-relatorio",
    )

    assert codigo == RECUSA
    assert "Linha 1" in erros


def test_relatorio_recusa_artigos_esperados_com_ids_diferentes(
    capsys, conjunto_completo, tmp_path
):
    from datetime import UTC, datetime

    from avaliacao.resultados import Resultado

    registro = Registro(tmp_path / "prompt3.jsonl")
    registro.anotar(
        Resultado("gemini-3.8-flash", "M001", datetime.now(UTC), 0.1, versao_prompt="3")
    )
    esperados = tmp_path / "esperados.csv"
    esperados.write_text(
        "id,artigos_esperados\nM001,cobranca-duplicada\nM999,outra\n", encoding="utf-8"
    )
    codigo = principal(
        [
            "--mensagens",
            str(conjunto_completo),
            "--resultados",
            str(registro.caminho),
            "--artigos-esperados",
            str(esperados),
            "--so-relatorio",
        ]
    )
    saida = capsys.readouterr()
    assert codigo == RECUSA
    assert "Não foi possível montar o relatório" in saida.err
    assert "M999" in saida.err
    assert "M002" in saida.err


def test_cli_soma_cota_do_outro_arquivo_no_mesmo_dia(
    capsys, conjunto_completo, tmp_path, monkeypatch
):
    from datetime import UTC, datetime

    from avaliacao.resultados import Resultado

    atual = tmp_path / "prompt2.jsonl"
    outro = Registro(tmp_path / "prompt3.jsonl")
    for numero in range(20):
        outro.anotar(
            Resultado(
                "gemini-3.8-flash",
                f"M{numero + 1:03d}",
                datetime.now(UTC),
                0.1,
                versao_prompt="3",
            )
        )
    monkeypatch.setattr(comando, "REGISTRO_ENSAIO", atual)
    monkeypatch.setattr(comando, "REGISTRO_ENSAIO_PROMPT_3", outro.caminho)
    monkeypatch.setattr(
        comando, "REGISTRO_ENSAIO_PROMPT_4", tmp_path / "prompt4.jsonl"
    )
    monkeypatch.setattr(
        comando,
        "REGISTROS_SEM_REGRA",
        {
            "falso": {
                versao: tmp_path / f"sem-regra-{versao}.jsonl"
                for versao in ("2", "3", "4")
            },
            "real": comando.REGISTROS_SEM_REGRA["real"],
        },
    )
    codigo, saida, _ = rodar(
        capsys, "--mensagens", str(conjunto_completo), "--cliente", "falso"
    )
    assert codigo == 0
    assert "cota do dia esgotada" in saida
    assert not [r for r in Registro(atual).ler() if r.modelo == "gemini-3.8-flash"]


def test_o_padrao_da_avaliacao_e_o_prompt_do_sistema(tmp_path):
    """Sem `--versao-prompt`, a rodada mede o que o worker roda.

    Os dois padrões saem do mesmo `VERSAO_PROMPT`: medir um prompt e rodar
    outro produziria um número que não descreve o sistema.
    """
    opcoes = comando._argumentos(["--so-relatorio"])

    assert opcoes.versao_prompt == VERSAO_PROMPT == "4"
    padrao = signature(criar_cliente).parameters['versao_prompt'].default
    assert padrao == VERSAO_PROMPT
    assert comando._caminhos_padrao("real", False)[VERSAO_PROMPT].name == (
        "resultados-prompt-4.jsonl"
    )
    assert comando._caminhos_padrao("falso", False)[VERSAO_PROMPT].name == (
        "resultados-ensaio-prompt-4.jsonl"
    )


def test_os_prompts_antigos_continuam_disponiveis():
    for versao in ("2", "3"):
        assert comando._argumentos(["--versao-prompt", versao]).versao_prompt == versao
    with pytest.raises(SystemExit):
        comando._argumentos(["--versao-prompt", "5"])
