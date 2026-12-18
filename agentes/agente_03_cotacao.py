#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Agente 03 — Cotação (Projeto Piloto Distribuidora, B2A).

Missão: pegar as SUGESTÕES de compra do Agente 02 e montar o mapa de cotação
por custo total — para cada item, as opções de fornecedor com preço, prazo e
custo total, e a recomendação — para um humano aprovar. O agente recomenda;
quem fecha a compra é humano.

Entradas:
  - agentes/saidas/relatorio_reposicao.md   saída do Agente 02 (sugestões:
                     SKU, urgência, quantidade, fornecedor usual, prazo, data
                     limite; a data de referência vem do cabeçalho dele)
  - dados/produtos.csv      sku, descricao, familia, unidade, giro, custo,
                     preco_tabela, estoque_minimo, fornecedor_id
                     (custo = preço de compra cadastrado do fornecedor USUAL)
  - dados/fornecedores.csv  fornecedor_id, nome, prazo_prometido_dias,
                     condicao_pagamento, pedido_minimo_reais,
                     atraso_medio_dias, entregas_atrasadas_pct
  - dados/cotacoes.csv      OPCIONAL — cotações de fornecedores para um SKU:
                     sku, fornecedor_id, preco_unitario, prazo_dias
                     (ver "Fonte dos preços" abaixo)

FONTE DOS PREÇOS (regra central — o agente nunca inventa preço):
  A base atual (produtos.csv) só traz o custo do fornecedor USUAL de cada SKU;
  não existe preço de fornecedores concorrentes. Por isso:
    - Preço do fornecedor usual = `custo` de produtos.csv, com o prazo
      `prazo_prometido_dias` de fornecedores.csv.
    - Preço de qualquer outro fornecedor SÓ existe se estiver em cotacoes.csv
      (cotação recebida). Fornecedor sem preço para o item não entra na
      comparação — não se estima preço por analogia.
    - Se cotacoes.csv trouxer cotação do próprio fornecedor usual, ela vale no
      lugar do custo cadastrado (é mais recente).
    - Sem cotacoes.csv (ou sem cotação para o item), o item é cotado só com o
      usual e marcado "sem concorrente": o relatório diz isso às claras, sem
      fingir comparação.

REGRAS DE CÁLCULO (escolhas operacionais do piloto, documentadas aqui):
  1) Custo total da opção = quantidade sugerida (Agente 02) × preço unitário.
     (A base não tem frete, imposto nem desconto por volume; o agente não
     inventa esses números. Custo total = mercadoria.)
  2) Recomendação = menor custo total; empate: menor prazo; empate: menor
     fornecedor_id (ordenação explícita e determinística).
  3) Chegada prevista = data de referência + prazo da opção.
  4) Alertas (mostrados, nunca aplicados sozinhos): item PEDIR JÁ do Agente 02;
     fornecedor recomendado com atraso médio >= 3 dias; recomendação diferente
     do fornecedor usual (com a economia em R$ e, se for PEDIR JÁ e o prazo for
     maior que o do usual, quantos dias a mais); item sem concorrente.
  5) Pedido mínimo: soma dos custos totais recomendados por fornecedor,
     comparada ao pedido_minimo_reais dele. Só informa se fica abaixo; não
     reagrupa nem troca fornecedor para atingir o mínimo (decisão de compra).
  6) Condição de pagamento é mostrada na seção do fornecedor como informada em
     fornecedores.csv; não entra no cálculo (a base não tem taxa de juros).

CONSISTÊNCIA COM O AGENTE 02 (fidelidade ao dado): o fornecedor usual, o nome,
o prazo e a unidade que estão no relatório do Agente 02 precisam bater com
produtos.csv e fornecedores.csv. Se não baterem (relatório velho, base
mudou), o agente PARA — não escolhe qual das duas versões vale.

O agente NÃO faz: não emite pedido de compra (isso é do Agente 04), não fecha
compra, não contata fornecedor, não muda quantidade (vem do Agente 02), não
altera estoque nem cadastro.

Exceções (falha limpa): arquivo faltando (exceto cotacoes.csv, que é opcional;
se existir e estiver quebrado, para), coluna obrigatória ausente ou renomeada,
valor inválido, relatório do Agente 02 em formato inesperado ou divergente da
base -> o agente PARA, diz qual arquivo e qual campo falhou, não gera
relatório parcial e sai com código 2.

Saída: agentes/saidas/relatorio_cotacao.md (relatório único do dia).

Uso:
  python3 agentes/agente_03_cotacao.py [--dados PASTA] [--reposicao ARQUIVO]
                                       [--cotacoes ARQUIVO] [--saida ARQUIVO]

Somente biblioteca padrão do Python 3.
"""

import argparse
import csv
import re
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

# Níveis de urgência do Agente 01, do mais grave ao mais leve.
NIVEIS = ["CRÍTICA", "ALTA", "MÉDIA", "BAIXA"]

COLUNAS_PRODUTOS = ["sku", "descricao", "familia", "unidade", "giro", "custo",
                    "preco_tabela", "estoque_minimo", "fornecedor_id"]
COLUNAS_FORNECEDORES = ["fornecedor_id", "nome", "prazo_prometido_dias",
                        "condicao_pagamento", "pedido_minimo_reais",
                        "atraso_medio_dias", "entregas_atrasadas_pct"]
COLUNAS_COTACOES = ["sku", "fornecedor_id", "preco_unitario", "prazo_dias"]

# Cabeçalho exato da tabela de sugestões do relatório do Agente 02.
CABECALHO_REPOSICAO = ["SKU", "Descrição", "Urgência (Ag. 01)", "Estoque",
                       "Mínimo", "Média/dia", "Em trânsito", "Qtd sugerida",
                       "Fornecedor usual", "Prazo", "Data limite"]

LIMITE_ATRASO_ALERTA = Decimal("3")   # dias de atraso médio que geram alerta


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
    """Lê cotacoes.csv (opcional). Retorna (presente, {sku: {fid: cotação}}).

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


def ler_reposicao(caminho: Path):
    """Lê as sugestões do relatório do Agente 02. Retorna (referencia, itens).

    O formato é validado à risca: se o relatório mudou de estrutura, o agente
    para em vez de adivinhar colunas.
    """
    if not caminho.exists():
        raise FalhaDeEntrada(
            f"relatório do Agente 02 não encontrado: {caminho}. "
            f"Rode o Agente 02 antes do Agente 03.")
    texto = caminho.read_text(encoding="utf-8")
    nome = caminho.name
    if "# Relatório de Previsão e Reposição" not in texto:
        raise FalhaDeEntrada(
            f"arquivo {nome}: não parece o relatório do Agente 02 "
            f"(título esperado: 'Relatório de Previsão e Reposição')")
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
                   if l.startswith("## Sugestões de compra"))
        cab = next(i for i in range(ini, len(linhas))
                   if linhas[i].startswith("| SKU |"))
    except StopIteration:
        raise FalhaDeEntrada(
            f"arquivo {nome}: seção 'Sugestões de compra' com tabela não encontrada")

    def celulas(l):
        return [c.strip() for c in l.strip().strip("|").split("|")]

    if celulas(linhas[cab]) != CABECALHO_REPOSICAO:
        raise FalhaDeEntrada(
            f"arquivo {nome}: colunas da tabela de sugestões diferentes do "
            f"esperado ({' | '.join(CABECALHO_REPOSICAO)})")

    itens, vistos = [], set()
    for n, l in enumerate(linhas[cab + 2:], start=cab + 3):
        if not l.startswith("|"):
            break
        c = celulas(l)
        if len(c) != len(CABECALHO_REPOSICAO):
            raise FalhaDeEntrada(f"arquivo {nome}, linha {n}: número de colunas inesperado")
        sku = c[0]
        if sku in vistos:
            raise FalhaDeEntrada(f"arquivo {nome}: SKU repetido nas sugestões: {sku}")
        vistos.add(sku)
        if c[2] not in NIVEIS:
            raise FalhaDeEntrada(f"arquivo {nome}, SKU {sku}: urgência inválida: {c[2]!r}")
        mq = re.fullmatch(r"\*\*([\d.]+) (\S+)\*\*", c[7])
        mf = re.fullmatch(r"(.+) \(([^()]+)\)", c[8])
        mp = re.fullmatch(r"(\d+) dias", c[9])
        ml = re.fullmatch(r"(\d{2}/\d{2}/\d{4})( — PEDIR JÁ)?", c[10])
        for ok, campo, valor in ((mq, "Qtd sugerida", c[7]),
                                 (mf, "Fornecedor usual", c[8]),
                                 (mp, "Prazo", c[9]), (ml, "Data limite", c[10])):
            if not ok:
                raise FalhaDeEntrada(
                    f"arquivo {nome}, SKU {sku}: campo '{campo}' em formato "
                    f"inesperado: {valor!r}")
        try:
            limite = datetime.strptime(ml.group(1), "%d/%m/%Y").date()
        except ValueError:
            raise FalhaDeEntrada(f"arquivo {nome}, SKU {sku}: data limite inválida")
        quantidade = int(mq.group(1).replace(".", ""))
        if quantidade <= 0:
            raise FalhaDeEntrada(f"arquivo {nome}, SKU {sku}: quantidade sugerida não positiva")
        itens.append({
            "sku": sku, "descricao": c[1], "nivel": c[2],
            "quantidade": quantidade, "unidade": mq.group(2),
            "fornecedor_nome": mf.group(1), "fornecedor_id": mf.group(2),
            "prazo": int(mp.group(1)), "data_limite": limite,
            "pedir_ja": bool(ml.group(2)),
        })

    if not itens and "Nenhuma sugestão de compra hoje" not in texto:
        raise FalhaDeEntrada(
            f"arquivo {nome}: tabela de sugestões vazia e sem a frase "
            f"'Nenhuma sugestão de compra hoje' — relatório inconsistente")
    return referencia, itens


# ------------------------------------------------------------------ cálculo ---
def conferir_com_a_base(item, produtos, fornecedores):
    """O relatório do Agente 02 tem de bater com a base. Senão, para."""
    sku = item["sku"]
    if sku not in produtos:
        raise FalhaDeEntrada(
            f"arquivo produtos.csv: SKU {sku} (sugerido pelo Agente 02) sem cadastro")
    prod = produtos[sku]
    fid = prod["fornecedor_id"]
    if fid not in fornecedores:
        raise FalhaDeEntrada(
            f"arquivo produtos.csv: fornecedor usual desconhecido para o SKU "
            f"{sku}: {fid!r} (não consta em fornecedores.csv)")
    forn = fornecedores[fid]
    divergencias = []
    if item["fornecedor_id"] != fid:
        divergencias.append(f"fornecedor usual ({item['fornecedor_id']} no "
                            f"relatório x {fid} em produtos.csv)")
    if item["fornecedor_nome"] != forn["nome"]:
        divergencias.append("nome do fornecedor")
    if item["prazo"] != forn["prazo"]:
        divergencias.append(f"prazo ({item['prazo']} no relatório x "
                            f"{forn['prazo']} em fornecedores.csv)")
    if item["unidade"] != prod["unidade"]:
        divergencias.append(f"unidade ({item['unidade']} x {prod['unidade']})")
    if divergencias:
        raise FalhaDeEntrada(
            f"SKU {sku}: o relatório do Agente 02 diverge da base em: "
            f"{'; '.join(divergencias)}. Relatório desatualizado ou base "
            f"alterada — rode o Agente 02 de novo. Nenhum número foi corrigido.")
    return prod, forn


def montar_opcoes(item, prod, fornecedores, cotacoes, referencia):
    """Opções de fornecedor para o item, já ordenadas pela regra 2."""
    usual = fornecedores[prod["fornecedor_id"]]
    precos = {usual["id"]: {"preco": prod["custo"], "prazo": usual["prazo"],
                            "fonte": "custo cadastrado"}}
    for fid, q in cotacoes.get(item["sku"], {}).items():
        precos[fid] = {"preco": q["preco"], "prazo": q["prazo"], "fonte": "cotação"}
    opcoes = []
    for fid, p in precos.items():
        f = fornecedores[fid]
        opcoes.append({
            "fid": fid, "nome": f["nome"], "preco": p["preco"],
            "prazo": p["prazo"], "fonte": p["fonte"],
            "atraso_medio": f["atraso_medio"], "usual": fid == usual["id"],
            "total": p["preco"] * item["quantidade"],
            "chegada": referencia + timedelta(days=p["prazo"]),
        })
    opcoes.sort(key=lambda o: (o["total"], o["prazo"], o["fid"]))
    return opcoes


# ---------------------------------------------------------------- formatação ---
def fmt_num(n):
    return f"{n:,}".replace(",", ".")


def fmt_moeda(d):
    s = f"{d:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def fmt_data(d):
    return d.strftime("%d/%m/%Y")


def fmt_dec(d):
    return f"{d:.1f}"


def gerar_relatorio(referencia, itens, fornecedores, cotacoes_presente):
    """Monta o relatório do dia (leitura em 2 minutos)."""
    total_geral = sum((i["rec"]["total"] for i in itens), Decimal("0"))
    com_concorrente = [i for i in itens if len(i["opcoes"]) > 1]
    trocas = [i for i in itens if not i["rec"]["usual"]]
    if not itens:
        frase = "Nenhuma cotação hoje: o Agente 02 não trouxe sugestões de compra."
    else:
        frase = (f"{len(itens)} itens cotados a partir das sugestões do Agente 02; "
                 f"custo total recomendado {fmt_moeda(total_geral)}. "
                 f"{len(com_concorrente)} com mais de uma cotação, "
                 f"{len(itens) - len(com_concorrente)} só com o fornecedor usual "
                 f"(sem base de comparação); {len(trocas)} com recomendação "
                 f"diferente do fornecedor usual.")
    fonte_cot = ("cotacoes.csv lido" if cotacoes_presente else
                 "cotacoes.csv não encontrado — comparação limitada ao custo "
                 "cadastrado do fornecedor usual")

    linhas = [
        "# Relatório de Cotação — Mapa por Custo Total",
        "",
        "**Distribuidora Horizonte (empresa-modelo fictícia — dados sintéticos)**  ",
        f"Data de referência: {fmt_data(referencia)} · "
        f"Sugestões do Agente 02 consideradas: {len(itens)} · "
        f"Agente 03 — Cotação",
        f"Cotações concorrentes: {fonte_cot}",
        "",
        f"> {frase}",
        "",
        "## Mapa de cotação (para aprovação humana)",
        "",
        "| SKU | Descrição | Urgência (Ag. 01) | Qtd | Fornecedor recomendado | "
        "Preço unit. | Custo total | Prazo | Chegada prevista | Fonte do preço | "
        "Cotações | Alertas |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for i in itens:
        r, usual = i["rec"], next(o for o in i["opcoes"] if o["usual"])
        alertas = []
        if i["pedir_ja"]:
            alertas.append("PEDIR JÁ (Ag. 02)")
        if len(i["opcoes"]) == 1:
            alertas.append("sem concorrente")
        if not r["usual"]:
            txt = (f"troca de fornecedor: economia de "
                   f"{fmt_moeda(usual['total'] - r['total'])} sobre o usual")
            if i["pedir_ja"] and r["prazo"] > usual["prazo"]:
                txt += f"; chega {r['prazo'] - usual['prazo']} dias depois do usual"
            alertas.append(txt)
        if r["atraso_medio"] >= LIMITE_ATRASO_ALERTA:
            alertas.append(f"fornecedor com atraso médio de {fmt_dec(r['atraso_medio'])} dias")
        linhas.append(
            f"| {i['sku']} | {i['descricao']} | {i['nivel']} "
            f"| {fmt_num(i['quantidade'])} {i['unidade']} "
            f"| {r['nome']} ({r['fid']}) | {fmt_moeda(r['preco'])} "
            f"| **{fmt_moeda(r['total'])}** | {r['prazo']} dias "
            f"| {fmt_data(r['chegada'])} | {r['fonte']} "
            f"| {len(i['opcoes'])} | {'; '.join(alertas) if alertas else '—'} |")
    linhas.append("")

    if com_concorrente:
        linhas += ["## Comparação por item (itens com mais de uma cotação)", "",
                   "| SKU | Fornecedor | Preço unit. | Custo total | Prazo | "
                   "Chegada prevista | Atraso médio | Fonte do preço | Situação |",
                   "|---|---|---|---|---|---|---|---|---|"]
        for i in com_concorrente:
            for o in i["opcoes"]:
                sit = "recomendada" if o is i["rec"] else (
                    "usual" if o["usual"] else "alternativa")
                if o is i["rec"] and o["usual"]:
                    sit = "recomendada (usual)"
                linhas.append(
                    f"| {i['sku']} | {o['nome']} ({o['fid']}) | {fmt_moeda(o['preco'])} "
                    f"| {fmt_moeda(o['total'])} | {o['prazo']} dias "
                    f"| {fmt_data(o['chegada'])} | {fmt_dec(o['atraso_medio'])} dias "
                    f"| {o['fonte']} | {sit} |")
        linhas.append("")

    por_forn = {}
    for i in itens:
        d = por_forn.setdefault(i["rec"]["fid"], {"skus": [], "total": Decimal("0")})
        d["skus"].append(i["sku"])
        d["total"] += i["rec"]["total"]
    if por_forn:
        linhas += ["## Pedido mínimo e condições por fornecedor recomendado", "",
                   "Soma apenas dos itens deste relatório. O agente informa se "
                   "fica abaixo do mínimo; não reagrupa nem troca fornecedor "
                   "para atingir o mínimo (decisão de compra, do humano).", "",
                   "| Fornecedor | Itens | Total recomendado | Pedido mínimo | "
                   "Situação | Condição de pagamento |",
                   "|---|---|---|---|---|---|"]
        for fid in sorted(por_forn):
            f, d = fornecedores[fid], por_forn[fid]
            if d["total"] >= f["pedido_minimo"]:
                sit = "ok"
            else:
                sit = (f"ABAIXO do mínimo — faltam "
                       f"{fmt_moeda(f['pedido_minimo'] - d['total'])}")
            linhas.append(
                f"| {f['nome']} ({fid}) | {', '.join(d['skus'])} "
                f"| {fmt_moeda(d['total'])} | {fmt_moeda(f['pedido_minimo'])} "
                f"| {sit} | {f['condicao']} |")
        linhas.append("")

        atrasados = [fid for fid in sorted(por_forn)
                     if fornecedores[fid]["atraso_medio"] >= LIMITE_ATRASO_ALERTA]
        if atrasados:
            linhas += ["## Atenção — fornecedor recomendado com atraso médio alto", "",
                       "O prazo usado é o prometido; o atraso médio é fato da base, "
                       "mostrado para o humano decidir se antecipa o pedido ou "
                       "prefere outra opção. O agente não decide isso sozinho.", "",
                       "| Fornecedor | Atraso médio | Itens |",
                       "|---|---|---|"]
            for fid in atrasados:
                f = fornecedores[fid]
                linhas.append(f"| {f['nome']} ({fid}) | {fmt_dec(f['atraso_medio'])} "
                              f"dias | {', '.join(por_forn[fid]['skus'])} |")
            linhas.append("")

    linhas += ["---",
               "Como cada linha foi calculada: custo total = quantidade "
               "sugerida pelo Agente 02 × preço unitário (mercadoria; a base "
               "não tem frete, imposto nem desconto por volume). Preço do "
               "fornecedor usual = custo cadastrado em produtos.csv; preço de "
               "outro fornecedor só existe se estiver em cotacoes.csv — o "
               "agente não estima preço. Recomendação = menor custo total "
               "(empate: menor prazo, depois menor código de fornecedor). "
               "Chegada prevista = data de referência + prazo. Itens em "
               "ordem de urgência, data limite e SKU. Este relatório RECOMENDA "
               "para aprovação humana: não fecha compra nem emite pedido "
               "(Agente 04) e não contata fornecedor."]
    return "\n".join(linhas) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Agente 03 — Cotação")
    base = Path(__file__).resolve().parent.parent
    parser.add_argument("--dados", default=str(base / "dados"),
                        help="pasta com produtos.csv, fornecedores.csv e (opcional) cotacoes.csv")
    parser.add_argument("--reposicao",
                        default=str(base / "agentes" / "saidas" / "relatorio_reposicao.md"),
                        help="relatório de reposição gerado pelo Agente 02")
    parser.add_argument("--cotacoes", default=None,
                        help="arquivo de cotações (padrão: <dados>/cotacoes.csv)")
    parser.add_argument("--saida",
                        default=str(base / "agentes" / "saidas" / "relatorio_cotacao.md"),
                        help="arquivo do relatório gerado")
    args = parser.parse_args()
    dados = Path(args.dados)
    arq_cotacoes = Path(args.cotacoes) if args.cotacoes else dados / "cotacoes.csv"

    try:
        referencia, sugestoes = ler_reposicao(Path(args.reposicao))
        fornecedores = carregar_fornecedores(
            ler_csv(dados / "fornecedores.csv", COLUNAS_FORNECEDORES, "fornecedores"))
        produtos = carregar_produtos(
            ler_csv(dados / "produtos.csv", COLUNAS_PRODUTOS, "produtos"))
        cotacoes_presente, cotacoes = carregar_cotacoes(
            arq_cotacoes, produtos, fornecedores)
        itens = []
        for s in sugestoes:
            prod, _ = conferir_com_a_base(s, produtos, fornecedores)
            opcoes = montar_opcoes(s, prod, fornecedores, cotacoes, referencia)
            itens.append({**s, "opcoes": opcoes, "rec": opcoes[0]})
    except FalhaDeEntrada as e:
        # Falha limpa: para, nomeia arquivo/campo e NÃO gera relatório parcial.
        print(f"AGENTE 03 PAROU — {e}", file=sys.stderr)
        return 2

    # Ordenação determinística: urgência, data limite, SKU. Mesma entrada ->
    # mesma saída.
    itens.sort(key=lambda i: (NIVEIS.index(i["nivel"]), i["data_limite"], i["sku"]))

    saida = Path(args.saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(
        gerar_relatorio(referencia, itens, fornecedores, cotacoes_presente),
        encoding="utf-8")

    com_conc = sum(1 for i in itens if len(i["opcoes"]) > 1)
    print(f"Relatório gerado: {saida}")
    print(f"Itens cotados: {len(itens)} | com concorrente: {com_conc} | "
          f"só fornecedor usual: {len(itens) - com_conc} | "
          f"cotacoes.csv: {'lido' if cotacoes_presente else 'ausente'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
