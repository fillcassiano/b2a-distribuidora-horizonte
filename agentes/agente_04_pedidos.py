#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Agente 04 — Pedidos de Compra (Projeto Piloto Distribuidora, B2A).

Missão: transformar a cotação do Agente 03, APROVADA por um humano, em
pedidos de compra agrupados por fornecedor — um pedido (rascunho) por
fornecedor, só com os itens aprovados, exatamente nas quantidades, preços e
fornecedores aprovados. O agente NÃO aprova nada sozinho: sem o arquivo de
aprovação humana, ele para e não gera pedido nenhum.

Entradas:
  - agentes/saidas/relatorio_cotacao.md   saída do Agente 03 (mapa de cotação:
                     SKU, descrição, urgência, quantidade cotada, fornecedor
                     recomendado, preço, custo total, prazo, chegada prevista;
                     a data de referência vem do cabeçalho dele)
  - dados/aprovacao_cotacao.csv   decisão HUMANA sobre a cotação:
                     sku, decisao (APROVADO ou RECUSADO),
                     quantidade_aprovada (vazia = mantém a quantidade cotada;
                     preenchida, deve ser inteiro > 0 e é ela que vale),
                     observacao (opcional)
  - dados/produtos.csv      sku, descricao, familia, unidade, giro, custo,
                     preco_tabela, estoque_minimo, fornecedor_id
                     (custo = preço de compra cadastrado do fornecedor USUAL)
  - dados/fornecedores.csv  fornecedor_id, nome, prazo_prometido_dias,
                     condicao_pagamento, pedido_minimo_reais,
                     atraso_medio_dias, entregas_atrasadas_pct
  - dados/cotacoes.csv      OPCIONAL — mesma regra do Agente 03: preço de
                     fornecedor que não é o usual só existe se estiver aqui.

CONSISTÊNCIA (fidelidade ao dado, como no Agente 03): para cada item da
cotação, descrição, unidade, fornecedor recomendado, preço, prazo, custo
total e chegada prevista precisam bater com produtos.csv, fornecedores.csv
(e cotacoes.csv, quando existir). Se não baterem (relatório velho, base
mudou), o agente PARA — não escolhe qual versão vale nem "corrige" número.

APROVAÇÃO (a fronteira deste agente):
  - Todo SKU da cotação precisa ter uma linha de decisão na aprovação.
  - SKU desconhecido (fora da cotação) ou duplicado na aprovação = parar.
  - Quantidade aprovada diferente da cotada é a que vale no pedido e aparece
    DESTACADA nele (o humano pode mudar a quantidade; preço, fornecedor e
    prazo, não — esses vêm da cotação conferida com a base).
  - Item RECUSADO não entra em pedido nenhum; aparece em seção própria, com
    a observação registrada pelo humano.

REGRAS DE MONTAGEM:
  1) Um pedido por fornecedor, só com itens APROVADOS.
  2) Numeração determinística: PC-<ano da referência>-001, 002, ... na ordem
     crescente de fornecedor_id. Itens dentro do pedido em ordem de SKU.
  3) Custo da linha = quantidade APROVADA × preço unitário da cotação.
     Total do pedido = soma das linhas. Total geral = soma dos pedidos.
  4) Chegada prevista = data de referência (a do relatório de cotação) +
     prazo do item. Condição de pagamento e pedido mínimo vêm de
     fornecedores.csv; ficar abaixo do mínimo só é informado, nunca
     "resolvido" pelo agente (não reagrupa nem troca fornecedor).

O agente NÃO faz: não aprova cotação (isso é do humano, registrado no
arquivo de aprovação), não contata fornecedor, não envia pedido, não muda
quantidade/preço/fornecedor além do que a aprovação registrada manda, não
altera estoque nem cadastro.

Exceções (falha limpa): arquivo faltando — INCLUSIVE o de aprovação, sem o
qual não há pedido —, coluna obrigatória ausente ou renomeada, valor
inválido, decisão desconhecida, SKU da cotação sem decisão, SKU desconhecido
ou duplicado na aprovação, relatório do Agente 03 em formato inesperado ou
divergente da base -> o agente PARA, diz qual arquivo e qual campo falhou,
não gera relatório parcial e sai com código 2.

Saída: agentes/saidas/relatorio_pedidos.md (pedidos-rascunho do dia).

Uso:
  python3 agentes/agente_04_pedidos.py [--dados PASTA] [--cotacao ARQUIVO]
                                       [--aprovacao ARQUIVO]
                                       [--cotacoes ARQUIVO] [--saida ARQUIVO]

Somente biblioteca padrão do Python 3.
"""

import argparse
import csv
import re
import sys
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

# Níveis de urgência do Agente 01, do mais grave ao mais leve.
NIVEIS = ["CRÍTICA", "ALTA", "MÉDIA", "BAIXA"]
DECISOES = ["APROVADO", "RECUSADO"]

COLUNAS_PRODUTOS = ["sku", "descricao", "familia", "unidade", "giro", "custo",
                    "preco_tabela", "estoque_minimo", "fornecedor_id"]
COLUNAS_FORNECEDORES = ["fornecedor_id", "nome", "prazo_prometido_dias",
                        "condicao_pagamento", "pedido_minimo_reais",
                        "atraso_medio_dias", "entregas_atrasadas_pct"]
COLUNAS_COTACOES = ["sku", "fornecedor_id", "preco_unitario", "prazo_dias"]
COLUNAS_APROVACAO = ["sku", "decisao", "quantidade_aprovada", "observacao"]

# Cabeçalho exato da tabela do mapa de cotação do relatório do Agente 03.
CABECALHO_COTACAO = ["SKU", "Descrição", "Urgência (Ag. 01)", "Qtd",
                     "Fornecedor recomendado", "Preço unit.", "Custo total",
                     "Prazo", "Chegada prevista", "Fonte do preço",
                     "Cotações", "Alertas"]


class FalhaDeEntrada(Exception):
    """Erro de entrada: o agente para e reporta, sem relatório parcial."""


# ------------------------------------------------------------------ leitura ---
def ler_csv(caminho: Path, colunas_obrigatorias: list, rotulo: str) -> list:
    """Lê um CSV validando existência do arquivo e das colunas obrigatórias."""
    if not caminho.exists():
        raise FalhaDeEntrada(f"arquivo de {rotulo} não encontrado: {caminho}")
    with caminho.open(newline="", encoding="utf-8-sig") as f:
        leitor = csv.DictReader(f)
        if leitor.fieldnames is None:
            raise FalhaDeEntrada(f"arquivo de {rotulo} vazio ou ilegível: {caminho}")
        faltando = [c for c in colunas_obrigatorias if c not in leitor.fieldnames]
        if faltando:
            raise FalhaDeEntrada(
                f"arquivo de {rotulo} ({caminho.name}): coluna(s) obrigatória(s) "
                f"ausente(s) ou renomeada(s): {', '.join(faltando)}")
        return list(leitor)


def inteiro(valor, arquivo, campo, rotulo):
    """Converte para int; valor vazio/inválido é falha de entrada."""
    try:
        return int(str(valor).strip())
    except (TypeError, ValueError):
        raise FalhaDeEntrada(
            f"arquivo {arquivo}: campo '{campo}' inválido para {rotulo}: "
            f"{valor!r} (esperado número inteiro)")


def decimal(valor, arquivo, campo, rotulo):
    """Converte para Decimal (exato, sem erro de ponto flutuante)."""
    try:
        d = Decimal(str(valor).strip())
    except (InvalidOperation, ValueError):
        d = None
    if d is None or not d.is_finite():
        raise FalhaDeEntrada(
            f"arquivo {arquivo}: campo '{campo}' inválido para {rotulo}: "
            f"{valor!r} (esperado número)")
    return d


def moeda(valor, arquivo, rotulo):
    """Converte 'R$ 1.234,56' (formato dos relatórios) para Decimal."""
    m = re.fullmatch(r"R\$ ([\d.]+,\d{2})", str(valor).strip().strip("*").strip())
    if not m:
        raise FalhaDeEntrada(
            f"arquivo {arquivo}: valor monetário em formato inesperado para "
            f"{rotulo}: {valor!r}")
    return Decimal(m.group(1).replace(".", "").replace(",", "."))


def carregar_fornecedores(linhas):
    """Indexa fornecedores por id: nome, prazo, atraso, pedido mínimo, pagamento."""
    fornecedores = {}
    for l in linhas:
        fid = (l["fornecedor_id"] or "").strip()
        if not fid:
            raise FalhaDeEntrada("arquivo fornecedores.csv: linha sem fornecedor_id")
        if fid in fornecedores:
            raise FalhaDeEntrada(
                f"arquivo fornecedores.csv: fornecedor_id duplicado: {fid}")
        fornecedores[fid] = {
            "id": fid, "nome": l["nome"],
            "prazo": inteiro(l["prazo_prometido_dias"], "fornecedores.csv",
                             "prazo_prometido_dias", fid),
            "atraso_medio": decimal(l["atraso_medio_dias"], "fornecedores.csv",
                                    "atraso_medio_dias", fid),
            "pedido_minimo": decimal(l["pedido_minimo_reais"], "fornecedores.csv",
                                     "pedido_minimo_reais", fid),
            "condicao": l["condicao_pagamento"],
        }
    return fornecedores


def carregar_produtos(linhas):
    """Indexa produtos por SKU: descrição, unidade, custo e fornecedor usual."""
    produtos = {}
    for l in linhas:
        sku = (l["sku"] or "").strip()
        if not sku:
            raise FalhaDeEntrada("arquivo produtos.csv: linha sem SKU")
        if sku in produtos:
            raise FalhaDeEntrada(f"arquivo produtos.csv: SKU duplicado: {sku}")
        custo = decimal(l["custo"], "produtos.csv", "custo", f"o SKU {sku}")
        if custo <= 0:
            raise FalhaDeEntrada(
                f"arquivo produtos.csv: campo 'custo' deve ser maior que zero "
                f"para o SKU {sku}: {l['custo']!r}")
        produtos[sku] = {
            "sku": sku, "descricao": l["descricao"], "unidade": l["unidade"],
            "custo": custo, "fornecedor_id": (l["fornecedor_id"] or "").strip(),
        }
    return produtos


def carregar_cotacoes(caminho: Path, produtos, fornecedores):
    """Lê cotacoes.csv (opcional), com as mesmas validações do Agente 03.

    Arquivo ausente = sem cotações concorrentes (não é falha). Arquivo
    presente mas quebrado = falha de entrada.
    """
    if not caminho.exists():
        return False, {}
    cotacoes = {}
    for l in ler_csv(caminho, COLUNAS_COTACOES, "cotações"):
        sku = (l["sku"] or "").strip()
        fid = (l["fornecedor_id"] or "").strip()
        if sku not in produtos:
            raise FalhaDeEntrada(
                f"arquivo {caminho.name}: SKU {sku!r} não consta em produtos.csv")
        if fid not in fornecedores:
            raise FalhaDeEntrada(
                f"arquivo {caminho.name}: fornecedor_id {fid!r} (SKU {sku}) não "
                f"consta em fornecedores.csv. O agente não inventa fornecedor.")
        preco = decimal(l["preco_unitario"], caminho.name, "preco_unitario",
                        f"o SKU {sku} / {fid}")
        if preco <= 0:
            raise FalhaDeEntrada(
                f"arquivo {caminho.name}: 'preco_unitario' deve ser maior que "
                f"zero (SKU {sku}, {fid}): {l['preco_unitario']!r}")
        prazo = inteiro(l["prazo_dias"], caminho.name, "prazo_dias",
                        f"o SKU {sku} / {fid}")
        if prazo < 0:
            raise FalhaDeEntrada(
                f"arquivo {caminho.name}: 'prazo_dias' negativo (SKU {sku}, {fid})")
        if fid in cotacoes.setdefault(sku, {}):
            raise FalhaDeEntrada(
                f"arquivo {caminho.name}: cotação duplicada para o SKU {sku} "
                f"e o fornecedor {fid}")
        cotacoes[sku][fid] = {"preco": preco, "prazo": prazo}
    return True, cotacoes


def ler_cotacao(caminho: Path):
    """Lê o mapa de cotação do relatório do Agente 03. Retorna (referencia, itens).

    O formato é validado à risca: se o relatório mudou de estrutura, o agente
    para em vez de adivinhar colunas.
    """
    if not caminho.exists():
        raise FalhaDeEntrada(
            f"relatório do Agente 03 não encontrado: {caminho}. "
            f"Rode o Agente 03 antes do Agente 04.")
    texto = caminho.read_text(encoding="utf-8")
    nome = caminho.name
    if "# Relatório de Cotação" not in texto:
        raise FalhaDeEntrada(
            f"arquivo {nome}: não parece o relatório do Agente 03 "
            f"(título esperado: 'Relatório de Cotação')")
    m = re.search(r"Data de referência: (\d{2}/\d{2}/\d{4})", texto)
    if not m:
        raise FalhaDeEntrada(f"arquivo {nome}: 'Data de referência' não encontrada")
    try:
        referencia = datetime.strptime(m.group(1), "%d/%m/%Y").date()
    except ValueError:
        raise FalhaDeEntrada(f"arquivo {nome}: data de referência inválida: {m.group(1)}")

    linhas = texto.splitlines()
    try:
        ini = next(i for i, l in enumerate(linhas)
                   if l.startswith("## Mapa de cotação"))
        cab = next(i for i in range(ini, len(linhas))
                   if linhas[i].startswith("| SKU |"))
    except StopIteration:
        raise FalhaDeEntrada(
            f"arquivo {nome}: seção 'Mapa de cotação' com tabela não encontrada")

    def celulas(l):
        return [c.strip() for c in l.strip().strip("|").split("|")]

    if celulas(linhas[cab]) != CABECALHO_COTACAO:
        raise FalhaDeEntrada(
            f"arquivo {nome}: colunas da tabela de cotação diferentes do "
            f"esperado ({' | '.join(CABECALHO_COTACAO)})")

    itens, vistos = [], set()
    for n, l in enumerate(linhas[cab + 2:], start=cab + 3):
        if not l.startswith("|"):
            break
        c = celulas(l)
        if len(c) != len(CABECALHO_COTACAO):
            raise FalhaDeEntrada(f"arquivo {nome}, linha {n}: número de colunas inesperado")
        sku = c[0]
        if sku in vistos:
            raise FalhaDeEntrada(f"arquivo {nome}: SKU repetido na cotação: {sku}")
        vistos.add(sku)
        if c[2] not in NIVEIS:
            raise FalhaDeEntrada(f"arquivo {nome}, SKU {sku}: urgência inválida: {c[2]!r}")
        mq = re.fullmatch(r"([\d.]+) (\S+)", c[3])
        mf = re.fullmatch(r"(.+) \(([^()]+)\)", c[4])
        mp = re.fullmatch(r"(\d+) dias", c[7])
        for ok, campo, valor in ((mq, "Qtd", c[3]),
                                 (mf, "Fornecedor recomendado", c[4]),
                                 (mp, "Prazo", c[7])):
            if not ok:
                raise FalhaDeEntrada(
                    f"arquivo {nome}, SKU {sku}: campo '{campo}' em formato "
                    f"inesperado: {valor!r}")
        try:
            chegada = datetime.strptime(c[8], "%d/%m/%Y").date()
        except ValueError:
            raise FalhaDeEntrada(f"arquivo {nome}, SKU {sku}: chegada prevista inválida")
        quantidade = int(mq.group(1).replace(".", ""))
        if quantidade <= 0:
            raise FalhaDeEntrada(f"arquivo {nome}, SKU {sku}: quantidade cotada não positiva")
        if c[9] not in ("custo cadastrado", "cotação"):
            raise FalhaDeEntrada(
                f"arquivo {nome}, SKU {sku}: fonte do preço inesperada: {c[9]!r}")
        itens.append({
            "sku": sku, "descricao": c[1], "nivel": c[2],
            "quantidade_cotada": quantidade, "unidade": mq.group(2),
            "fornecedor_nome": mf.group(1), "fornecedor_id": mf.group(2),
            "preco": moeda(c[5], nome, f"o SKU {sku}"),
            "custo_cotado": moeda(c[6], nome, f"o SKU {sku}"),
            "prazo": int(mp.group(1)), "chegada": chegada, "fonte": c[9],
            "n_cotacoes": inteiro(c[10], nome, "Cotações", f"o SKU {sku}"),
        })

    if not itens:
        raise FalhaDeEntrada(
            f"arquivo {nome}: tabela de cotação vazia — sem cotação não há "
            f"pedido. Nenhum pedido foi gerado.")
    return referencia, itens


def ler_aprovacao(caminho: Path, itens_cotacao):
    """Lê a decisão humana registrada em aprovacao_cotacao.csv.

    Sem esse arquivo não há pedido: ele é a prova de que um humano aprovou.
    Retorna {sku: {"decisao": ..., "quantidade_aprovada": int ou None,
    "observacao": str}}.
    """
    if not caminho.exists():
        raise FalhaDeEntrada(
            f"arquivo de aprovação humana não encontrado: {caminho}. "
            f"Sem aprovação humana registrada não há pedido de compra — "
            f"o Agente 04 não aprova nada sozinho.")
    linhas = ler_csv(caminho, COLUNAS_APROVACAO, "aprovação da cotação")
    cotados = {i["sku"] for i in itens_cotacao}
    decisoes = {}
    for l in linhas:
        sku = (l["sku"] or "").strip()
        if not sku:
            raise FalhaDeEntrada(f"arquivo {caminho.name}: linha sem SKU")
        if sku in decisoes:
            raise FalhaDeEntrada(
                f"arquivo {caminho.name}: SKU duplicado na aprovação: {sku}")
        if sku not in cotados:
            raise FalhaDeEntrada(
                f"arquivo {caminho.name}: SKU {sku} não consta na cotação do "
                f"Agente 03. O agente não cria pedido de item não cotado.")
        decisao = (l["decisao"] or "").strip()
        if decisao not in DECISOES:
            raise FalhaDeEntrada(
                f"arquivo {caminho.name}, SKU {sku}: campo 'decisao' inválido: "
                f"{l['decisao']!r} (esperado APROVADO ou RECUSADO)")
        bruto = (l["quantidade_aprovada"] or "").strip()
        if bruto == "":
            quantidade = None  # mantém a quantidade cotada
        else:
            quantidade = inteiro(bruto, caminho.name, "quantidade_aprovada",
                                 f"o SKU {sku}")
            if quantidade <= 0:
                raise FalhaDeEntrada(
                    f"arquivo {caminho.name}, SKU {sku}: campo "
                    f"'quantidade_aprovada' deve ser maior que zero: {bruto!r}")
        decisoes[sku] = {
            "decisao": decisao, "quantidade_aprovada": quantidade,
            "observacao": (l["observacao"] or "").strip(),
        }
    sem_decisao = sorted(cotados - set(decisoes))
    if sem_decisao:
        raise FalhaDeEntrada(
            f"arquivo {caminho.name}: SKU(s) da cotação sem decisão registrada: "
            f"{', '.join(sem_decisao)}. Toda a cotação precisa ser aprovada ou "
            f"recusada por humano antes de virar pedido.")
    return decisoes


# ------------------------------------------------------------------ cálculo ---
def conferir_com_a_base(item, produtos, fornecedores, cotacoes, referencia):
    """A cotação do Agente 03 tem de bater com a base. Senão, para.

    Mesma regra do Agente 03: preço do fornecedor usual = custo cadastrado
    (prazo = prazo prometido); preço de outro fornecedor só existe em
    cotacoes.csv; o fornecedor da linha tem de ser o recomendado pela regra
    (menor custo total; empate: menor prazo, depois menor fornecedor_id).
    """
    sku = item["sku"]
    if sku not in produtos:
        raise FalhaDeEntrada(
            f"arquivo produtos.csv: SKU {sku} (cotado pelo Agente 03) sem cadastro")
    prod = produtos[sku]
    fid_usual = prod["fornecedor_id"]
    if fid_usual not in fornecedores:
        raise FalhaDeEntrada(
            f"arquivo produtos.csv: fornecedor usual desconhecido para o SKU "
            f"{sku}: {fid_usual!r} (não consta em fornecedores.csv)")
    if item["fornecedor_id"] not in fornecedores:
        raise FalhaDeEntrada(
            f"arquivo fornecedores.csv: fornecedor recomendado para o SKU "
            f"{sku} não consta na base: {item['fornecedor_id']!r}")
    usual = fornecedores[fid_usual]
    precos = {fid_usual: {"preco": prod["custo"], "prazo": usual["prazo"]}}
    for fid, q in cotacoes.get(sku, {}).items():
        precos[fid] = {"preco": q["preco"], "prazo": q["prazo"]}

    divergencias = []
    if item["descricao"] != prod["descricao"]:
        divergencias.append("descrição")
    if item["unidade"] != prod["unidade"]:
        divergencias.append(f"unidade ({item['unidade']} x {prod['unidade']})")
    if item["fornecedor_nome"] != fornecedores[item["fornecedor_id"]]["nome"]:
        divergencias.append("nome do fornecedor recomendado")
    if item["fornecedor_id"] not in precos:
        divergencias.append(
            f"fornecedor recomendado ({item['fornecedor_id']}) sem preço na "
            f"base para este SKU")
    else:
        base = precos[item["fornecedor_id"]]
        if item["preco"] != base["preco"]:
            divergencias.append(
                f"preço ({item['preco']} na cotação x {base['preco']} na base)")
        if item["prazo"] != base["prazo"]:
            divergencias.append(
                f"prazo ({item['prazo']} na cotação x {base['prazo']} na base)")
        recomendada = min(
            precos, key=lambda f: (precos[f]["preco"] * item["quantidade_cotada"],
                                   precos[f]["prazo"], f))
        if item["fornecedor_id"] != recomendada:
            divergencias.append(
                f"fornecedor recomendado ({item['fornecedor_id']}) não é o de "
                f"menor custo total na base ({recomendada})")
    if item["n_cotacoes"] != len(precos):
        divergencias.append(
            f"nº de cotações ({item['n_cotacoes']} x {len(precos)} na base)")
    if item["custo_cotado"] != item["preco"] * item["quantidade_cotada"]:
        divergencias.append("custo total da cotação ≠ quantidade cotada × preço")
    if item["chegada"] != referencia + timedelta(days=item["prazo"]):
        divergencias.append("chegada prevista ≠ data de referência + prazo")
    if divergencias:
        raise FalhaDeEntrada(
            f"SKU {sku}: o relatório do Agente 03 diverge da base em: "
            f"{'; '.join(divergencias)}. Relatório desatualizado ou base "
            f"alterada — rode o Agente 03 de novo. Nenhum número foi corrigido.")
    return prod


def montar_pedidos(itens, decisoes, referencia):
    """Agrupa os itens APROVADOS por fornecedor e numera os pedidos.

    Retorna (pedidos, recusados). Pedidos ordenados por fornecedor_id, com
    número PC-<ano>-NNN sequencial; itens do pedido em ordem de SKU.
    """
    por_forn = {}
    recusados = []
    for i in itens:
        d = decisoes[i["sku"]]
        if d["decisao"] == "RECUSADO":
            recusados.append({**i, "observacao": d["observacao"]})
            continue
        qtd = (d["quantidade_aprovada"] if d["quantidade_aprovada"] is not None
               else i["quantidade_cotada"])
        por_forn.setdefault(i["fornecedor_id"], []).append({
            **i, "quantidade": qtd, "diverge": qtd != i["quantidade_cotada"],
            "total": i["preco"] * qtd,
        })
    pedidos = []
    for seq, fid in enumerate(sorted(por_forn), start=1):
        linhas = sorted(por_forn[fid], key=lambda x: x["sku"])
        pedidos.append({
            "numero": f"PC-{referencia.year}-{seq:03d}", "fid": fid,
            "itens": linhas,
            "total": sum((x["total"] for x in linhas), Decimal("0")),
        })
    recusados.sort(key=lambda x: x["sku"])
    return pedidos, recusados


# ---------------------------------------------------------------- formatação ---
def fmt_num(n):
    return f"{n:,}".replace(",", ".")


def fmt_moeda(d):
    s = f"{d:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def fmt_data(d):
    return d.strftime("%d/%m/%Y")


def gerar_relatorio(referencia, pedidos, recusados, fornecedores):
    """Monta o relatório de pedidos-rascunho (leitura em 2 minutos)."""
    n_aprovados = sum(len(p["itens"]) for p in pedidos)
    total_geral = sum((p["total"] for p in pedidos), Decimal("0"))
    divergentes = [x for p in pedidos for x in p["itens"] if x["diverge"]]
    frase = (f"{n_aprovados} itens aprovados por humano viraram "
             f"{len(pedidos)} pedidos de compra (rascunhos), total geral "
             f"{fmt_moeda(total_geral)}; {len(recusados)} item(ns) recusado(s) "
             f"ficaram fora dos pedidos.")
    if divergentes:
        frase += (f" {len(divergentes)} item(ns) com quantidade aprovada "
                  f"diferente da cotada — destaque nos pedidos; vale a aprovada.")

    linhas = [
        "# Relatório de Pedidos de Compra — Rascunhos por Fornecedor",
        "",
        "**Distribuidora Horizonte (empresa-modelo fictícia — dados sintéticos)**  ",
        f"Data de referência: {fmt_data(referencia)} · "
        f"Itens aprovados: {n_aprovados} · Itens recusados: {len(recusados)} · "
        f"Pedidos gerados: {len(pedidos)} · Agente 04 — Pedidos de Compra",
        "Aprovação humana: registrada em dados/aprovacao_cotacao.csv "
        "(decisão do humano sobre a cotação do Agente 03)",
        "",
        f"> {frase}",
        "",
        "## Pedidos de compra (rascunhos)",
        "",
    ]
    for p in pedidos:
        f = fornecedores[p["fid"]]
        sit = ("ok" if p["total"] >= f["pedido_minimo"] else
               f"ABAIXO do mínimo — faltam {fmt_moeda(f['pedido_minimo'] - p['total'])}")
        linhas += [
            f"### {p['numero']} — {f['nome']} ({p['fid']})",
            "",
            f"- Fornecedor: {f['nome']} ({p['fid']})",
            f"- Condição de pagamento: {f['condicao']}",
            f"- Pedido mínimo do fornecedor: {fmt_moeda(f['pedido_minimo'])} — situação: {sit}",
            f"- Data de referência: {fmt_data(referencia)}",
            f"- Total do pedido: **{fmt_moeda(p['total'])}**",
            "",
            "| SKU | Descrição | Qtd cotada | Qtd aprovada | Preço unit. | "
            "Custo da linha | Prazo | Chegada prevista |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for x in p["itens"]:
            qtd_apr = (f"**{fmt_num(x['quantidade'])} {x['unidade']} ≠ cotada**"
                       if x["diverge"] else
                       f"{fmt_num(x['quantidade'])} {x['unidade']}")
            linhas.append(
                f"| {x['sku']} | {x['descricao']} "
                f"| {fmt_num(x['quantidade_cotada'])} {x['unidade']} "
                f"| {qtd_apr} | {fmt_moeda(x['preco'])} "
                f"| **{fmt_moeda(x['total'])}** | {x['prazo']} dias "
                f"| {fmt_data(x['chegada'])} |")
        linhas.append("")
        for x in p["itens"]:
            if x["diverge"]:
                linhas.append(
                    f"⚠ {x['sku']}: quantidade aprovada pelo humano "
                    f"({fmt_num(x['quantidade'])} {x['unidade']}) difere da "
                    f"cotada ({fmt_num(x['quantidade_cotada'])} "
                    f"{x['unidade']}) — vale a aprovada.")
        if any(x["diverge"] for x in p["itens"]):
            linhas.append("")

    if recusados:
        linhas += [
            "## Itens recusados pelo humano (fora dos pedidos)",
            "",
            "Estes itens estavam na cotação do Agente 03 e foram RECUSADOS na "
            "aprovação registrada. Não entraram em nenhum pedido.", "",
            "| SKU | Descrição | Urgência (Ag. 01) | Qtd cotada | "
            "Fornecedor cotado | Preço unit. | Custo cotado | Observação |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for x in recusados:
            linhas.append(
                f"| {x['sku']} | {x['descricao']} | {x['nivel']} "
                f"| {fmt_num(x['quantidade_cotada'])} {x['unidade']} "
                f"| {x['fornecedor_nome']} ({x['fornecedor_id']}) "
                f"| {fmt_moeda(x['preco'])} | {fmt_moeda(x['custo_cotado'])} "
                f"| {x['observacao'] if x['observacao'] else '—'} |")
        linhas.append("")

    if pedidos:
        linhas += [
            "## Resumo dos pedidos",
            "",
            "| Pedido | Fornecedor | Itens | Total do pedido |",
            "|---|---|---|---|",
        ]
        for p in pedidos:
            f = fornecedores[p["fid"]]
            linhas.append(
                f"| {p['numero']} | {f['nome']} ({p['fid']}) "
                f"| {len(p['itens'])} | {fmt_moeda(p['total'])} |")
        linhas += [f"| **Total geral** | — | **{n_aprovados}** "
                   f"| **{fmt_moeda(total_geral)}** |", ""]

    linhas += ["---",
               "Como cada linha foi calculada: custo da linha = quantidade "
               "APROVADA pelo humano (arquivo de aprovação; vazia = quantidade "
               "cotada) × preço unitário da cotação do Agente 03, conferido "
               "com produtos.csv/fornecedores.csv. Chegada prevista = data de "
               "referência + prazo. Pedidos numerados na ordem de "
               "fornecedor_id; itens em ordem de SKU. Estes pedidos são "
               "RASCUNHOS gerados a partir da aprovação registrada; não foram "
               "enviados ao fornecedor, não foram pagos e não alteram estoque. "
               "O Agente 04 não aprova nada sozinho, não contata fornecedor e "
               "não altera quantidade, preço ou fornecedor aprovados."]
    return "\n".join(linhas) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Agente 04 — Pedidos de Compra")
    base = Path(__file__).resolve().parent.parent
    parser.add_argument("--dados", default=str(base / "dados"),
                        help="pasta com produtos.csv, fornecedores.csv, "
                             "aprovacao_cotacao.csv e (opcional) cotacoes.csv")
    parser.add_argument("--cotacao",
                        default=str(base / "agentes" / "saidas" / "relatorio_cotacao.md"),
                        help="relatório de cotação gerado pelo Agente 03")
    parser.add_argument("--aprovacao", default=None,
                        help="arquivo de aprovação humana "
                             "(padrão: <dados>/aprovacao_cotacao.csv)")
    parser.add_argument("--cotacoes", default=None,
                        help="arquivo de cotações (padrão: <dados>/cotacoes.csv)")
    parser.add_argument("--saida",
                        default=str(base / "agentes" / "saidas" / "relatorio_pedidos.md"),
                        help="arquivo do relatório gerado")
    args = parser.parse_args()
    dados = Path(args.dados)
    arq_aprovacao = Path(args.aprovacao) if args.aprovacao else dados / "aprovacao_cotacao.csv"
    arq_cotacoes = Path(args.cotacoes) if args.cotacoes else dados / "cotacoes.csv"

    try:
        referencia, itens = ler_cotacao(Path(args.cotacao))
        fornecedores = carregar_fornecedores(
            ler_csv(dados / "fornecedores.csv", COLUNAS_FORNECEDORES, "fornecedores"))
        produtos = carregar_produtos(
            ler_csv(dados / "produtos.csv", COLUNAS_PRODUTOS, "produtos"))
        _, cotacoes = carregar_cotacoes(arq_cotacoes, produtos, fornecedores)
        decisoes = ler_aprovacao(arq_aprovacao, itens)
        for item in itens:
            conferir_com_a_base(item, produtos, fornecedores, cotacoes, referencia)
    except FalhaDeEntrada as e:
        # Falha limpa: para, nomeia arquivo/campo e NÃO gera relatório parcial.
        print(f"AGENTE 04 PAROU — {e}", file=sys.stderr)
        return 2

    pedidos, recusados = montar_pedidos(itens, decisoes, referencia)

    saida = Path(args.saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(
        gerar_relatorio(referencia, pedidos, recusados, fornecedores),
        encoding="utf-8")

    n_aprovados = sum(len(p["itens"]) for p in pedidos)
    print(f"Relatório gerado: {saida}")
    print(f"Pedidos gerados: {len(pedidos)} | itens aprovados: {n_aprovados} | "
          f"itens recusados: {len(recusados)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
