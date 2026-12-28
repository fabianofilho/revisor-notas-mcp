"""Tools ponta a ponta, incluindo as garantias de privacidade."""

from __future__ import annotations

import pytest

from revisor_notas_mcp.mcp_server.tools.validacao import (
    anotar,
    sugerir_correcoes,
    validar_nota_soap,
)
from revisor_notas_mcp.rules.checklist import Problema
from tests.fixtures import (
    NOTA_COMPLETA,
    NOTA_FORMATACAO_SOLTA,
    NOTA_SEM_CABECALHO,
    NOTA_SEM_CID,
    NOTA_SEM_OBJETIVO,
)

# --- privacidade -----------------------------------------------------------


async def test_nada_da_nota_vaza_em_log(caplog: pytest.LogCaptureFixture) -> None:
    """Requisito duro: o texto da nota não aparece em log, nem quando dá erro."""
    caplog.set_level("DEBUG")
    await validar_nota_soap(NOTA_COMPLETA)

    registrado = " ".join(r.getMessage() for r in caplog.records)
    assert "odinofagia" not in registrado
    assert "dor de garganta" not in registrado


async def test_so_confere_preenchimento() -> None:
    resposta = await validar_nota_soap(NOTA_SEM_CID)
    assert any("CID" in p.descricao for p in resposta.problemas)
    assert "Não avalia o diagnóstico nem a conduta" in resposta.aviso


async def test_nota_vazia() -> None:
    resposta = await validar_nota_soap("   ")
    assert resposta.total_erros == 1
    assert resposta.problemas[0].descricao == "Nota vazia."


# --- anotação --------------------------------------------------------------


async def test_anotacoes_preservam_o_texto_original() -> None:
    """Requisito: anotar sem reescrever."""
    resposta = await sugerir_correcoes(NOTA_SEM_CID)
    for linha in NOTA_SEM_CID.splitlines():
        assert linha in resposta.nota_anotada
    assert "<<ERRO:" in resposta.nota_anotada
    assert resposta.total_anotacoes >= 1


def _anotacoes(nota_anotada: str) -> list[str]:
    return [linha for linha in nota_anotada.splitlines() if linha.strip().startswith("<<")]


@pytest.mark.parametrize(
    "nota",
    [
        NOTA_SEM_CID,
        NOTA_SEM_OBJETIVO,
        NOTA_SEM_CABECALHO,
        NOTA_FORMATACAO_SOLTA,
        "",
        "texto qualquer sem soap",
    ],
)
async def test_cada_problema_aparece_exatamente_uma_vez(nota: str) -> None:
    """Regressão: a anotação se repetia em toda linha iniciada por F/S/O/A/P
    (AP:, AF:, Alergia:, Paciente ciente...) e sumia com seção ausente."""
    validacao = await validar_nota_soap(nota)
    resposta = await sugerir_correcoes(nota)

    anotadas = [a for a in _anotacoes(resposta.nota_anotada) if a != "<<PROBLEMAS NO DOCUMENTO>>"]
    assert len(anotadas) == resposta.total_anotacoes
    assert resposta.total_anotacoes == len(validacao.problemas)
    for problema in validacao.problemas:
        assert sum(problema.descricao in a for a in anotadas) == 1, problema.descricao
    for linha in nota.splitlines():
        assert linha in resposta.nota_anotada


async def test_nota_sem_cid_anota_so_abaixo_da_avaliacao() -> None:
    resposta = await sugerir_correcoes(NOTA_SEM_CID)
    linhas = resposta.nota_anotada.splitlines()
    indice = next(i for i, linha in enumerate(linhas) if "Nenhum CID" in linha)
    assert linhas[indice - 1].startswith("-A:")
    assert resposta.nota_anotada.count("<<") == 1


async def test_secao_ausente_vai_para_o_bloco_do_documento() -> None:
    resposta = await sugerir_correcoes(NOTA_SEM_OBJETIVO)
    topo = resposta.nota_anotada.splitlines()[:2]
    assert topo[0] == "<<PROBLEMAS NO DOCUMENTO>>"
    assert "Seção -O: ausente" in topo[1]


@pytest.mark.parametrize(
    ("secao", "abaixo_de"),
    [
        ("F, A, P", "-F:"),
        ("a", "-A:"),
        ("A: Avaliação", "-A:"),
        (" P ", "-P:"),
    ],
)
def test_secao_fora_do_padrao_e_normalizada(secao: str, abaixo_de: str) -> None:
    problema = Problema(secao=secao, severidade="aviso", descricao="incoerência sintética")
    anotada = anotar(NOTA_COMPLETA, [problema])
    assert anotada.count("incoerência sintética") == 1
    assert "PROBLEMAS NO DOCUMENTO" not in anotada
    linhas = anotada.splitlines()
    indice = next(i for i, linha in enumerate(linhas) if "incoerência sintética" in linha)
    marcadores = [
        linha for linha in linhas[:indice] if linha[:3] in {"-F:", "-S:", "-O:", "-A:", "-P:"}
    ]
    assert marcadores[-1].startswith(abaixo_de)


def test_secao_desconhecida_nao_some() -> None:
    problema = Problema(secao="X", severidade="aviso", descricao="achado sem seção")
    anotada = anotar(NOTA_COMPLETA, [problema])
    assert anotada.splitlines()[0] == "<<PROBLEMAS NO DOCUMENTO>>"
    assert anotada.count("achado sem seção") == 1
