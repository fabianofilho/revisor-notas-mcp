"""Mensagem clara quando o LLM local está fora do ar, com ou sem job na fila de GPU."""

from __future__ import annotations

import os
from datetime import date, datetime, time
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


def _job(rodando: Path, arquivo: str, quando: datetime, conteudo: str | None = None) -> Path:
    """Cria rodando/<arquivo>.job com o mtime fixado em `quando`."""
    caminho = rodando / f"{arquivo}.job"
    nome = arquivo.split("-", 2)[-1]
    caminho.write_text(f"nome={nome}\ndir=/tmp\n" if conteudo is None else conteudo)
    carimbo = quando.timestamp()
    os.utime(caminho, (carimbo, carimbo))
    return caminho


def _hoje(hora: int, minuto: int) -> datetime:
    return datetime.combine(date.today(), time(hora, minuto))


def test_com_job_de_hoje_diz_nome_e_hora(fila_rodando: Path) -> None:
    _job(fila_rodando, "20250101-055046-llm-qwen35b-principal", _hoje(5, 50))
    assert mensagem_llm_indisponivel() == (
        "O modelo local está ocupado pela fila de jobs de GPU da dbf "
        "(job em execução: llm-qwen35b-principal, desde 05:50). Tente de novo mais tarde."
    )


def test_job_de_outro_dia_inclui_a_data(fila_rodando: Path) -> None:
    _job(fila_rodando, "20200102-130500-treino", datetime(2020, 1, 2, 13, 5))
    assert "(job em execução: treino, desde 02/01 13:05)" in mensagem_llm_indisponivel()


def test_nome_manual_do_arquivo_usa_o_nome_do_conteudo(fila_rodando: Path) -> None:
    _job(
        fila_rodando,
        "0c3-11-c3-llm-qwen35b-principal",
        _hoje(7, 5),
        "nome=0c3-11-c3-llm-qwen35b-principal\ndir=/x\ngpu=1\nlimite_h=6\n",
    )
    assert mensagem_llm_indisponivel() == (
        "O modelo local está ocupado pela fila de jobs de GPU da dbf "
        "(job em execução: 0c3-11-c3-llm-qwen35b-principal, desde 07:05). "
        "Tente de novo mais tarde."
    )


def test_nome_do_conteudo_vence_o_nome_do_arquivo(fila_rodando: Path) -> None:
    _job(fila_rodando, "manual", _hoje(8, 0), "dir=/x\nnome=treino-real\n")
    assert "(job em execução: treino-real, desde 08:00)" in mensagem_llm_indisponivel()


def test_arquivo_sem_nome_usa_o_nome_do_arquivo(fila_rodando: Path) -> None:
    _job(fila_rodando, "0c3-11-c3-sem-nome", datetime(2020, 3, 4, 9, 30), "dir=/x\ngpu=1\n")
    assert "(job em execução: 0c3-11-c3-sem-nome, desde 04/03 09:30)" in (
        mensagem_llm_indisponivel()
    )


def test_job_ilegivel_e_pulado(fila_rodando: Path) -> None:
    (fila_rodando / "a-quebrado.job").mkdir()  # ler como arquivo dá OSError
    _job(fila_rodando, "b-bom", _hoje(6, 15), "nome=bom\n")
    assert "(job em execução: bom, desde 06:15)" in mensagem_llm_indisponivel()


def test_so_jobs_ilegiveis_e_generica(fila_rodando: Path) -> None:
    (fila_rodando / "a-quebrado.job").mkdir()
    assert mensagem_llm_indisponivel() == GENERICA


def test_sem_job_a_mensagem_e_generica(fila_rodando: Path) -> None:
    (fila_rodando / ".servidor_antes").write_text("x")  # arquivo que não é job
    assert mensagem_llm_indisponivel() == GENERICA
    assert GENERICA.startswith("O modelo local está fora do ar agora")


def test_diretorio_vazio_e_generica(fila_rodando: Path) -> None:
    assert list(fila_rodando.iterdir()) == []
    assert mensagem_llm_indisponivel() == GENERICA


def test_diretorio_ausente_e_generica(fila_rodando: Path) -> None:
    fila_rodando.rmdir()
    assert mensagem_llm_indisponivel() == GENERICA


@pytest.mark.parametrize("com_job", [True, False])
@respx.mock
async def test_validar_nota_com_llm_recusando_conexao(fila_rodando: Path, com_job: bool) -> None:
    if com_job:
        _job(fila_rodando, "20250101-101500-treino-gpu", _hoje(10, 15))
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
    _job(fila_rodando, "20250101-101500-treino-gpu", _hoje(10, 15))
    respx.get(f"{LOCAL}/models").mock(side_effect=httpx.ConnectError("recusado"))

    resposta = await sugerir_correcoes(NOTA_COMPLETA, qwen_endpoint=LOCAL, qwen_model=MODELO)

    assert resposta.checagem_semantica_feita is False
    assert resposta.motivo_semantica_pulada is not None
    assert "job em execução: treino-gpu" in resposta.motivo_semantica_pulada


@pytest.mark.parametrize("erro", [httpx.ConnectError("recusado"), httpx.ConnectTimeout("lento")])
@respx.mock
async def test_pedir_json_traduz_falha_de_conexao(fila_rodando: Path, erro: Exception) -> None:
    _job(fila_rodando, "20250101-101500-treino-gpu", _hoje(10, 15))
    respx.post(f"{LOCAL}/chat/completions").mock(side_effect=erro)

    async with QwenClient(LOCAL, MODELO) as cliente:
        with pytest.raises(LLMIndisponivel) as info:
            await cliente.pedir_json("sistema", "usuario")

    assert str(info.value) == mensagem_llm_indisponivel()
    assert "treino-gpu" in str(info.value)
