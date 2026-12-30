"""A avaliação do prompt 3 só começa com as regras esperadas disponíveis."""

import pytest
from sqlalchemy import create_engine, text

import avaliacao.__main__ as comando
from avaliacao.busca import carregar_esperados
from avaliacao.resultados import Registro


@pytest.fixture
def banco_em_memoria(monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    monkeypatch.setattr(comando, "criar_engine", lambda: engine)
    yield engine
    engine.dispose()


def preparar_artigos(engine, chaves=()):
    with engine.begin() as conexao:
        conexao.execute(text("CREATE TABLE artigos (chave TEXT, ativo BOOLEAN)"))
        if chaves:
            conexao.execute(
                text("INSERT INTO artigos (chave, ativo) VALUES (:chave, :ativo)"),
                [{"chave": chave, "ativo": True} for chave in chaves],
            )


def rodar(capsys, tmp_path, versao="3"):
    resultados = tmp_path / f"prompt-{versao}.jsonl"
    codigo = comando.principal(
        [
            "--cliente",
            "falso",
            "--versao-prompt",
            versao,
            "--resultados",
            str(resultados),
            "--limite",
            "gemini-3.8-flash=1",
            "--limite",
            "gemini-3.5-flash-lite=0",
            "--limite",
            "z-ai/glm-5.3-flash=0",
        ]
    )
    saida = capsys.readouterr()
    return codigo, saida.out, saida.err, resultados


@pytest.mark.parametrize("versao", ["3", "4"])
@pytest.mark.parametrize("estado", ["sem_tabela", "vazia", "incompleta"])
def test_prompt_com_regras_recusa_base_incompleta_antes_de_chamar_modelo(
    banco_em_memoria, monkeypatch, capsys, tmp_path, estado, versao
):
    if estado != "sem_tabela":
        chaves = ["cobranca-duplicada"] if estado == "incompleta" else []
        preparar_artigos(banco_em_memoria, chaves)

    chamadas = []

    def executar_indevido(*_args, **_kwargs):
        chamadas.append(1)
        raise AssertionError("executar foi chamado antes da conferência da base")

    monkeypatch.setattr(comando, "executar", executar_indevido)

    codigo, _, erros, resultados = rodar(capsys, tmp_path, versao)

    assert codigo == comando.RECUSA
    assert "A avaliação não começou" in erros
    assert "python -m app.carregar_regras" in erros
    assert "Nenhuma chamada a modelo foi feita" in erros
    assert ("tabela" if estado == "sem_tabela" else "regras") in erros
    if estado == "incompleta":
        assert "senha-e-bloqueio" in erros
    assert chamadas == []
    assert not resultados.exists()


@pytest.mark.parametrize("versao", ["3", "4"])
def test_prompt_com_regras_roda_com_todas_as_regras_esperadas(
    banco_em_memoria, monkeypatch, capsys, tmp_path, versao
):
    chaves = sorted(set().union(*carregar_esperados().values()))
    preparar_artigos(banco_em_memoria, chaves)
    monkeypatch.setattr(comando, "buscar_com_chaves", lambda _sessao, _msg: ([], {}))

    codigo, saida, erros, resultados = rodar(capsys, tmp_path, versao)

    assert codigo == 0
    assert erros == ""
    assert "Execução de hoje" in saida
    assert len(Registro(resultados).ler()) == 1
    assert Registro(resultados).ler()[0].versao_prompt == versao


def test_prompt_3_orienta_reativar_regra_existente_inativa(
    banco_em_memoria, monkeypatch, capsys, tmp_path
):
    chaves = sorted(set().union(*carregar_esperados().values()))
    preparar_artigos(banco_em_memoria, chaves)
    with banco_em_memoria.begin() as conexao:
        conexao.execute(
            text("UPDATE artigos SET ativo = false WHERE chave = 'cobranca-duplicada'")
        )

    def executar_indevido(*_args, **_kwargs):
        raise AssertionError("executar foi chamado com regra esperada inativa")

    monkeypatch.setattr(comando, "executar", executar_indevido)

    codigo, _, erros, resultados = rodar(capsys, tmp_path)

    assert codigo == comando.RECUSA
    assert "cobranca-duplicada" in erros
    assert "desativada" in erros
    assert "reativ" in erros
    assert "Base de conhecimento" in erros
    assert "python -m app.carregar_regras" not in erros
    assert "Nenhuma chamada a modelo foi feita" in erros
    assert not resultados.exists()


def test_prompt_2_roda_sem_tabela_de_artigos(banco_em_memoria, capsys, tmp_path):
    codigo, saida, erros, resultados = rodar(capsys, tmp_path, "2")

    assert codigo == 0
    assert erros == ""
    assert "Execução de hoje" in saida
    assert len(Registro(resultados).ler()) == 1
