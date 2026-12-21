"""Valida a configuração do processo do worker na v0.1."""

from app.config import ler_configuracao

if __name__ == "__main__":
    ler_configuracao()
    print("Configuração do worker válida. O processamento da fila entra na v0.3.")
