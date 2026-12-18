#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Validador do Agente 06 — Gerente Orquestrador (material do validador humano).

Este script NÃO é o agente e NÃO importa o código dele. Duas frentes:

A) Consolidação fiel: lê os quatro relatórios-fonte (ruptura, reposição,
   cotação e pedidos) e o relatorio_consolidado.md, extrai os números de
   cada um com parsing próprio e confere que TODO número do consolidado
   é igual ao da sua fonte — referência única, itens monitorados,
   rupturas e SKUs em CRÍTICA, contagem por nível, alertas/sugestões/
   pedir já, itens cotados e total da cotação, aprovados/recusados,
   pedidos (número, fornecedor, itens e total de cada um) e total geral.

B) Falha limpa da cadeia, em pastas temporárias (base oficial intacta):
   - sem transito.csv nos dados: o orquestrador tem de parar nomeando o
     Agente 01, sair com código 2 e NÃO gerar consolidado;
   - sem aprovacao_cotacao.csv nos dados: a cadeia anda (01–03 geram
     suas saídas na pasta temporária) e o orquestrador para nomeando o
     Agente 04, código 2, sem consolidado — nada de consolidado parcial
     apresentado como completo.

Uso: python3 validacao/validar_agente_06.py [--dados PASTA]
Sai com código 0 se tudo confere; 1 listando as divergências.
Somente biblioteca padrão do Python 3.
"""

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
falhas = []


def confere(condicao, mensagem):
    print(("✔ " if condicao else "✘ ") + mensagem)
    if not condicao:
        falhas.append(mensagem)


def moeda(txt):
    return Decimal(txt.replace("R$", "").strip().strip("*").strip()
                   .replace(".", "").replace(",", "."))


def fmt_moeda(d):
    s = f"{d:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def celulas(l):
    return [c.strip() for c in l.strip().strip("|").split("|")]


def secao(texto, titulo):
    resto = texto.split(f"## {titulo}", 1)[1]
    fim = resto.find("\n## ", 1)
    return resto if fim == -1 else resto[:fim]


def tabela_pedidos(trecho):
    """Linhas '| PC-...' de uma tabela de resumo de pedidos."""
    pedidos = []
    for l in trecho.splitlines():
        if l.startswith("| PC-"):
            c = celulas(l)
            pedidos.append((c[0], c[1], int(c[2].strip("*")), moeda(c[3])))
    return pedidos


def main():
    parser = argparse.ArgumentParser(
        description="Validador do Agente 06 — Gerente Orquestrador")
    parser.add_argument("--dados", default=str(BASE / "dados"),
                        help="pasta com os CSVs da base (cenários de falha)")
    parser.add_argument(
        "--saidas", default=str(BASE / "agentes" / "saidas"),
        help="pasta com os relatórios dos Agentes 01–04 e o consolidado")
    args = parser.parse_args()
    dados = Path(args.dados)
    saidas = Path(args.saidas)

    t01 = (saidas / "relatorio_ruptura.md").read_text(encoding="utf-8")
    t02 = (saidas / "relatorio_reposicao.md").read_text(encoding="utf-8")
    t03 = (saidas / "relatorio_cotacao.md").read_text(encoding="utf-8")
    t04 = (saidas / "relatorio_pedidos.md").read_text(encoding="utf-8")
    tc = (saidas / "relatorio_consolidado.md").read_text(encoding="utf-8")

    # ---------- A) extração independente das fontes ----------
    refs = {}
    for nome, t in (("ruptura", t01), ("reposicao", t02), ("cotacao", t03),
                    ("pedidos", t04)):
        refs[nome] = re.search(r"Data de referência: (\d{2}/\d{2}/\d{4})",
                               t).group(1)
    confere(len(set(refs.values())) == 1,
            f"data de referência única nos 4 relatórios: {refs}")
    referencia = next(iter(refs.values()))

    monitorados = int(re.search(r"Itens monitorados: (\d+)", t01).group(1))
    m = re.search(r"Hoje (\d+) itens em ruptura, (\d+) itens em nível "
                  r"crítico", t01)
    rupturas, criticos_qtd = int(m.group(1)), int(m.group(2))
    niveis = {}
    for l in secao(t01, "Resumo por urgência").splitlines():
        if l.startswith("|"):
            c = celulas(l)
            if len(c) == 2 and c[1].isdigit():
                niveis[c[0]] = int(c[1])
    criticos = [celulas(l)[0]
                for l in secao(t01, "CRÍTICA").splitlines()
                if l.startswith("|") and "SKU" not in l
                and "---" not in l]

    alertas = int(re.search(r"Alertas do Agente 01 considerados: (\d+)",
                            t02).group(1))
    m = re.search(r"> (\d+) sugestões de compra a partir dos alertas do "
                  r"Agente 01; (\d+) com data limite já vencida", t02)
    sugestoes, pedir_ja = int(m.group(1)), int(m.group(2))

    m = re.search(r"> (\d+) itens cotados a partir das sugestões do "
                  r"Agente 02; custo total recomendado (R\$ [\d.,]+)\. "
                  r"(\d+) com mais de uma cotação, (\d+) só com o "
                  r"fornecedor usual", t03)
    cot_itens, cot_total = int(m.group(1)), moeda(m.group(2))
    cot_conc, cot_usual = int(m.group(3)), int(m.group(4))

    m = re.search(r"Itens aprovados: (\d+) · Itens recusados: (\d+) · "
                  r"Pedidos gerados: (\d+)", t04)
    aprovados, recusados_q, pedidos_q = (int(m.group(1)), int(m.group(2)),
                                         int(m.group(3)))
    total_geral = moeda(re.search(r"total geral (R\$ [\d.,]+)",
                                  t04).group(1))
    pedidos_fonte = tabela_pedidos(secao(t04, "Resumo dos pedidos"))
    recusados_fonte = []
    if "## Itens recusados pelo humano" in t04:
        recusados_fonte = [
            celulas(l)[0]
            for l in secao(t04, "Itens recusados pelo humano "
                                "(fora dos pedidos)").splitlines()
            if l.startswith("|") and "SKU" not in l and "---" not in l]

    # ---------- A) conferência do consolidado ----------
    confere(f"Data de referência: {referencia}" in tc,
            "consolidado usa a data de referência comum dos relatórios")
    confere(f"dos {monitorados} itens monitorados, {rupturas} em "
            f"ruptura ({criticos_qtd} em nível crítico)" in tc,
            "resumo executivo: monitorados, rupturas e críticos do Ag. 01")
    confere(f"{sugestoes} sugestões de compra a partir de {alertas} "
            f"alertas; {pedir_ja} com data limite vencida" in tc,
            "etapa 02 do consolidado = relatório de reposição")
    confere(f"{cot_itens} itens cotados; custo total recomendado "
            f"{fmt_moeda(cot_total)}; {cot_conc} com mais de uma "
            f"cotação, {cot_usual} só com o fornecedor usual" in tc,
            "etapa 03 do consolidado = relatório de cotação")
    confere(f"{pedidos_q} pedidos-rascunho de {aprovados} itens "
            f"aprovados; total geral {fmt_moeda(total_geral)}; "
            f"{recusados_q} item(ns) recusado(s)" in tc,
            "etapa 04 do consolidado = relatório de pedidos")
    niveis_ok = all(f"| {rotulo} | {qtd} |" in tc
                    for rotulo, qtd in niveis.items())
    confere(niveis_ok,
            f"tabela de níveis do consolidado = resumo do Ag. 01 {niveis}")
    confere(", ".join(criticos) in tc,
            f"alerta de CRÍTICA lista os SKUs da fonte: {criticos}")
    confere(f"**Pedir já** (Agente 02): {pedir_ja} sugestões" in tc,
            "alerta de pedir já = relatório de reposição")
    if recusados_fonte:
        confere(", ".join(recusados_fonte) in tc,
                f"alerta de recusados lista {recusados_fonte}")
    pedidos_cons = tabela_pedidos(
        secao(tc, "Pedidos aguardando aprovação de envio "
                  "(rascunhos do Agente 04)"))
    confere(pedidos_cons == pedidos_fonte,
            f"tabela de pedidos do consolidado = resumo do Ag. 04 "
            f"({len(pedidos_fonte)} pedidos)")
    confere(f"| **Total geral** | — | **{aprovados}** | "
            f"**{fmt_moeda(total_geral)}** |" in tc,
            "linha de total geral do consolidado confere")
    confere("não recalculou nada da base nem acrescentou fato novo"
            in tc, "fronteira do orquestrador declarada no consolidado")

    # ---------- B) cenários de falha da cadeia ----------
    script = BASE / "agentes" / "agente_06_orquestrador.py"

    # B1) sem transito.csv: para no Agente 01.
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        dados_tmp = tmp / "dados"
        shutil.copytree(dados, dados_tmp)
        (dados_tmp / "transito.csv").unlink()
        saidas_tmp = tmp / "saidas"
        proc = subprocess.run(
            [sys.executable, str(script), "--dados", str(dados_tmp),
             "--saidas", str(saidas_tmp)], capture_output=True, text=True)
        confere(proc.returncode == 2,
                f"B1 sem transito.csv: orquestrador sai com código 2 "
                f"(obtido: {proc.returncode})")
        confere("Agente 01" in proc.stderr,
                "B1: o erro nomeia o Agente 01 como a etapa que falhou")
        confere(not (saidas_tmp / "relatorio_consolidado.md").exists(),
                "B1: nenhum consolidado gerado")

    # B2) sem aprovacao_cotacao.csv: anda até o Agente 04 e para nele.
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        dados_tmp = tmp / "dados"
        shutil.copytree(dados, dados_tmp)
        (dados_tmp / "aprovacao_cotacao.csv").unlink()
        saidas_tmp = tmp / "saidas"
        proc = subprocess.run(
            [sys.executable, str(script), "--dados", str(dados_tmp),
             "--saidas", str(saidas_tmp)], capture_output=True, text=True)
        confere(proc.returncode == 2,
                f"B2 sem aprovação: orquestrador sai com código 2 "
                f"(obtido: {proc.returncode})")
        confere("Agente 04" in proc.stderr,
                "B2: o erro nomeia o Agente 04 como a etapa que falhou")
        confere(not (saidas_tmp / "relatorio_consolidado.md").exists(),
                "B2: nenhum consolidado gerado (sem consolidado parcial)")
        anteriores = all((saidas_tmp / r).exists() for r in
                         ("relatorio_ruptura.md", "relatorio_reposicao.md",
                          "relatorio_cotacao.md"))
        confere(anteriores,
                "B2: as saídas dos Agentes 01–03 foram geradas antes da "
                "parada (a cadeia andou na ordem)")

    print()
    if falhas:
        print(f"VALIDAÇÃO COM DIVERGÊNCIAS: {len(falhas)}")
        for f in falhas:
            print(f" - {f}")
        return 1
    print("VALIDAÇÃO OK: nenhuma divergência.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
