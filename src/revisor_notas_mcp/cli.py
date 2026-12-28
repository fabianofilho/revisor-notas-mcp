"""CLI de administração: validar notas de exemplo fora do MCP."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import typer

from revisor_notas_mcp.mcp_server.tools.validacao import sugerir_correcoes, validar_nota_soap

app = typer.Typer(help="Administração do revisor-notas-mcp", no_args_is_help=True)


def _ler_nota(caminho: Path | None) -> str:
    """Lê do arquivo ou da entrada padrão. Nada é gravado de volta."""
    if caminho is not None:
        return caminho.read_text(encoding="utf-8")
    if sys.stdin.isatty():
        typer.echo("Cole a nota e finalize com Ctrl-D:", err=True)
    return sys.stdin.read()


@app.command()
def validar(
    arquivo: Path | None = typer.Argument(default=None, help="Arquivo da nota; vazio lê do stdin"),
) -> None:
    """Valida uma nota e imprime os problemas."""
    resposta = asyncio.run(validar_nota_soap(_ler_nota(arquivo)))
    typer.echo(f"{resposta.total_erros} erro(s), {resposta.total_avisos} aviso(s)")
    for problema in resposta.problemas:
        cor = typer.colors.RED if problema.severidade == "erro" else typer.colors.YELLOW
        typer.secho(f"  [{problema.secao}] {problema.descricao}", fg=cor)
        if problema.sugestao:
            typer.echo(f"        → {problema.sugestao}")


@app.command()
def anotar(
    arquivo: Path | None = typer.Argument(default=None, help="Arquivo da nota; vazio lê do stdin"),
) -> None:
    """Imprime a nota com anotações inline."""
    resposta = asyncio.run(sugerir_correcoes(_ler_nota(arquivo)))
    typer.echo(resposta.nota_anotada)


if __name__ == "__main__":
    app()
