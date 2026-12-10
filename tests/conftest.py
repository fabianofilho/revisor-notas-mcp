from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def fila_rodando(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Isola a suíte da fila de GPU real: aponta o estado do dbf-fila para um tmp."""
    monkeypatch.setenv("DBF_FILA_ESTADO", str(tmp_path / "dbf-fila"))
    rodando = tmp_path / "dbf-fila" / "rodando"
    rodando.mkdir(parents=True)
    return rodando
