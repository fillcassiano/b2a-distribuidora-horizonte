#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Agente 02 — Previsão e Reposição (Projeto Piloto Distribuidora, B2A).

Missão: transformar os alertas do Agente 01 (ruptura e estoque abaixo do
mínimo) em SUGESTÕES de compra — quantidade, fornecedor usual e data limite
para pedir — para um humano aprovar. O agente sugere; quem compra é humano.

Entradas (CSV, pasta dados/ por padrão):
  - estoque.csv      sku, descricao, familia, estoque_atual, estoque_minimo,
                     giro, unidade (mesma base do Agente 01)
  - vendas.csv       data, sku, cliente_id, quantidade, preco_unitario
                     (histórico para a previsão de demanda; a data de
                     referência é a maior data presente em vendas.csv,
                     mesma convenção do Agente 01)
  - transito.csv     pedido_ref, sku, fornecedor_id, quantidade, data_prevista
                     (pedidos já a caminho entram como abatimento)
  - produtos.csv     sku, descricao, familia, unidade, giro, custo,
                     preco_tabela, estoque_minimo, fornecedor_id
                     (fornecedor_id = fornecedor USUAL do item)
  - fornecedores.csv fornecedor_id, nome, prazo_prometido_dias,
                     condicao_pagamento, pedido_minimo_reais,
                     atraso_medio_dias, entregas_atrasadas_pct
                     (prazo_prometido_dias = lead time usado na data limite)

QUEM ENTRA (fronteira com o Agente 01): somente os itens que o Agente 01
alerta — estoque zerado ou abaixo do mínimo cadastrado, com o mesmo nível de
urgência (regras 1–4 do Agente 01, incluído o rebaixamento da regra 4 quando
o trânsito cobre o mínimo). NÃO entram:
  - itens parados há 60 dias ou mais (regra 5 do Agente 01): vão para
    "revisar mínimo" — comprar antes de revisar o mínimo seria gastar sobre
    um cadastro possivelmente errado;
  - itens sem estoque mínimo cadastrado: sem mínimo não há base para a
    fórmula (vão para a lista "sem mínimo definido" do Agente 01).

REGRAS DE CÁLCULO (escolhas operacionais do piloto, documentadas aqui):
  1) Previsão de demanda: média diária dos últimos 30 dias de vendas —
     MESMA base do Agente 01 (janela de 30 dias até a data de referência).
     Demanda prevista no horizonte = média diária × HORIZONTE_DIAS.
  2) Horizonte de cobertura alvo: HORIZONTE_DIAS = 30 dias. Ou seja, a
     sugestão mira deixar o item, na chegada do pedido, com o estoque
     mínimo MAIS 30 dias de demanda prevista. É uma escolha operacional
     simples e auditável do piloto (ciclo mensal de reposição); pode ser
     ajustada sem mudar o critério de validação.
  3) Quantidade sugerida:
       qtd = demanda prevista no horizonte + estoque mínimo
             − estoque atual − quantidade em trânsito
     Se qtd <= 0, o item NÃO gera sugestão (estoque + trânsito já cobrem o
     alvo) e vai para a lista "sem sugestão" do relatório, com o motivo.
  4) Arredondamento: a base NÃO tem coluna de lote/múltiplo de compra
     (produtos.csv não traz esse campo), então o agente NÃO inventa
     múltiplo: arredonda a quantidade para CIMA até a unidade inteira da
     unidade do item (estoque e vendas já são inteiros, então na prática a
     fórmula já resulta em inteiro; o teto protege o cálculo se a base um
     dia trouxer quantidades fracionadas).
  5) Data limite para pedir: data em que o estoque atual se esgota
     (referência + parte inteira da cobertura atual, em dias;
     cobertura = estoque ÷ média diária;
     item zerado esgota na própria referência) MENOS o lead time do
     fornecedor usual (prazo_prometido_dias de fornecedores.csv — é o campo
     de prazo que a base oferece; não há campo "lead_time" separado).
     Se essa data já passou (ou é a própria referência), a data limite é a
     data de referência e o item é marcado "PEDIR JÁ — data limite vencida".
     Atraso médio do fornecedor NÃO entra na data limite: ele é mostrado
     como alerta à parte, para o humano decidir (antecipar é decisão de
     compra, não do agente).
  6) Fornecedor usual: fornecedor_id de produtos.csv, com o nome de
     fornecedores.csv. SKU sem cadastro em produtos.csv ou fornecedor_id
     desconhecido em fornecedores.csv = falha de entrada (o agente para e
     nomeia), nunca um fornecedor inventado.

O agente NÃO faz: não emite pedido de compra (isso é do Agente 04), não faz
cotação nem compara fornecedores (isso é do Agente 03), não contata
fornecedor, não altera estoque. Só prepara a sugestão para aprovação humana.

Exceções (falha limpa): arquivo faltando, coluna obrigatória ausente ou
renomeada, valor inválido ou estoque negativo -> o agente PARA, diz qual
arquivo e qual campo falhou, não gera relatório parcial e sai com código 2.

Saída: agentes/saidas/relatorio_reposicao.md (relatório único do dia).

Uso:
  python3 agentes/agente_02_reposicao.py [--dados PASTA] [--saida ARQUIVO]

Somente biblioteca padrão do Python 3.
"""

import argparse
import csv
import math
import sys
from datetime import date, timedelta
from pathlib import Path

# Níveis de urgência do Agente 01, do mais grave ao mais leve.
NIVEIS = ["CRÍTICA", "ALTA", "MÉDIA", "BAIXA"]

COLUNAS_ESTOQUE = ["sku", "descricao", "familia", "estoque_atual",
                   "estoque_minimo", "giro", "unidade"]
COLUNAS_VENDAS = ["data", "sku", "cliente_id", "quantidade", "preco_unitario"]
COLUNAS_TRANSITO = ["pedido_ref", "sku", "fornecedor_id", "quantidade",
                    "data_prevista"]
COLUNAS_PRODUTOS = ["sku", "descricao", "familia", "unidade", "giro", "custo",
                    "preco_tabela", "estoque_minimo", "fornecedor_id"]
COLUNAS_FORNECEDORES = ["fornecedor_id", "nome", "prazo_prometido_dias",
                        "condicao_pagamento", "pedido_minimo_reais",
                        "atraso_medio_dias", "entregas_atrasadas_pct"]

JANELA_PREVISAO_DIAS = 30   # média diária sobre os últimos 30 dias (= Agente 01)
HORIZONTE_DIAS = 30         # cobertura alvo além do mínimo (regra 2)
DIAS_PARADO = 60            # regra 5 do Agente 01: fora da reposição


class FalhaDeEntrada(Exception):
    """Erro de entrada: o agente para e reporta, sem relatório parcial."""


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


def inteiro(valor, arquivo, campo, sku):
    """Converte para int; valor vazio/inválido é falha de entrada."""
    try:
        return int(str(valor).strip())
    except (TypeError, ValueError):
        raise FalhaDeEntrada(
            f"arquivo {arquivo}: campo '{campo}' inválido para o SKU {sku}: "
            f"{valor!r} (esperado número inteiro)")


def numero(valor, arquivo, campo, rotulo):
    """Converte para float; valor vazio/inválido é falha de entrada."""
    try:
        return float(str(valor).strip())
    except (TypeError, ValueError):
        raise FalhaDeEntrada(
            f"arquivo {arquivo}: campo '{campo}' inválido para {rotulo}: "
            f"{valor!r} (esperado número)")


def carregar_estoque(linhas):
    """Valida e indexa o estoque por SKU (mesmas validações do Agente 01)."""
    itens = {}
    for l in linhas:
        sku = (l["sku"] or "").strip()
        if not sku:
            raise FalhaDeEntrada("arquivo estoque.csv: linha sem SKU")
        atual = inteiro(l["estoque_atual"], "estoque.csv", "estoque_atual", sku)
        if atual < 0:
            raise FalhaDeEntrada(
                f"arquivo estoque.csv: estoque negativo no SKU {sku} "
                f"(estoque_atual = {atual}). Divergência a conferir — "
                f"nenhum número foi corrigido pelo agente.")
        bruto_min = (l["estoque_minimo"] or "").strip()
        item = {
            "sku": sku, "descricao": l["descricao"], "familia": l["familia"],
            "giro": (l["giro"] or "").strip().lower(), "unidade": l["unidade"],
            "estoque": atual,
            "minimo": None if bruto_min == "" else
                      inteiro(bruto_min, "estoque.csv", "estoque_minimo", sku),
        }
        if item["giro"] not in ("alto", "medio", "baixo"):
            raise FalhaDeEntrada(
                f"arquivo estoque.csv: campo 'giro' inválido para o SKU {sku}: "
                f"{l['giro']!r} (esperado alto, medio ou baixo)")
        itens[sku] = item
    return itens


def analisar_vendas(linhas, itens):
    """Calcula, por SKU: total vendido nos últimos 30 dias e última venda.

    A data de referência ("hoje" do relatório) é a maior data de vendas.csv.
    """
    if not linhas:
        raise FalhaDeEntrada("arquivo vendas.csv: nenhuma linha de venda")
    try:
        datas = [date.fromisoformat((l["data"] or "").strip()) for l in linhas]
    except ValueError:
        raise FalhaDeEntrada("arquivo vendas.csv: campo 'data' com valor inválido "
                             "(esperado AAAA-MM-DD)")
    referencia = max(datas)
    corte = referencia - timedelta(days=JANELA_PREVISAO_DIAS - 1)
    vendas_30d = {sku: 0 for sku in itens}
    ultima_venda = {}
    for l, d in zip(linhas, datas):
        sku = (l["sku"] or "").strip()
        if sku not in itens:
            continue  # venda de SKU fora do arquivo de estoque: ignora
        qtd = inteiro(l["quantidade"], "vendas.csv", "quantidade", sku)
        if d >= corte:
            vendas_30d[sku] += qtd
        if sku not in ultima_venda or d > ultima_venda[sku]:
            ultima_venda[sku] = d
    return referencia, vendas_30d, ultima_venda


def carregar_transito(linhas, itens):
    """Soma as quantidades em trânsito por SKU."""
    transito = {}
    for l in linhas:
        sku = (l["sku"] or "").strip()
        if sku not in itens:
            continue
        qtd = inteiro(l["quantidade"], "transito.csv", "quantidade", sku)
        transito[sku] = transito.get(sku, 0) + qtd
    return transito


def carregar_fornecedores(linhas):
    """Indexa fornecedores por id, com prazo (lead time) e atraso médio."""
    fornecedores = {}
    for l in linhas:
        fid = (l["fornecedor_id"] or "").strip()
        if not fid:
            raise FalhaDeEntrada("arquivo fornecedores.csv: linha sem fornecedor_id")
        fornecedores[fid] = {
            "id": fid, "nome": l["nome"],
            "prazo": inteiro(l["prazo_prometido_dias"], "fornecedores.csv",
                             "prazo_prometido_dias", fid),
            "atraso_medio": numero(l["atraso_medio_dias"], "fornecedores.csv",
                                   "atraso_medio_dias", fid),
        }
    return fornecedores


def carregar_produtos(linhas, itens, fornecedores):
    """Fornecedor usual por SKU (produtos.csv), validado contra fornecedores."""
    usual = {}
    for l in linhas:
        sku = (l["sku"] or "").strip()
        if sku not in itens:
            continue
        fid = (l["fornecedor_id"] or "").strip()
        if not fid or fid not in fornecedores:
            raise FalhaDeEntrada(
                f"arquivo produtos.csv: fornecedor usual desconhecido para o "
                f"SKU {sku}: {l['fornecedor_id']!r} (não consta em "
                f"fornecedores.csv). O agente não inventa fornecedor.")
        usual[sku] = fornecedores[fid]
    for sku in itens:
        if sku not in usual:
            raise FalhaDeEntrada(
                f"arquivo produtos.csv: SKU {sku} sem cadastro em produtos.csv "
                f"(fornecedor usual não identificado)")
    return usual


def classificar_nivel(item, media_diaria, dias_sem_venda, qtd_transito):
    """Reproduz as regras 1–5 do Agente 01 para saber quem ele alerta.

    O Agente 02 consome os alertas do Agente 01: usa exatamente os mesmos
    critérios e limiares, para nunca sugerir compra de item que o Agente 01
    não alertou — nem deixar de sugerir para item alertado.
    Retorna (nivel, cobertura) ou ("REVISAR"/None, cobertura).
    """
    estoque, minimo = item["estoque"], item["minimo"]
    cobertura = (estoque / media_diaria) if media_diaria > 0 else None
    zerado = estoque == 0
    abaixo = minimo is not None and estoque < minimo

    # Regra 5 — parado há 60+ dias: "revisar mínimo", fora da reposição.
    if dias_sem_venda >= DIAS_PARADO and (zerado or abaixo):
        return "REVISAR", cobertura
    if not zerado and not abaixo:
        return None, cobertura

    if zerado:
        nivel = "CRÍTICA" if item["giro"] in ("alto", "medio") else "MÉDIA"
    elif cobertura is None:
        nivel = "BAIXA"  # sem venda nos últimos 30 dias
    elif cobertura < 3:
        nivel = "ALTA"
    elif cobertura <= 7:
        nivel = "MÉDIA"
    else:
        nivel = "BAIXA"

    # Regra 4 — trânsito que cobre o mínimo rebaixa um nível.
    if qtd_transito > 0 and (estoque + qtd_transito) >= minimo:
        i = NIVEIS.index(nivel)
        nivel = NIVEIS[min(i + 1, len(NIVEIS) - 1)]
    return nivel, cobertura


def fmt_num(n):
    return f"{n:,}".replace(",", ".")


def fmt_data(d):
    return d.strftime("%d/%m/%Y")


def gerar_relatorio(referencia, sugestoes, sem_sugestao, total_alertas):
    """Monta o relatório do dia (leitura em 2 minutos)."""
    urgentes = [s for s in sugestoes if s["pedir_ja"]]
    if urgentes:
        frase = (f"{len(sugestoes)} sugestões de compra a partir dos alertas "
                 f"do Agente 01; {len(urgentes)} com data limite já vencida "
                 f"(pedir já): " +
                 ", ".join(s["sku"] for s in urgentes) + ".")
    elif sugestoes:
        frase = (f"{len(sugestoes)} sugestões de compra a partir dos alertas "
                 f"do Agente 01; nenhuma com data limite vencida.")
    else:
        frase = "Nenhuma sugestão de compra hoje: estoque + trânsito cobrem os alertas."

    linhas = [
        "# Relatório de Previsão e Reposição — Sugestões de Compra",
        "",
        "**Distribuidora Horizonte (empresa-modelo fictícia — dados sintéticos)**  ",
        f"Data de referência: {fmt_data(referencia)} · "
        f"Alertas do Agente 01 considerados: {total_alertas} · "
        f"Agente 02 — Previsão e Reposição",
        "",
        f"> {frase}",
        "",
        "## Sugestões de compra (para aprovação humana)",
        "",
        "| SKU | Descrição | Urgência (Ag. 01) | Estoque | Mínimo | Média/dia | "
        "Em trânsito | Qtd sugerida | Fornecedor usual | Prazo | Data limite |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for s in sugestoes:
        limite = fmt_data(s["data_limite"]) + (" — PEDIR JÁ" if s["pedir_ja"] else "")
        linhas.append(
            f"| {s['sku']} | {s['descricao']} | {s['nivel']} | {s['estoque']} "
            f"| {s['minimo']} | {s['media_diaria']:.2f} | {s['transito']} "
            f"| **{fmt_num(s['quantidade'])} {s['unidade']}** "
            f"| {s['fornecedor']['nome']} ({s['fornecedor']['id']}) "
            f"| {s['fornecedor']['prazo']} dias | {limite} |")
    linhas.append("")

    atrasados = [s for s in sugestoes if s["fornecedor"]["atraso_medio"] >= 3]
    if atrasados:
        linhas += ["## Atenção — fornecedor com atraso médio alto", "",
                   "A data limite usa o prazo prometido; o atraso médio abaixo "
                   "é fato da base, mostrado para o humano decidir se antecipa "
                   "o pedido. O agente não antecipa por conta própria.", "",
                   "| Fornecedor | Atraso médio | Itens nesta lista |",
                   "|---|---|---|"]
        vistos = {}
        for s in atrasados:
            vistos.setdefault(s["fornecedor"]["id"], (s["fornecedor"], []))[1].append(s["sku"])
        for fid in sorted(vistos):
            forn, skus = vistos[fid]
            linhas.append(f"| {forn['nome']} ({fid}) | {forn['atraso_medio']:.1f} dias "
                          f"| {', '.join(skus)} |")
        linhas.append("")

    if sem_sugestao:
        linhas += ["## Alertas sem sugestão de compra", "",
                   "Estoque atual + trânsito já cobrem o mínimo + a demanda "
                   "prevista no horizonte: comprar agora seria excesso.", "",
                   "| SKU | Descrição | Estoque | Mínimo | Em trânsito |",
                   "|---|---|---|---|---|"]
        for s in sem_sugestao:
            linhas.append(f"| {s['sku']} | {s['descricao']} | {s['estoque']} "
                          f"| {s['minimo']} | {s['transito']} |")
        linhas.append("")

    linhas += ["---",
               "Como cada quantidade foi calculada: demanda prevista = média "
               "diária dos últimos 30 dias de vendas × 30 dias de horizonte; "
               "quantidade sugerida = demanda prevista + estoque mínimo − "
               "estoque atual − em trânsito, arredondada para cima à unidade "
               "inteira (a base não cadastra lote/múltiplo de compra). Data "
               "limite = data de esgotamento do estoque atual (referência + "
               "cobertura) − prazo prometido do fornecedor usual; se já "
               "passou, vale a data de referência e o item é marcado PEDIR JÁ. "
               "Este relatório SUGERE a compra: não emite pedido (Agente 04) "
               "nem faz cotação (Agente 03). Aprovação é humana."]
    return "\n".join(linhas) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Agente 02 — Previsão e Reposição")
    base = Path(__file__).resolve().parent.parent
    parser.add_argument("--dados", default=str(base / "dados"),
                        help="pasta com os CSVs de entrada")
    parser.add_argument("--saida", default=str(base / "agentes" / "saidas" / "relatorio_reposicao.md"),
                        help="arquivo do relatório gerado")
    args = parser.parse_args()
    dados = Path(args.dados)

    try:
        itens = carregar_estoque(
            ler_csv(dados / "estoque.csv", COLUNAS_ESTOQUE, "estoque"))
        referencia, vendas_30d, ultima_venda = analisar_vendas(
            ler_csv(dados / "vendas.csv", COLUNAS_VENDAS, "vendas"), itens)
        transito = carregar_transito(
            ler_csv(dados / "transito.csv", COLUNAS_TRANSITO, "trânsito"), itens)
        fornecedores = carregar_fornecedores(
            ler_csv(dados / "fornecedores.csv", COLUNAS_FORNECEDORES, "fornecedores"))
        usual = carregar_produtos(
            ler_csv(dados / "produtos.csv", COLUNAS_PRODUTOS, "produtos"),
            itens, fornecedores)
    except FalhaDeEntrada as e:
        # Falha limpa: para, nomeia arquivo/campo e NÃO gera relatório parcial.
        print(f"AGENTE 02 PAROU — {e}", file=sys.stderr)
        return 2

    sugestoes, sem_sugestao = [], []
    total_alertas = 0
    for sku in sorted(itens):
        item = itens[sku]
        if item["minimo"] is None:
            continue  # sem mínimo definido: fora (lista do Agente 01)
        media_diaria = vendas_30d.get(sku, 0) / JANELA_PREVISAO_DIAS
        ultima = ultima_venda.get(sku)
        dias_sem_venda = (referencia - ultima).days if ultima else 10 ** 6
        qtd_transito = transito.get(sku, 0)
        nivel, cobertura = classificar_nivel(
            item, media_diaria, dias_sem_venda, qtd_transito)
        if nivel is None or nivel == "REVISAR":
            continue  # sem alerta do Agente 01, ou "revisar mínimo": sem compra
        total_alertas += 1

        demanda = media_diaria * HORIZONTE_DIAS
        bruto = demanda + item["minimo"] - item["estoque"] - qtd_transito
        registro = {**item, "nivel": nivel, "cobertura": cobertura,
                    "media_diaria": media_diaria, "transito": qtd_transito,
                    "fornecedor": usual[sku]}
        if bruto <= 0:
            sem_sugestao.append(registro)
            continue

        # Data limite: esgotamento (referência + cobertura) − lead time.
        dias_cobertura = math.floor(cobertura) if cobertura is not None else 0
        esgotamento = referencia + timedelta(days=dias_cobertura)
        limite = esgotamento - timedelta(days=usual[sku]["prazo"])
        pedir_ja = limite <= referencia
        if pedir_ja:
            limite = referencia
        registro.update({"quantidade": math.ceil(bruto),
                         "data_limite": limite, "pedir_ja": pedir_ja})
        sugestoes.append(registro)

    # Ordenação determinística: nível do Agente 01, cobertura crescente
    # (sem cobertura por último), SKU. Mesma entrada -> mesma saída.
    def chave(s):
        return (NIVEIS.index(s["nivel"]),
                s["cobertura"] if s["cobertura"] is not None else float("inf"),
                s["sku"])
    sugestoes.sort(key=chave)
    sem_sugestao.sort(key=lambda s: s["sku"])

    saida = Path(args.saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(
        gerar_relatorio(referencia, sugestoes, sem_sugestao, total_alertas),
        encoding="utf-8")

    print(f"Relatório gerado: {saida}")
    print(f"Alertas do Agente 01: {total_alertas} | sugestões de compra: "
          f"{len(sugestoes)} | sem sugestão (já coberto): {len(sem_sugestao)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
