"""O ambiente dos processos filhos, que é o que decide qual `app` eles importam."""

from os import pathsep
from pathlib import Path
from subprocess import run
from sys import executable

RAIZ = Path(__file__).resolve().parents[2]


def test_os_processos_importam_o_app_desta_pasta(ambiente):
    """Sem a raiz no `PYTHONPATH`, valeria o `app` instalado no ambiente.

    Os três processos são scripts chamados por caminho, então o Python coloca a
    pasta do script em `sys.path`, e não a raiz do projeto. Com uma instalação
    antiga no ambiente, a suíte passaria a testar aquele código em vez deste.
    """
    assert ambiente["PYTHONPATH"].split(pathsep)[0] == str(RAIZ)

    onde = run(
        [executable, "-c", "import app; print(app.__file__)"],
        capture_output=True,
        text=True,
        cwd=RAIZ / "tests" / "integracao",
        env=ambiente,
        check=True,
    )
    assert Path(onde.stdout.strip()).is_relative_to(RAIZ)
