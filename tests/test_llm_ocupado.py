"""Mensagem clara quando o LLM local está fora do ar, com ou sem job na fila de GPU."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import httpx
import pytest
import respx

from revisor_notas_mcp.llm.fila_gpu import GENERICA, mensagem_llm_indisponivel
from revisor_notas_mcp.llm.qwen_client import LLMIndisponivel, QwenClient
from revisor_notas_mcp.mcp_server.tools.validacao import sugerir_correcoes, validar_nota_soap
from tests.fixtures import NOTA_COMPLETA

LOCAL = "http://127.0.0.1:11434/v1"
MODELO = "modelo-de-teste"


def _job(rodando: Path, quando: str, nome: str) -> None:
    (rodando / f"{quando}-{nome}.job").write_text("nome=x\n")


def _hoje() -> str:
    return date.today().strftime("%Y%m%d")


def test_com_job_de_hoje_diz_nome_e_hora(fila_rodando: Path) -> None:
    _job(fila_rodando, f"{_hoje()}-055046", "llm-qwen35b-principal")
    assert mensagem_llm_indisponivel() == (
        "O modelo local está ocupado pela fila de jobs de GPU da dbf "
        "(job em execução: llm-qwen35b-principal, desde 05:50). Tente de novo mais tarde."
    )


def test_job_de_outro_dia_inclui_a_data(fila_rodando: Path) -> None:
    _job(fila_rodando, "20200102-130500", "treino")
    assert "(job em execução: treino, desde 02/01 13:05)" in mensagem_llm_indisponivel()


def test_sem_job_a_mensagem_e_generica(fila_rodando: Path) -> None:
    (fila_rodando / ".servidor_antes").write_text("x")  # arquivo que não é job
    assert mensagem_llm_indisponivel() == GENERICA
    assert GENERICA.startswith("O modelo local está fora do ar agora")


def test_diretorio_ausente_e_generica(fila_rodando: Path) -> None:
    fila_rodando.rmdir()
    assert mensagem_llm_indisponivel() == GENERICA


@pytest.mark.parametrize("com_job", [True, False])
@respx.mock
async def test_validar_nota_com_llm_recusando_conexao(fila_rodando: Path, com_job: bool) -> None:
    if com_job:
        _job(fila_rodando, f"{_hoje()}-101500", "treino-gpu")
    respx.get(f"{LOCAL}/models").mock(side_effect=httpx.ConnectError("recusado"))

    resposta = await validar_nota_soap(NOTA_COMPLETA, qwen_endpoint=LOCAL, qwen_model=MODELO)

    assert resposta.checagem_semantica_feita is False
    assert resposta.motivo_semantica_pulada == mensagem_llm_indisponivel()
    assert resposta.aviso is not None and resposta.motivo_semantica_pulada in resposta.aviso
    if com_job:
        assert "job em execução: treino-gpu, desde 10:15" in resposta.motivo_semantica_pulada
    else:
        assert resposta.motivo_semantica_pulada == GENERICA


@respx.mock
async def test_sugerir_correcoes_com_llm_recusando_conexao(fila_rodando: Path) -> None:
    _job(fila_rodando, f"{_hoje()}-101500", "treino-gpu")
    respx.get(f"{LOCAL}/models").mock(side_effect=httpx.ConnectError("recusado"))

    resposta = await sugerir_correcoes(NOTA_COMPLETA, qwen_endpoint=LOCAL, qwen_model=MODELO)

    assert resposta.checagem_semantica_feita is False
    assert resposta.motivo_semantica_pulada is not None
    assert "job em execução: treino-gpu" in resposta.motivo_semantica_pulada


@pytest.mark.parametrize("erro", [httpx.ConnectError("recusado"), httpx.ConnectTimeout("lento")])
@respx.mock
async def test_pedir_json_traduz_falha_de_conexao(fila_rodando: Path, erro: Exception) -> None:
    _job(fila_rodando, f"{_hoje()}-101500", "treino-gpu")
    respx.post(f"{LOCAL}/chat/completions").mock(side_effect=erro)

    async with QwenClient(LOCAL, MODELO) as cliente:
        with pytest.raises(LLMIndisponivel) as info:
            await cliente.pedir_json("sistema", "usuario")

    assert str(info.value) == mensagem_llm_indisponivel()
    assert "treino-gpu" in str(info.value)
