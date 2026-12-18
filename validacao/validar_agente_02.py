#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Validador do Agente 02 — Previsão e Reposição (material do validador humano).

Este script NÃO é o agente: ele pode ler o gabarito (o agente nunca lê).
Confere, de forma independente (sem importar o código do agente):
  1) o conjunto de SKUs com sugestão no relatório é exatamente o conjunto de
     alertas do Agente 01 segundo o gabarito: 8 rupturas (seção 1) + 8 abaixo
     do mínimo (seção 2) = 16 SKUs, sem nenhum a mais nem a menos;
  2) os itens "revisar mínimo" (seção 3) e "sem mínimo" (seção 4) do gabarito
     NÃO aparecem com sugestão;
  3) cada quantidade do relatório bate com a fórmula documentada, recalculada
     aqui do zero a partir dos CSVs:
       qtd = ceil(média diária 30d × 30 + mínimo − estoque − trânsito)
  4) fornecedor usual e prazo de cada linha batem com produtos.csv e
     fornecedores.csv.

Uso: python3 validacao/validar_agente_02.py
Sai com código 0 se tudo confere; 1 listando as divergências.
Somente biblioteca padrão do Python 3.
"""

import csv
import math
import re
import sys
from datetime import date, timedelta
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DADOS = BASE / "dados"
RELATORIO = BASE / "agentes" / "saidas" / "relatorio_reposicao.md"

falhas = []


def confere(condicao, mensagem):
    print(("✔ " if condicao else "✘ ") + mensagem)
    if not condicao:
        falhas.append(mensagem)


def ler(nome):
    with (DADOS / nome).open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def skus_da_secao(texto_gabarito, inicio, fim):
    trecho = texto_gabarito.split(inicio, 1)[1].split(fim, 1)[0]
    return set(re.findall(r"`([A-Z]{3}-\d{3})`", trecho))


def main():
    gabarito = (DADOS / "gabarito_validacao.md").read_text(encoding="utf-8")
    rupturas = skus_da_secao(gabarito, "## 1.", "## 2.")
    abaixo = skus_da_secao(gabarito, "## 2.", "## 3.")
    revisar = skus_da_secao(gabarito, "## 3.", "## 4.")
    sem_minimo = skus_da_secao(gabarito, "## 4.", "## 5.")
    esperado = rupturas | abaixo
    confere(len(rupturas) == 8 and len(abaixo) == 8 and len(esperado) == 16,
            f"gabarito: 8 rupturas + 8 abaixo do mínimo = {len(esperado)} SKUs esperados")

    # Recálculo independente da fórmula a partir dos CSVs.
    estoque = {r["sku"]: r for r in ler("estoque.csv")}
    produtos = {r["sku"]: r for r in ler("produtos.csv")}
    fornecedores = {r["fornecedor_id"]: r for r in ler("fornecedores.csv")}
    vendas = ler("vendas.csv")
    referencia = max(date.fromisoformat(r["data"]) for r in vendas)
    corte = referencia - timedelta(days=29)
    v30 = {}
    for r in vendas:
        if date.fromisoformat(r["data"]) >= corte:
            v30[r["sku"]] = v30.get(r["sku"], 0) + int(r["quantidade"])
    transito = {}
    for r in ler("transito.csv"):
        transito[r["sku"]] = transito.get(r["sku"], 0) + int(r["quantidade"])

    esperado_qtd, esperado_forn = {}, {}
    for sku in esperado:
        e = estoque[sku]
        qtd = math.ceil(v30.get(sku, 0) / 30 * 30 + int(e["estoque_minimo"])
                        - int(e["estoque_atual"]) - transito.get(sku, 0))
        esperado_qtd[sku] = qtd
        fid = produtos[sku]["fornecedor_id"]
        esperado_forn[sku] = (fornecedores[fid]["nome"], fid,
                              int(fornecedores[fid]["prazo_prometido_dias"]))

    # Leitura do relatório gerado.
    texto = RELATORIO.read_text(encoding="utf-8")
    linhas = re.findall(
        r"^\| ([A-Z]{3}-\d{3}) \| .*? \| \*\*([\d.]+) \w+\*\* \| (.+?) \((F\d{2})\) "
        r"\| (\d+) dias \|", texto, flags=re.M)
    achados = {sku: (int(q.replace(".", "")), nome, fid, int(prazo))
               for sku, q, nome, fid, prazo in linhas}

    confere(set(achados) == esperado,
            f"conjunto com sugestão = alertas do Agente 01 ({len(achados)} de "
            f"{len(esperado)}); faltando: {sorted(esperado - set(achados))}; "
            f"sobrando: {sorted(set(achados) - esperado)}")
    for sku in sorted(revisar | sem_minimo):
        confere(sku not in achados,
                f"{sku} (revisar mínimo/sem mínimo no gabarito) sem sugestão")
    divergentes = [s for s in sorted(esperado & set(achados))
                   if achados[s][0] != esperado_qtd[s]]
    confere(not divergentes,
            "quantidades batem com a fórmula recalculada de forma independente"
            + (f" — divergem: {divergentes}" if divergentes else
               f" ({len(esperado & set(achados))} de {len(esperado)})"))
    forn_div = [s for s in sorted(esperado & set(achados))
                if achados[s][1:] != esperado_forn[s]]
    confere(not forn_div,
            "fornecedor usual e prazo batem com produtos.csv/fornecedores.csv"
            + (f" — divergem: {forn_div}" if forn_div else ""))
    confere("não emite pedido" in texto and "nem faz cotação" in texto,
            "fronteira declarada no relatório (sugere; não emite pedido nem cota)")

    print()
    if falhas:
        print(f"VALIDAÇÃO FALHOU: {len(falhas)} divergência(s).")
        return 1
    print("VALIDAÇÃO OK: nenhuma divergência.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
