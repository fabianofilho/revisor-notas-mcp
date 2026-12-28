"""As duas tools: validar a nota e anotar correções."""

from __future__ import annotations

from pydantic import BaseModel, Field

from revisor_notas_mcp.parser.soap import SECOES, letra_do_marcador, parse
from revisor_notas_mcp.rules.checklist import Problema, validar

AVISO = (
    "Confere só o preenchimento do template. Não avalia o diagnóstico nem a conduta: isso é "
    "de quem assina a nota."
)


class RespostaValidacao(BaseModel):
    """Resultado da validação de uma nota."""

    total_erros: int
    total_avisos: int
    problemas: list[Problema]
    aviso: str = AVISO


class RespostaCorrecoes(BaseModel):
    """A nota com anotações inline, sem reescrever o texto original."""

    nota_anotada: str
    total_anotacoes: int = Field(description="Número de problemas; cada um aparece uma vez")
    aviso: str = AVISO


NOTA_VAZIA = Problema(secao="nota", severidade="erro", descricao="Nota vazia.")


def _letras(secao: str) -> list[str]:
    """'F, A, P', 'a', 'A: Avaliação' viram letras de seção; 'nota' vira lista vazia."""
    letras: list[str] = []
    for parte in secao.split(","):
        letra = parte.strip().lstrip("-\u2013\u2014").strip()[:1].upper()
        if parte.strip().lower() != "nota" and letra in SECOES and letra not in letras:
            letras.append(letra)
    return letras


def _formatar(problema: Problema, *, com_secao: bool = False) -> str:
    marca = "ERRO" if problema.severidade == "erro" else "AVISO"
    rotulo = f" [{problema.secao}]" if com_secao else ""
    sufixo = f" → {problema.sugestao}" if problema.sugestao else ""
    return f"    <<{marca}{rotulo}: {problema.descricao}{sufixo}>>"


def anotar(texto_nota: str, problemas: list[Problema]) -> str:
    """Insere cada problema uma única vez, sem alterar nenhuma linha original.

    O problema vai para o fim da primeira seção que ele cita e que existe na nota
    (mesmo critério de marcador do parser). O que não tem seção na nota (seção
    ausente, problema do documento) vai
    para o bloco <<PROBLEMAS NO DOCUMENTO>> no topo, para nada se perder.
    """
    linhas = texto_nota.splitlines()
    marcadores = [(i, letra_do_marcador(linha)) for i, linha in enumerate(linhas)]
    inicios = [i for i, letra in marcadores if letra is not None]

    # Fim de cada seção: a linha antes do próximo marcador, ignorando linhas em branco.
    fim_da_secao: dict[str, int] = {}
    for posicao, (inicio, letra) in enumerate((i, x) for i, x in marcadores if x is not None):
        if letra in fim_da_secao:
            continue  # marcador repetido: vale o primeiro, como no parser
        proximo = inicios[posicao + 1] if posicao + 1 < len(inicios) else len(linhas)
        fim = proximo - 1
        while fim > inicio and not linhas[fim].strip():
            fim -= 1
        fim_da_secao[letra] = fim

    abaixo_de: dict[int, list[Problema]] = {}
    gerais: list[Problema] = []
    for problema in problemas:
        presentes = [letra for letra in _letras(problema.secao) if letra in fim_da_secao]
        if presentes:
            abaixo_de.setdefault(fim_da_secao[presentes[0]], []).append(problema)
        else:
            gerais.append(problema)

    saida: list[str] = []
    if gerais:
        saida.append("<<PROBLEMAS NO DOCUMENTO>>")
        saida.extend(_formatar(p, com_secao=p.secao != "nota") for p in gerais)
    for indice, linha in enumerate(linhas):
        saida.append(linha)
        for problema in abaixo_de.get(indice, []):
            saida.append(_formatar(problema, com_secao=len(_letras(problema.secao)) > 1))
    return "\n".join(saida)


def _problemas(texto_nota: str) -> list[Problema]:
    return validar(parse(texto_nota)) if texto_nota.strip() else [NOTA_VAZIA]


async def validar_nota_soap(texto_nota: str) -> RespostaValidacao:
    """Confere o preenchimento de uma nota SOAP e devolve o que falta."""
    problemas = _problemas(texto_nota)
    return RespostaValidacao(
        total_erros=sum(1 for p in problemas if p.severidade == "erro"),
        total_avisos=sum(1 for p in problemas if p.severidade == "aviso"),
        problemas=problemas,
    )


async def sugerir_correcoes(texto_nota: str) -> RespostaCorrecoes:
    """Devolve a nota com anotações inline. Não reescreve o texto original."""
    problemas = _problemas(texto_nota)
    return RespostaCorrecoes(
        nota_anotada=anotar(texto_nota, problemas), total_anotacoes=len(problemas)
    )
