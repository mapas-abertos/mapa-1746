"""Testes da versão de dados (issue #38): o coleta.zip, o nome da versão e a rotina do Actions.

Cada teste nasce de um item do "Quando está pronta" da issue, antes do código (TDD).
As pastas de saída daqui são fictícias. A rotina do Actions (coleta.yml) é conferida pelo
texto do arquivo: rodar de verdade, com a chave, fica para o teste manual do pull request.
"""

import re
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

import montar_site
import versao_de_dados
from test_coleta import rodar
from versao_de_dados import VersaoInvalida, hoje_em_sao_paulo, montar_zip, nome_da_versao

RAIZ = Path(__file__).resolve().parent.parent
ROTINA = RAIZ / ".github" / "workflows" / "coleta.yml"
DEPLOY = RAIZ / ".github" / "workflows" / "deploy.yml"

FILTROS_QUE_ENTRAM = ["filtros/indice.json", "filtros/tudo.json", "filtros/2025.json",
                      "filtros/2025-03.json"]


def pasta_ficticia(tmp_path, *, sem=(), extras=True):
    """Uma pasta de saída da coleta inventada, com arquivos a mais que não podem entrar."""
    pasta = tmp_path / "coleta"
    (pasta / "filtros").mkdir(parents=True)
    for nome in [*montar_site.ENTRADAS, *FILTROS_QUE_ENTRAM]:
        if nome not in sem:
            (pasta / nome).write_text(f"conteúdo de {nome}", encoding="utf-8")
    if extras:
        (pasta / "ruas.geojson").write_text("{}", encoding="utf-8")
        (pasta / "chamados_brutos.csv").write_text("id;latitude\n1;-22.9\n", encoding="utf-8")
        (pasta / "anotacoes.txt").write_text("rascunho", encoding="utf-8")
        (pasta / "outra").mkdir()
        (pasta / "outra" / "x.json").write_text("{}", encoding="utf-8")
        (pasta / "filtros" / "lixo.txt").write_text("x", encoding="utf-8")
        (pasta / "filtros" / "copia de 2025.json").write_text("{}", encoding="utf-8")
        (pasta / "filtros" / "velho").mkdir()
        (pasta / "filtros" / "velho" / "2024.json").write_text("{}", encoding="utf-8")
    return pasta


def nomes_no_zip(caminho):
    with zipfile.ZipFile(caminho) as arquivo:
        return sorted(arquivo.namelist())


# ---- 3. O coleta.zip tem só o que o montar_site lê, mais a pasta filtros/ --------------


def test_zip_tem_so_as_entradas_do_site_e_a_pasta_filtros(tmp_path):
    destino = tmp_path / "coleta.zip"
    montar_zip(pasta_ficticia(tmp_path), destino)
    assert nomes_no_zip(destino) == sorted([*montar_site.ENTRADAS, *FILTROS_QUE_ENTRAM])


def test_zip_segue_a_lista_do_montar_site():
    assert versao_de_dados.ENTRADAS is montar_site.ENTRADAS
    assert versao_de_dados.PASTA_DOS_FILTROS == montar_site.PASTA_DOS_FILTROS


def test_zip_guarda_o_conteudo_igual(tmp_path):
    pasta = pasta_ficticia(tmp_path)
    destino = tmp_path / "coleta.zip"
    montar_zip(pasta, destino)
    with zipfile.ZipFile(destino) as arquivo:
        for nome in arquivo.namelist():
            assert arquivo.read(nome) == (pasta / nome).read_bytes()


@pytest.mark.parametrize("falta", ["resumo.txt", "quadrados.geojson", "filtros/indice.json"])
def test_sem_um_arquivo_do_site_nao_monta_o_zip(tmp_path, falta):
    destino = tmp_path / "coleta.zip"
    with pytest.raises(VersaoInvalida) as erro:
        montar_zip(pasta_ficticia(tmp_path, sem=[falta]), destino)
    assert falta in str(erro.value) and "O que fazer" in str(erro.value)
    assert not destino.exists()


def test_zip_de_uma_coleta_monta_o_site_com_os_filtros(tmp_path):
    """O zip de uma coleta (fictícia, no DuckDB) abre como o deploy.yml abre e vira o site."""
    _, saida, _, _ = rodar(tmp_path)
    destino = tmp_path / "coleta.zip"
    montar_zip(saida, destino)
    entrada = tmp_path / "entrada"
    with zipfile.ZipFile(destino) as arquivo:
        arquivo.extractall(entrada)
    assert "ruas.geojson" not in nomes_no_zip(destino)
    site = tmp_path / "site"
    montar_site.montar_site(entrada, site, versao="v-teste")
    assert (site / "filtros" / "tudo.json").exists()
    assert (site / "filtros.js").exists()


def test_comando_zip(tmp_path, capsys):
    destino = tmp_path / "coleta.zip"
    codigo = versao_de_dados.main(["zip", str(pasta_ficticia(tmp_path)), str(destino)])
    assert codigo == 0
    assert nomes_no_zip(destino) == sorted([*montar_site.ENTRADAS, *FILTROS_QUE_ENTRAM])
    saida = capsys.readouterr().out
    assert "coleta.zip" in saida and "8 arquivos" in saida


def test_comando_zip_com_pasta_incompleta_para_com_erro(tmp_path, capsys):
    destino = tmp_path / "coleta.zip"
    pasta = pasta_ficticia(tmp_path, sem=["ruas.csv"])
    codigo = versao_de_dados.main(["zip", str(pasta), str(destino)])
    assert codigo == 1
    assert capsys.readouterr().err.startswith("ERRO: ")
    assert not destino.exists()


# ---- 4. O nome da versão de dados segue o dia em São Paulo -----------------------------


@pytest.mark.parametrize("agora, dia", [
    (datetime(2026, 11, 29, 15, 0, tzinfo=timezone.utc), date(2026, 11, 29)),
    # 01:00 em UTC ainda é 22:00 do dia anterior em São Paulo.
    (datetime(2026, 11, 30, 1, 0, tzinfo=timezone.utc), date(2026, 11, 29)),
    (datetime(2026, 11, 30, 3, 0, tzinfo=timezone.utc), date(2026, 11, 30)),
])
def test_dia_e_o_de_sao_paulo(agora, dia):
    assert hoje_em_sao_paulo(agora) == dia


@pytest.mark.parametrize("existentes, nome", [
    ([], "dados-2026-11-29"),
    (["v2026.11.29", "dados-2026-11-28"], "dados-2026-11-29"),
    (["dados-2026-11-29"], "dados-2026-11-29.2"),
    (["dados-2026-11-29", "dados-2026-11-29.2"], "dados-2026-11-29.3"),
    (["dados-2026-11-29.2", "dados-2026-11-29"], "dados-2026-11-29.3"),
])
def test_nome_da_versao(existentes, nome):
    assert nome_da_versao(date(2026, 11, 29), existentes) == nome


def test_comando_nome_le_as_versoes_que_ja_existem(capsys, monkeypatch):
    import io
    monkeypatch.setattr("sys.stdin", io.StringIO("dados-2026-11-29\nv2026.11.29\n\n"))
    agora = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
    assert versao_de_dados.main(["nome"], agora=agora) == 0
    assert capsys.readouterr().out == "dados-2026-11-29.2\n"


def test_deploy_continua_achando_a_versao_de_dados_mais_recente():
    """O deploy.yml pega a última dados-* publicada: dados-...-29.2 vem depois."""
    texto = DEPLOY.read_text(encoding="utf-8")
    assert 'select(.tagName | startswith("dados-"))' in texto
    assert "--pattern coleta.zip" in texto


# ---- A rotina do Actions (coleta.yml) ---------------------------------------------------


def rotina():
    return ROTINA.read_text(encoding="utf-8")


def passos():
    """Os passos da rotina, na ordem: [(nome, texto do passo)]."""
    texto = rotina().split("\n    steps:\n", 1)[1]
    blocos = re.split(r"\n(?=      - )", "\n" + texto)
    return [(re.search(r"name: (.*)", bloco).group(1) if "name:" in bloco else bloco.strip(),
             bloco) for bloco in blocos if bloco.strip()]


def posicao(trecho):
    achados = [i for i, (_, bloco) in enumerate(passos()) if trecho in bloco]
    assert len(achados) == 1, f"{trecho} em {len(achados)} passos"
    return achados[0]


# 5. Se a coleta falhar, nenhuma versão de dados é criada.
def test_versao_so_e_criada_depois_da_coleta_e_do_zip():
    coleta = posicao("python src/coleta.py")
    zip_ = posicao("python src/versao_de_dados.py zip")
    criar = posicao("gh release create")
    assert coleta < zip_ < criar


def test_nenhum_passo_segue_depois_de_uma_falha():
    texto = rotina()
    assert "continue-on-error" not in texto
    for proibido in ("always()", "failure()", "!cancelled()", "|| true", "set +e"):
        assert proibido not in texto


# 6. O log mostra só o resumo da coleta: nem a chave, nem chamado, nem coordenada.
def test_chave_so_chega_ao_passo_da_coleta_pela_variavel():
    texto = rotina()
    assert texto.count("secrets.GOOGLE_CHAVE_COLETA") == 1
    (bloco,) = [b for _, b in passos() if "secrets.GOOGLE_CHAVE_COLETA" in b]
    assert "python src/coleta.py" in bloco
    assert "GOOGLE_CHAVE_COLETA: ${{ secrets.GOOGLE_CHAVE_COLETA }}" in bloco
    # A chave nunca vai para a linha de comando nem para um arquivo.
    assert not re.search(r"(echo|printf|cat|>|tee).*\$\{?GOOGLE_CHAVE_COLETA", texto)


def test_log_nao_mostra_os_arquivos_da_coleta():
    texto = rotina()
    assert "set -x" not in texto
    for proibido in ("cat ", "head ", "tail ", "unzip -l", "ls ", "find "):
        assert proibido not in texto, proibido


# 7. Environment coleta, restrito à main, disparo manual e uma vez por semana de madrugada.
def test_usa_o_environment_coleta_com_o_segredo_e_a_variavel():
    texto = rotina()
    assert re.search(r"\n    environment: coleta\n", texto)
    assert "${{ vars.GOOGLE_PROJETO }}" in texto


def test_so_roda_na_main():
    assert "if: github.ref == 'refs/heads/main'" in rotina()


def test_roda_quando_o_responsavel_dispara_e_uma_vez_por_semana_de_madrugada():
    texto = rotina()
    assert "workflow_dispatch:" in texto
    crons = re.findall(r'- cron: "([^"]+)"', texto)
    assert len(crons) == 1
    minuto, hora, dia, mes, semana = crons[0].split()
    assert dia == "*" and mes == "*" and semana.isdigit(), "uma vez por semana"
    hora_em_sao_paulo = (int(hora) - 3) % 24  # o cron do GitHub é em UTC
    assert 0 <= hora_em_sao_paulo <= 5, "de madrugada em São Paulo"


def test_falta_do_segredo_ou_da_variavel_para_com_mensagem():
    (bloco,) = [b for _, b in passos() if "python src/coleta.py" in b]
    assert 'if [ -z "$GOOGLE_CHAVE_COLETA" ]' in bloco
    assert 'if [ -z "$GOOGLE_PROJETO" ]' in bloco
    assert bloco.count("::error::") >= 2


def test_nao_publica_o_site():
    texto = rotina()
    for proibido in ("uses: ./.github/workflows", "gh workflow run", "pages: write",
                     "deploy-pages"):
        assert proibido not in texto, proibido


def test_deploy_ordena_pela_data_de_publicacao_e_nao_pela_do_commit():
    """No GitHub, createdAt de uma versão é a data do commit marcado: duas coletas sobre a
    mesma main empatam. A ordem tem de ser pela publicação (publishedAt), sem rascunhos."""
    texto = DEPLOY.read_text(encoding="utf-8")
    assert "sort_by(.createdAt)" not in texto
    assert "sort_by(.publishedAt) | last" in texto
    assert "select(.isDraft | not)" in texto


def test_coleta_no_actions_tem_limite_de_gb_com_folga_e_explicado():
    (bloco,) = [b for _, b in passos() if "python src/coleta.py" in b]
    limite = re.search(r"--limite-gb (\d+)", bloco)
    assert limite and int(limite.group(1)) == 30
    assert "7,0 GB" in rotina()
