# revisor-notas-mcp

Servidor MCP que confere o preenchimento de notas clínicas no formato SOAP (F/S/O/A/P):
campos obrigatórios, formato do CID, itens do plano e rodapé. São regras fixas, sem IA, e
roda inteiramente na sua máquina.

> ### ⚠️ Confere o preenchimento, não a decisão clínica
>
> - Não avalia o diagnóstico, o exame nem a conduta. Nota sem aviso não é nota correta.
> - **A responsabilidade pela nota continua sendo de quem assina.**
> - O projeto foi escrito em torno de um template específico de telemedicina. Se o seu
>   formato for outro, as regras precisam ser ajustadas.

## Requisitos

| O quê | Versão | Para quê |
| --- | --- | --- |
| Python | 3.12+ | runtime |
| [uv](https://docs.astral.sh/uv/) | recente | dependências e venv |

Sem banco de dados, sem sync e sem timer systemd: este projeto não persiste nada e só roda
quando o cliente MCP chama uma tool.

## Instalação

A distribuição é por clone + `uv` (não há pacote no PyPI).

```bash
git clone https://github.com/fabianofilho/revisor-notas-mcp.git
cd revisor-notas-mcp
uv sync
cp .env.example .env
```

## Configuração

| Variável | Padrão | Observação |
| --- | --- | --- |
| `LOG_LEVEL` | `INFO` | nada do texto da nota vai para o log |

```bash
uv run revisor-cli validar nota.txt           # ou cole a nota no stdin
uv run revisor-cli anotar nota.txt            # nota com anotações inline
```

### Ligando ao Claude Code

```bash
claude mcp add revisor-notas --scope user \
  -- uv --directory /caminho/para/revisor-notas-mcp run revisor-notas-mcp
```

## Uso

### `validar_nota_soap(texto_nota: str)`

Lista o que falta ou está fora do template, cada item com seção, severidade e sugestão.

### `sugerir_correcoes(texto_nota: str)`

A mesma nota com os problemas de `validar_nota_soap` inseridos como linhas `<<ERRO: ...>>`
ou `<<AVISO: ...>>`. **Não reescreve o texto original**: nenhuma linha da nota é alterada,
e quem decide o que mudar é quem assina.

- Cada problema aparece **uma única vez**, no fim da seção a que se refere.
- O que não tem onde ficar (cabeçalho ausente, seção ausente ou vazia sem marcador,
  seção fora do padrão) vai para um bloco `<<PROBLEMAS NO DOCUMENTO>>` no topo.
- `total_anotacoes` é o número de problemas, igual ao número de linhas `<<...>>` fora o
  título do bloco.

```text
<<PROBLEMAS NO DOCUMENTO>>
    <<ERRO [O]: Seção -O: ausente ou vazia. → Preencha a seção -O: conforme o template.>>
#TELEMEDICINA#
-F: Paciente refere cefaleia. Sem sinais de alarme.
...
-A: Cefaleia tensional (CID: R51).
-P:
1. Dipirona 500mg via oral se dor.
...
Atendimento realizado via telemedicina, não sendo possível aferição de sinais vitais.
    <<AVISO: Plano sem os itens numerados [2, 4, 5]. → O template prevê os itens 1 a 5, sendo o 5 o do atestado.>>
```

Saída real de uma nota sintética de teste, com linhas omitidas.

## As regras

Ficam em `rules/checklist.py`: cabeçalho, as cinco seções,
CID em formato válido, itens numerados do plano, item de sinais de alarme, rodapé fixo, e
os campos do subjetivo (medicações em uso, antecedentes, alergia, hábitos).

## Limitações conhecidas

**O parser espera um template específico.** Ele tolera variação de formatação (marcador
com ou sem hífen, caixa baixa, espaço sobrando), mas as regras de conteúdo (quais campos
são obrigatórios, qual rodapé, quais itens no plano) foram escritas para um template de
telemedicina. Adaptar para outro formato significa mexer em `rules/checklist.py`.

**A validação de CID é sintática, não semântica.** Ela confere o formato (letra + dois
dígitos, com subcategoria opcional), não se o código corresponde ao diagnóstico escrito.

**Nada é cacheado.** Cada chamada reprocessa a nota do zero, porque cachear significaria
guardar o texto, e isso o projeto não faz.

## Privacidade

Este é o ponto central do projeto, e ele está em código e em teste, não só aqui:

- **Nenhuma chamada de rede.** O servidor não fala com ninguém além do cliente MCP. O
  cliente, sim: o Claude recebe o texto que você cola na conversa. Não cole dado que
  identifique o paciente.
- **Nada é gravado.** Sem banco, sem cache em disco, sem log do conteúdo. O processamento
  é em memória, por chamada. Há um teste que confere que nenhum trecho da nota aparece em
  log.
- **Fixtures de teste são sintéticas**, nunca dado real, nem anonimizado.
- Sem telemetria, sem analytics.

## Segurança

Veja [SECURITY.md](SECURITY.md) para reportar uma vulnerabilidade. As mudanças por versão
estão no [CHANGELOG.md](CHANGELOG.md).

## Contribuindo

Veja [CONTRIBUTING.md](CONTRIBUTING.md). A regra mais importante e sem exceção: **nenhuma
fixture pode conter dado real de paciente**, nem anonimizado.

## Licença e atribuição

[Apache License 2.0](LICENSE): escolhida por o projeto tocar em dado de paciente, onde a
cláusula explícita de patente é mais protetiva.

Construído no contexto do [IA.med](https://iamed.cc).
