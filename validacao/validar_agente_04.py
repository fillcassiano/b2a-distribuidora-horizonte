#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Validador do Agente 04 — Pedidos de Compra (material do validador humano).

Este script NÃO é o agente e NÃO importa o código dele: recalcula tudo do
zero a partir da cotação (relatório do Agente 03), da aprovação humana
(dados/aprovacao_cotacao.csv) e dos CSVs da base (produtos.csv,
fornecedores.csv e, se existir, cotacoes.csv). Confere:
  1) o conjunto de itens nos pedidos é exatamente o conjunto de itens
     APROVADOS na aprovação; item RECUSADO está fora de todos os pedidos e
     aparece na seção de recusados, com a observação;
  2) o agrupamento é um pedido por fornecedor, só com itens daquele
     fornecedor;
  3) a numeração é PC-<ano da referência>-001, 002, ... na ordem crescente
     de fornecedor_id;
  4) a quantidade de cada linha é a aprovada (vazia na aprovação = cotada),
     o preço é o da cotação conferido com a base, e o custo da linha =
     quantidade aprovada × preço;
  5) o total de cada pedido = soma das suas linhas; o total geral = soma
     dos pedidos;
  6) a chegada prevista de cada linha = data de referência + prazo;
  7) condição de pagamento e pedido mínimo de cada pedido batem com
     fornecedores.csv;
  8) a fronteira está declarada (pedidos são rascunhos, não enviados ao
     fornecedor).

Uso: python3 validacao/validar_agente_04.py [--dados PASTA]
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


def moeda(s):
    """'R$ 1.234,56' -> Decimal('1234.56')."""
    return Decimal(s.replace("R$", "").strip().strip("*").strip()
                   .replace(".", "").replace(",", "."))


def numero(s):
    """'1.426' -> 1426."""
    return int(s.replace(".", "").strip())


def secao(texto, titulo):
    return texto.split(titulo, 1)[1].split("\n## ", 1)[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dados", default=str(BASE / "dados"))
    args = ap.parse_args()
    dados = Path(args.dados)
    saidas = BASE / "agentes" / "saidas"

    # --- Base, recalculada do zero -------------------------------------------
    produtos = {r["sku"]: r for r in ler(dados, "produtos.csv")}
    forn = {r["fornecedor_id"]: r for r in ler(dados, "fornecedores.csv")}
    cot = {}
    arq_cot = dados / "cotacoes.csv"
    if arq_cot.exists():
        for r in ler(dados, "cotacoes.csv"):
            cot.setdefault(r["sku"], {})[r["fornecedor_id"]] = (
                Decimal(r["preco_unitario"]), int(r["prazo_dias"]))

    def preco_prazo_base(sku, fid):
        """(preço, prazo) esperados pela base para o par SKU/fornecedor."""
        usual = produtos[sku]["fornecedor_id"]
        ops = {usual: (Decimal(produtos[sku]["custo"]),
                       int(forn[usual]["prazo_prometido_dias"]))}
        ops.update(cot.get(sku, {}))
        return ops.get(fid)

    # --- Cotação do Agente 03 (entrada do Agente 04) -------------------------
    rep = (saidas / "relatorio_cotacao.md").read_text(encoding="utf-8")
    referencia = datetime.strptime(
        re.search(r"Data de referência: (\d{2}/\d{2}/\d{4})", rep).group(1),
        "%d/%m/%Y").date()
    cotacao = {}
    for m in re.finditer(
            r"^\| ([A-Z]{3}-\d{3}) \| (.*?) \| (?:CRÍTICA|ALTA|MÉDIA|BAIXA) "
            r"\| ([\d.]+) (\w+) \| .*? \((F\d{2})\) \| (R\$ [\d.,]+) "
            r"\| \*\*(R\$ [\d.,]+)\*\* \| (\d+) dias \| (\d{2}/\d{2}/\d{4})",
            secao(rep, "## Mapa de cotação"), flags=re.M):
        cotacao[m.group(1)] = {
            "descricao": m.group(2), "qtd_cotada": numero(m.group(3)),
            "unidade": m.group(4), "fid": m.group(5),
            "preco": moeda(m.group(6)), "prazo": int(m.group(8)),
            "chegada": m.group(9),
        }
    confere(len(cotacao) == 16,
            f"cotação de entrada lida: {len(cotacao)} itens (esperados 16)")

    # --- Aprovação humana (entrada do Agente 04) ------------------------------
    aprovacao = {}
    for r in ler(dados, "aprovacao_cotacao.csv"):
        q = (r["quantidade_aprovada"] or "").strip()
        aprovacao[r["sku"]] = {
            "decisao": (r["decisao"] or "").strip(),
            "qtd": int(q) if q else None,
            "obs": (r["observacao"] or "").strip(),
        }
    confere(set(aprovacao) == set(cotacao),
            "aprovação cobre exatamente os SKUs da cotação "
            f"({len(aprovacao)} de {len(cotacao)})")
    esperados_aprovados = {s for s, a in aprovacao.items()
                           if a["decisao"] == "APROVADO"}
    esperados_recusados = {s for s, a in aprovacao.items()
                           if a["decisao"] == "RECUSADO"}

    # --- Relatório do Agente 04 ----------------------------------------------
    texto = (saidas / "relatorio_pedidos.md").read_text(encoding="utf-8")
    cab_pedidos = re.findall(
        r"^### (PC-\d{4}-\d{3}) — .* \((F\d{2})\)$", texto, flags=re.M)
    blocos = re.split(r"^### ", texto, flags=re.M)[1:]
    pedidos = {}   # numero -> {"fid":..., "itens": {sku: linha}, "total":...}
    for bloco in blocos:
        m = re.match(r"(PC-\d{4}-\d{3}) — .* \((F\d{2})\)", bloco)
        if not m:
            continue
        itens = {}
        for lm in re.finditer(
                r"^\| ([A-Z]{3}-\d{3}) \| (.*?) \| ([\d.]+) \w+ "
                r"\| (.+?) \| (R\$ [\d.,]+) \| \*\*(R\$ [\d.,]+)\*\* "
                r"\| (\d+) dias \| (\d{2}/\d{2}/\d{4}) \|",
                bloco, flags=re.M):
            cel_qtd = lm.group(4)
            itens[lm.group(1)] = {
                "descricao": lm.group(2), "qtd_cotada": numero(lm.group(3)),
                "qtd": numero(re.search(r"[\d.]+", cel_qtd).group(0)),
                "diverge_marcado": "≠" in cel_qtd,
                "preco": moeda(lm.group(5)), "total": moeda(lm.group(6)),
                "prazo": int(lm.group(7)), "chegada": lm.group(8),
            }
        mt = re.search(r"Total do pedido: \*\*(R\$ [\d.,]+)\*\*", bloco)
        mc = re.search(r"Condição de pagamento: (.+)", bloco)
        mm = re.search(r"Pedido mínimo do fornecedor: (R\$ [\d.,]+)", bloco)
        pedidos[m.group(1)] = {
            "fid": m.group(2), "itens": itens,
            "total": moeda(mt.group(1)) if mt else None,
            "condicao": mc.group(1).strip() if mc else None,
            "minimo": moeda(mm.group(1)) if mm else None,
        }

    # 1) conjuntos: aprovados dentro, recusados fora e listados ---------------
    nos_pedidos = [s for p in pedidos.values() for s in p["itens"]]
    confere(set(nos_pedidos) == esperados_aprovados
            and len(nos_pedidos) == len(set(nos_pedidos)),
            f"itens nos pedidos = itens APROVADOS ({len(set(nos_pedidos))} de "
            f"{len(esperados_aprovados)}); faltando: "
            f"{sorted(esperados_aprovados - set(nos_pedidos))}; sobrando: "
            f"{sorted(set(nos_pedidos) - esperados_aprovados)}")
    sec_rec = secao(texto, "## Itens recusados") if "## Itens recusados" in texto else ""
    recusados_listados = set(re.findall(r"^\| ([A-Z]{3}-\d{3}) \|", sec_rec, flags=re.M))
    confere(recusados_listados == esperados_recusados,
            f"seção de recusados = itens RECUSADOS ({sorted(recusados_listados)}); "
            f"esperados: {sorted(esperados_recusados)}")
    for sku in sorted(esperados_recusados):
        confere(sku not in nos_pedidos and aprovacao[sku]["obs"] in sec_rec,
                f"{sku} recusado: fora dos pedidos e com a observação na seção própria")

    # 2) e 3) agrupamento e numeração -----------------------------------------
    fids_ordenados = sorted({cotacao[s]["fid"] for s in esperados_aprovados})
    numeros_esperados = [f"PC-{referencia.year}-{i:03d}"
                         for i in range(1, len(fids_ordenados) + 1)]
    confere([n for n, _ in cab_pedidos] == numeros_esperados,
            f"numeração determinística {numeros_esperados} "
            f"(encontrada: {[n for n, _ in cab_pedidos]})")
    confere([f for _, f in cab_pedidos] == fids_ordenados,
            f"pedidos ordenados por fornecedor_id: {fids_ordenados} "
            f"(encontrados: {[f for _, f in cab_pedidos]})")
    erros_grupo = [s for p in pedidos.values() for s in p["itens"]
                   if cotacao[s]["fid"] != p["fid"]]
    confere(not erros_grupo,
            "cada pedido só contém itens do seu fornecedor"
            + (f" — divergem: {erros_grupo}" if erros_grupo else ""))

    # 4) a 7) linhas, totais, chegada, condição/mínimo --------------------------
    erros_qtd, erros_preco, erros_linha, erros_pedido = [], [], [], []
    erros_chegada, erros_cond, erros_diverge = [], [], []
    soma_geral = Decimal("0")
    for num, p in pedidos.items():
        soma_pedido = Decimal("0")
        f = forn[p["fid"]]
        if p["condicao"] != f["condicao_pagamento"]:
            erros_cond.append(num)
        if p["minimo"] != Decimal(f["pedido_minimo_reais"]):
            erros_cond.append(num)
        for sku, l in p["itens"].items():
            c, a = cotacao[sku], aprovacao[sku]
            qtd_esperada = a["qtd"] if a["qtd"] is not None else c["qtd_cotada"]
            base = preco_prazo_base(sku, c["fid"])
            if l["qtd"] != qtd_esperada or l["qtd_cotada"] != c["qtd_cotada"]:
                erros_qtd.append(sku)
            if base is None or l["preco"] != base[0] or l["preco"] != c["preco"]:
                erros_preco.append(sku)
            if l["total"] != l["preco"] * qtd_esperada:
                erros_linha.append(sku)
            if l["diverge_marcado"] != (qtd_esperada != c["qtd_cotada"]):
                erros_diverge.append(sku)
            chegada_esp = referencia + timedelta(days=c["prazo"])
            if (l["prazo"] != c["prazo"] or base is None or l["prazo"] != base[1]
                    or datetime.strptime(l["chegada"], "%d/%m/%Y").date() != chegada_esp):
                erros_chegada.append(sku)
            soma_pedido += l["total"]
        if p["total"] != soma_pedido:
            erros_pedido.append(num)
        soma_geral += p["total"] or Decimal("0")
    n = len(nos_pedidos)
    confere(not erros_qtd, f"quantidades = aprovadas (ou cotadas, quando a "
            f"aprovação mantém) ({n - len(erros_qtd)} de {n})"
            + (f" — divergem: {erros_qtd}" if erros_qtd else ""))
    confere(not erros_diverge, "divergência aprovada ≠ cotada destacada nos pedidos"
            + (f" — sem destaque: {erros_diverge}" if erros_diverge else
               " (nenhuma divergência neste cenário)"))
    confere(not erros_preco, f"preços = cotação conferida com a base "
            f"({n - len(erros_preco)} de {n})"
            + (f" — divergem: {erros_preco}" if erros_preco else ""))
    confere(not erros_linha, f"custo da linha = quantidade aprovada × preço, "
            f"recálculo independente ({n - len(erros_linha)} de {n})"
            + (f" — divergem: {erros_linha}" if erros_linha else ""))
    confere(not erros_pedido, f"total de cada pedido = soma das linhas "
            f"({len(pedidos) - len(erros_pedido)} de {len(pedidos)})"
            + (f" — divergem: {erros_pedido}" if erros_pedido else ""))
    confere(not erros_chegada, f"chegada prevista = referência + prazo "
            f"({n - len(erros_chegada)} de {n})"
            + (f" — divergem: {erros_chegada}" if erros_chegada else ""))
    confere(not erros_cond, "condição de pagamento e pedido mínimo batem com "
            "fornecedores.csv"
            + (f" — divergem: {erros_cond}" if erros_cond else ""))

    m = re.search(r"\| \*\*Total geral\*\* \| — \| \*\*\d+\*\* \| \*\*(R\$ [\d.,]+)\*\* \|",
                  texto)
    confere(bool(m) and moeda(m.group(1)) == soma_geral,
            f"total geral do resumo = soma dos pedidos ({soma_geral})")

    # Totais esperados do cenário de validação (documentados na ficha) --------
    confere(len(pedidos) == 7 and n == 15 and soma_geral == Decimal("173163.14"),
            f"cenário simulado: 7 pedidos, 15 itens, total geral R$ 173.163,14 "
            f"(encontrado: {len(pedidos)} pedidos, {n} itens, {soma_geral})")

    # 8) fronteira --------------------------------------------------------------
    confere("pedidos são RASCUNHOS" in texto and "não foram enviados ao fornecedor" in texto,
            "fronteira declarada no relatório (rascunhos; não enviados ao fornecedor)")

    print()
    if falhas:
        print(f"VALIDAÇÃO FALHOU: {len(falhas)} divergência(s).")
        return 1
    print("VALIDAÇÃO OK: nenhuma divergência.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
