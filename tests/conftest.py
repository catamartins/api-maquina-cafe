"""Fixtures usadas pelos testes (o pytest carrega este arquivo sozinho)."""
import os
from datetime import datetime, timedelta

import pytest

os.environ["DB_PATH"] = ":memory:"  # os testes nunca mexem no banco real

from app.database import Repositorio  # noqa: E402
from app.servico import Maquina  # noqa: E402


class RelogioFalso:
    """Relógio de mentira: avancar() faz o tempo passar sem esperar."""

    def __init__(self):
        self.agora = datetime(2026, 3, 10, 14, 30, 0)

    def __call__(self):
        return self.agora

    def avancar(self, segundos):
        self.agora += timedelta(seconds=segundos)


@pytest.fixture
def relogio():
    return RelogioFalso()


@pytest.fixture
def maquina(relogio):
    """Máquina nova com banco em memória, começa cheia a cada teste."""
    return Maquina(Repositorio(":memory:"), relogio)
