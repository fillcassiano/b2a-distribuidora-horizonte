#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Validador do Agente 03 — Cotação (material do validador humano).

Este script NÃO é o agente: ele pode ler o gabarito (o agente nunca lê).
Confere, de forma independente (sem importar o código do agente):
  1) o conjunto de SKUs cotados é exatamente o conjunto de alertas do
     Agente 01 segundo o gabarito: 8 rupturas (seção 1) + 8 abaixo do mínimo
     (seção 2) = 16 SKUs; "revisar mínimo" (seção 3) e "sem mínimo" (seção 4)
     não aparecem;
  2) a quantidade de cada linha é a mesma do relatório do Agente 02;
  3) o custo total de cada linha = quantidade × preço, recalculado do zero:
     preço do fornecedor usual = custo de produtos.csv; outros fornecedores
     só se estiverem em cotacoes.csv (se o arquivo existir);
  4) o fornecedor recomendado é o de menor custo total (empate: menor prazo,
     depois menor id), recalculado aqui;
  5) o preço unitário, o prazo e a data de chegada da linha batem com a base;
  6) nenhum fornecedor aparece sem preço na base (nada de preço inventado);
  7) o total geral do resumo = soma dos custos totais das linhas;
  8) a fronteira está declarada (recomenda; não fecha compra nem emite pedido).

Uso: python3 validacao/validar_agente_03.py [--dados PASTA]
Sai com código 0 se tudo confere; 1 listando as divergências.
Somente biblioteca padrão do Python 3.
"""

import argparse
import csv
import re
import sys
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
falhas = []


def confere(condicao, mensagem):
    print(("✔ " if condicao else "✘ ") + mensagem)
    if not condicao:
        falhas.append(mensagem)


def ler(pasta, nome):
    with (pasta / nome).open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def skus_da_secao(texto, inicio, fim):
    trecho = texto.split(inicio, 1)[1].split(fim, 1)[0]
    return set(re.findall(r"`([A-Z]{3}-\d{3})`", trecho))


def moeda(s):
    """'R$ 1.234,56' -> Decimal('1234.56')."""
    return Decimal(s.replace("R$", "").strip().replace(".", "").replace(",", "."))


def secao(texto, titulo):
    return texto.split(titulo, 1)[1].split("\n## ", 1)[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dados", default=str(BASE / "dados"))
    args = ap.parse_args()
    dados = Path(args.dados)
    saidas = BASE / "agentes" / "saidas"

    gabarito = (dados / "gabarito_validacao.md").read_text(encoding="utf-8")
    rupturas = skus_da_secao(gabarito, "## 1.", "## 2.")
    abaixo = skus_da_secao(gabarito, "## 2.", "## 3.")
    revisar = skus_da_secao(gabarito, "## 3.", "## 4.")
    sem_minimo = skus_da_secao(gabarito, "## 4.", "## 5.")
    esperado = rupturas | abaixo
    confere(len(esperado) == 16,
            f"gabarito: 8 rupturas + 8 abaixo do mínimo = {len(esperado)} SKUs esperados")

    # --- Base, recalculada do zero -------------------------------------------
    produtos = {r["sku"]: r for r in ler(dados, "produtos.csv")}
    forn = {r["fornecedor_id"]: r for r in ler(dados, "fornecedores.csv")}
    cot = {}
    arq_cot = dados / "cotacoes.csv"
    if arq_cot.exists():
        for r in ler(dados, "cotacoes.csv"):
            cot.setdefault(r["sku"], {})[r["fornecedor_id"]] = (
                Decimal(r["preco_unitario"]), int(r["prazo_dias"]))

    # --- Relatório do Agente 02 (quantidades de entrada) ---------------------
    rep = (saidas / "relatorio_reposicao.md").read_text(encoding="utf-8")
    referencia = datetime.strptime(
        re.search(r"Data de referência: (\d{2}/\d{2}/\d{4})", rep).group(1),
        "%d/%m/%Y").date()
    qtd02 = {s: int(q.replace(".", "")) for s, q in re.findall(
        r"^\| ([A-Z]{3}-\d{3}) \| .*? \| \*\*([\d.]+) \w+\*\*", rep, flags=re.M)}

    # --- Relatório do Agente 03 ----------------------------------------------
    texto = (saidas / "relatorio_cotacao.md").read_text(encoding="utf-8")
    mapa = secao(texto, "## Mapa de cotação")
    linhas = re.findall(
        r"^\| ([A-Z]{3}-\d{3}) \| .*? \| (?:CRÍTICA|ALTA|MÉDIA|BAIXA) "
        r"\| ([\d.]+) (\w+) \| .*? \((F\d{2})\) \| (R\$ [\d.,]+) "
        r"\| \*\*(R\$ [\d.,]+)\*\* \| (\d+) dias \| (\d{2}/\d{2}/\d{4}) "
        r"\| (custo cadastrado|cotação) \| (\d+) \|", mapa, flags=re.M)
    achados = {l[0]: l for l in linhas}

    confere(set(achados) == esperado,
            f"conjunto cotado = alertas do Agente 01 ({len(achados)} de "
            f"{len(esperado)}); faltando: {sorted(esperado - set(achados))}; "
            f"sobrando: {sorted(set(achados) - esperado)}")
    for sku in sorted(revisar | sem_minimo):
        confere(sku not in achados,
                f"{sku} (revisar mínimo/sem mínimo no gabarito) sem cotação")
    confere(set(qtd02) == set(achados),
            "mesmos SKUs do relatório do Agente 02 (entrada) e do Agente 03 (saída)")

    erros_qtd, erros_total, erros_rec, erros_base, erros_chegada = [], [], [], [], []
    soma = Decimal("0")
    for sku, (_, qtd, _u, fid, preco, total, prazo, chegada, fonte, ncot) in sorted(achados.items()):
        qtd = int(qtd.replace(".", ""))
        usual = produtos[sku]["fornecedor_id"]
        # Opções recalculadas: usual (custo) + cotações do arquivo.
        ops = {usual: (Decimal(produtos[sku]["custo"]), int(forn[usual]["prazo_prometido_dias"]))}
        ops.update(cot.get(sku, {}))
        esperado_rec = min(ops, key=lambda f: (ops[f][0] * qtd_ref(qtd02, sku, qtd), ops[f][1], f))
        p_esp, prazo_esp = ops[esperado_rec]
        if qtd != qtd02.get(sku):
            erros_qtd.append(sku)
        if moeda(total) != p_esp * qtd:
            erros_total.append(sku)
        if fid != esperado_rec:
            erros_rec.append(sku)
        if moeda(preco) != p_esp or int(prazo) != prazo_esp or int(ncot) != len(ops):
            erros_base.append(sku)
        if datetime.strptime(chegada, "%d/%m/%Y").date() != referencia + timedelta(days=prazo_esp):
            erros_chegada.append(sku)
        soma += moeda(total)

    n = len(achados)
    confere(not erros_qtd, f"quantidades iguais às do Agente 02 ({n - len(erros_qtd)} de {n})"
            + (f" — divergem: {erros_qtd}" if erros_qtd else ""))
    confere(not erros_total, f"custo total = quantidade × preço, recálculo independente "
            f"({n - len(erros_total)} de {n})" + (f" — divergem: {erros_total}" if erros_total else ""))
    confere(not erros_rec, f"fornecedor recomendado = menor custo total "
            f"({n - len(erros_rec)} de {n})" + (f" — divergem: {erros_rec}" if erros_rec else ""))
    confere(not erros_base, f"preço, prazo e nº de cotações batem com a base "
            f"({n - len(erros_base)} de {n})" + (f" — divergem: {erros_base}" if erros_base else ""))
    confere(not erros_chegada, f"chegada prevista = referência + prazo "
            f"({n - len(erros_chegada)} de {n})" + (f" — divergem: {erros_chegada}" if erros_chegada else ""))

    m = re.search(r"custo total recomendado (R\$ [\d.,]+)", texto)
    confere(bool(m) and moeda(m.group(1)) == soma,
            f"total geral do resumo = soma das linhas ({soma})")
    confere("não fecha compra nem emite pedido" in texto,
            "fronteira declarada no relatório (recomenda; não fecha compra nem emite pedido)")

    print()
    if falhas:
        print(f"VALIDAÇÃO FALHOU: {len(falhas)} divergência(s).")
        return 1
    print("VALIDAÇÃO OK: nenhuma divergência.")
    return 0


def qtd_ref(qtd02, sku, qtd):
    """Quantidade de referência para o recálculo: a do Agente 02 (entrada)."""
    return qtd02.get(sku, qtd)


if __name__ == "__main__":
    sys.exit(main())
