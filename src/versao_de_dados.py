"""Versão de dados: monta o coleta.zip e escolhe o nome da versão de dados.

Pedido na issue #38. A rotina "Coleta dos dados" do Actions (.github/workflows/coleta.yml)
roda a coleta, usa esta ferramenta para montar o anexo e escolher o nome, e cria a versão
de dados (dados-AAAA-MM-DD) que a entrega automática (deploy.yml) baixa.

O coleta.zip leva só o que o src/montar_site.py lê: quadrados.geojson, quadrados.csv,
ruas.csv e resumo.txt (a lista ENTRADAS do montar_site), mais a pasta filtros/ com o
indice.json e as fatias (AAAA-MM.json, AAAA.json e tudo.json). Nenhum outro arquivo entra,
nem o ruas.geojson, que o site não usa. Falta um desses arquivos → para, sem zip.

O nome segue o dia em São Paulo: dados-2026-11-29; se já houver uma no mesmo dia,
dados-2026-11-29.2, .3...

Uso, a partir da raiz do repositório:

    .venv/Scripts/python src/versao_de_dados.py zip dados/coleta coleta.zip
    git tag --list | .venv/Scripts/python src/versao_de_dados.py nome
        (lê, um por linha, os nomes de versão que já existem, e escreve o nome novo)
"""

import re
import sys
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from montar_site import ENTRADAS, PASTA_DOS_FILTROS

# ---- Regras (mudou uma? registre em decisoes.md) ---------------------------------------

PREFIXO = "dados-"

# Horário de São Paulo: UTC-3 o ano todo (o horário de verão acabou em 2019). Fixo aqui
# para não depender da tabela de fusos, que o Windows não tem sem biblioteca a mais.
SAO_PAULO = timezone(timedelta(hours=-3))

# Os arquivos da pasta filtros/ que o site lê (ver src/coleta.py, gravar_filtros).
FATIAS = re.compile(r"(indice|tudo|\d{4}|\d{4}-\d{2})\.json")
INDICE = "indice.json"

# ---------------------------------------------------------------------------------------


class VersaoInvalida(ValueError):
    """A pasta da coleta não está completa. A mensagem diz o que fazer."""


def _faltando(nome):
    return VersaoInvalida(
        f"falta {nome} na pasta da coleta. Nenhum coleta.zip foi montado. "
        "O que fazer: rode a coleta de novo; se repetir, abra um \"Defeito numa ferramenta\" "
        "com esta mensagem."
    )


def arquivos_do_zip(pasta):
    """Os caminhos (relativos à `pasta`) que entram no coleta.zip, na ordem do zip."""
    pasta = Path(pasta)
    for nome in ENTRADAS:
        if not (pasta / nome).is_file():
            raise _faltando(nome)
    filtros = pasta / PASTA_DOS_FILTROS
    if not (filtros / INDICE).is_file():
        raise _faltando(f"{PASTA_DOS_FILTROS}/{INDICE}")
    fatias = sorted(
        f"{PASTA_DOS_FILTROS}/{arquivo.name}" for arquivo in filtros.iterdir()
        if arquivo.is_file() and FATIAS.fullmatch(arquivo.name)
    )
    return [*ENTRADAS, *fatias]


def montar_zip(pasta, destino):
    """Grava o coleta.zip em `destino` com os arquivos da `pasta` que o site lê.

    Confere tudo antes de gravar e grava primeiro num arquivo provisório: se algo falhar,
    nenhum zip fica no lugar. Devolve a lista de arquivos que entraram.
    """
    pasta, destino = Path(pasta), Path(destino)
    nomes = arquivos_do_zip(pasta)
    provisorio = destino.with_name(destino.name + ".parcial")
    try:
        with zipfile.ZipFile(provisorio, "w", compression=zipfile.ZIP_DEFLATED) as arquivo:
            for nome in nomes:
                arquivo.write(pasta / nome, nome)
        provisorio.replace(destino)
    finally:
        provisorio.unlink(missing_ok=True)
    return nomes


def hoje_em_sao_paulo(agora=None):
    """O dia de hoje em São Paulo (`agora` com fuso; padrão: o relógio do computador)."""
    agora = agora or datetime.now(timezone.utc)
    return agora.astimezone(SAO_PAULO).date()


def nome_da_versao(dia: date, existentes):
    """dados-AAAA-MM-DD, ou .2, .3... se já houver versão com esse nome em `existentes`."""
    base = f"{PREFIXO}{dia.isoformat()}"
    usados = {nome.strip() for nome in existentes}
    nome, n = base, 1
    while nome in usados:
        n += 1
        nome = f"{base}.{n}"
    return nome


def main(argv=None, *, agora=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) == 3 and argv[0] == "zip":
        try:
            nomes = montar_zip(argv[1], argv[2])
        except VersaoInvalida as erro:
            print(f"ERRO: {erro}", file=sys.stderr)
            return 1
        tamanho = Path(argv[2]).stat().st_size / 1024**2
        print(f"{Path(argv[2]).name} montado com {len(nomes)} arquivos ({tamanho:.1f} MB).")
        return 0
    if argv == ["nome"]:
        print(nome_da_versao(hoje_em_sao_paulo(agora), sys.stdin.read().splitlines()))
        return 0
    print(
        "ERRO: comando não reconhecido. O que fazer: use "
        "\"zip PASTA_DA_COLETA DESTINO.zip\" ou \"nome\" (veja o começo de src/versao_de_dados.py).",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
