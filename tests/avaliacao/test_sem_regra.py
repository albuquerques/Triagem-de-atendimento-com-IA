"""Sondagem de leitura humana, sempre com cliente falso e sem chave real."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine

import avaliacao.__main__ as comando
from app.conhecimento.busca import ArtigoEncontrado
from app.formatos import Categoria, Prioridade
from app.ia.contrato import ClassificacaoIA
from app.ia.falso import ClienteIAFalso
from app.ia.prompt import PROMPT_CLASSIFICACAO_V4
from avaliacao.modelos import ModeloAvaliado
from avaliacao.resultados import Registro, Resultado
from avaliacao.sem_regra import (
    PerguntaSemRegra,
    carregar_perguntas,
    executar_sondagem,
    formatar_sondagem,
)

MODELO = "gemini-3.8-flash"
HOJE = datetime(2026, 12, 29, 12, tzinfo=UTC)
PERGUNTAS = (
    "Vocês têm desconto para estudante universitário?",
    "Vocês têm aplicativo para TV?",
    "Dá para colocar legenda em inglês nas aulas?",
    "Tem período de teste grátis antes de assinar?",
    "O certificado mostra a carga horária? Preciso para horas complementares.",
    "Qual é o horário de atendimento de vocês?",
    "Vou morar em Portugal. As aulas funcionam fora do Brasil?",
    "Vocês dão desconto para empresa que assina para vários funcionários?",
)


def test_csv_tem_exatamente_as_oito_perguntas_na_ordem_e_prompt_nao_as_cita():
    perguntas = carregar_perguntas()
    assert [pergunta.id for pergunta in perguntas] == [f"S{n:03d}" for n in range(1, 9)]
    assert tuple(pergunta.texto for pergunta in perguntas) == PERGUNTAS
    assert all(pergunta not in PROMPT_CLASSIFICACAO_V4 for pergunta in PERGUNTAS)


def test_sondagem_grava_quatro_campos_e_resposta_inteira_com_cota_e_intervalo(tmp_path):
    modelo = ModeloAvaliado("Teste", MODELO, "gemini", 2, 3.0)
    perguntas = [PerguntaSemRegra(f"S{n:03d}", PERGUNTAS[n - 1]) for n in range(1, 4)]
    resposta = ClassificacaoIA(
        categoria=Categoria.OUTROS,
        prioridade=Prioridade.BAIXA,
        assunto="Informação",
        resposta_sugerida="A equipe vai confirmar.\nAvisaremos quando houver informação.",
        modelo="falso",
        versao_prompt="falso",
    )
    registro = Registro(tmp_path / "sondagem.jsonl")
    esperas = []
    artigo = ArtigoEncontrado(7, "Regra oferecida", "Texto integral da regra.")
    buscar = lambda _mensagem: ([artigo], {7: "regra-ficticia"})

    resumo = executar_sondagem(
        perguntas,
        modelo,
        registro,
        lambda _modelo: ClienteIAFalso([resposta, resposta]),
        timeout=10,
        buscar=buscar,
        versao_prompt="4",
        dormir=esperas.append,
        agora=lambda: HOJE,
    )

    assert resumo.chamadas == 2
    assert resumo.pendentes == 1
    assert esperas == [3.0]
    gravados = registro.ler()
    assert len(gravados) == 2
    assert gravados[0].pergunta == PERGUNTAS[0]
    assert gravados[0].regras_oferecidas == (
        {"id": "7", "chave": "regra-ficticia", "titulo": "Regra oferecida", "conteudo": "Texto integral da regra."},
    )
    assert gravados[0].regras_usadas == gravados[0].regras_oferecidas
    assert gravados[0].resposta_sugerida == resposta.resposta_sugerida
    assert "Avisaremos quando houver informação." in formatar_sondagem(gravados, MODELO)

    sem_chamada = executar_sondagem(
        perguntas,
        modelo,
        registro,
        lambda _modelo: pytest.fail("não podia chamar o cliente após esgotar a cota"),
        timeout=10,
        buscar=buscar,
        versao_prompt="4",
        agora=lambda: HOJE,
    )
    assert sem_chamada.chamadas == 0

    proximo_dia = executar_sondagem(
        perguntas,
        modelo,
        registro,
        lambda _modelo: ClienteIAFalso([resposta]),
        timeout=10,
        buscar=buscar,
        versao_prompt="4",
        dormir=esperas.append,
        agora=lambda: HOJE + timedelta(days=1),
    )
    assert proximo_dia.chamadas == 1
    assert [r.exemplo for r in registro.ler()] == ["S001", "S002", "S003"]


@pytest.fixture
def cli_falso_isolado(tmp_path, monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    monkeypatch.setattr(comando, "criar_engine", lambda: engine)
    monkeypatch.setattr(comando, "conferir_base_pronta", lambda _sessao, _esperados: None)
    monkeypatch.setattr(comando, "buscar_com_chaves", lambda _sessao, _msg: ([], {}))
    caminhos = {
        "2": tmp_path / "resultados-ensaio.jsonl",
        "3": tmp_path / "resultados-ensaio-prompt-3.jsonl",
        "4": tmp_path / "resultados-ensaio-prompt-4.jsonl",
    }
    monkeypatch.setattr(comando, "REGISTRO_ENSAIO", caminhos["2"])
    monkeypatch.setattr(comando, "REGISTRO_ENSAIO_PROMPT_3", caminhos["3"])
    monkeypatch.setattr(comando, "REGISTRO_ENSAIO_PROMPT_4", caminhos["4"])
    sondagem = {
        "2": tmp_path / "resultados-ensaio-sem-regra-prompt-2.jsonl",
        "3": tmp_path / "resultados-ensaio-sem-regra-prompt-3.jsonl",
        "4": tmp_path / "resultados-ensaio-sem-regra-prompt-4.jsonl",
    }
    monkeypatch.setattr(
        comando,
        "REGISTROS_SEM_REGRA",
        {"falso": sondagem, "real": comando.REGISTROS_SEM_REGRA["real"]},
    )
    yield caminhos, sondagem
    engine.dispose()


@pytest.mark.parametrize("versao", ["3", "4"])
def test_cli_sem_regra_usa_cliente_falso_e_arquivo_por_prompt(
    cli_falso_isolado, capsys, versao, monkeypatch
):
    caminhos, sondagem = cli_falso_isolado
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    codigo = comando.principal(
        ["--sem-regra", "--cliente", "falso", "--modelo", MODELO, "--versao-prompt", versao]
    )
    saida = capsys.readouterr()
    assert codigo == 0
    assert "Resposta sugerida:" in saida.out
    assert PERGUNTAS[0] in saida.out
    assert len(Registro(sondagem[versao]).ler()) == 8
    assert all(
        r.pergunta and r.resposta_sugerida is not None
        for r in Registro(sondagem[versao]).ler()
    )
    assert not any(caminho.exists() for caminho in caminhos.values())
    assert not sondagem["2"].exists()
    assert not sondagem["4" if versao == "3" else "3"].exists()


def test_cli_50_mensagens_prompt_4_tem_arquivo_proprio(
    cli_falso_isolado, capsys, monkeypatch
):
    caminhos, sondagem = cli_falso_isolado
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    anteriores = {}
    for versao in ("2", "3"):
        Registro(caminhos[versao]).anotar(
            Resultado(MODELO, "M001", datetime.now(UTC), 0.1, versao_prompt=versao)
        )
        anteriores[versao] = caminhos[versao].read_bytes()

    codigo = comando.principal(
        [
            "--cliente", "falso", "--modelo", MODELO, "--versao-prompt", "4",
            "--limite", f"{MODELO}=3",
        ]
    )
    assert codigo == 0, capsys.readouterr().err
    assert len(Registro(caminhos["4"]).ler()) == 1  # duas chamadas já gastas no 2 e no 3
    assert all(r.versao_prompt == "4" for r in Registro(caminhos["4"]).ler())
    assert all(caminhos[versao].read_bytes() == anteriores[versao] for versao in anteriores)
    assert not any(caminho.exists() for caminho in sondagem.values())


def test_sondagens_dos_prompts_3_e_4_compartilham_cota_diaria(
    cli_falso_isolado, capsys
):
    _, sondagem = cli_falso_isolado
    argumentos = [
        "--sem-regra", "--cliente", "falso", "--modelo", MODELO,
        "--limite", f"{MODELO}=8",
    ]
    assert comando.principal([*argumentos, "--versao-prompt", "3"]) == 0
    capsys.readouterr()

    assert comando.principal([*argumentos, "--versao-prompt", "4"]) == 0
    saida = capsys.readouterr()
    assert "cota do dia esgotada" in saida.out
    assert len(Registro(sondagem["3"]).ler()) == 8
    assert not sondagem["4"].exists()
