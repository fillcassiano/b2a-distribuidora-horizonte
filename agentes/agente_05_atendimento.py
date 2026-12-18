#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Agente 05 — Atendimento ao Lojista (Projeto Piloto Distribuidora, B2A).

Missão: atender os lojistas (clientes da distribuidora) nas consultas
rotineiras, respondendo SOMENTE com fatos da base: status do último pedido
(vendas.csv), disponibilidade de item (estoque.csv, cruzada com o relatório
do Agente 01 e com transito.csv) e preço de tabela (produtos.csv). O que
sai do escopo — desconto, condição comercial não cadastrada, reclamação —
o agente NÃO resolve: encaminha para um humano.

Escopo do piloto: não há canal real (sem WhatsApp/telefone). As "mensagens"
dos lojistas chegam simuladas em dados/mensagens_simuladas.csv e as
respostas saem no relatório do dia, prontas para o canal quando ele existir.

Entradas:
  - dados/mensagens_simuladas.csv   mensagem_id, cliente_id, tipo, sku,
                     texto. Tipos: STATUS_PEDIDO, DISPONIBILIDADE, PRECO
                     (respondidos pelo agente), DESCONTO e RECLAMACAO
                     (encaminhados para humano). sku é obrigatório em
                     DISPONIBILIDADE e PRECO; nos demais tipos é ignorado.
  - dados/clientes.csv      cliente_id, nome, bairro, perfil, tabela,
                     limite_credito, frequencia_media_dias, ultima_compra
  - dados/vendas.csv        data, sku, cliente_id, quantidade,
                     preco_unitario (fonte do status de pedido; a maior
                     data do arquivo é a data de referência, como nos
                     demais agentes)
  - dados/estoque.csv       sku, descricao, familia, estoque_atual,
                     estoque_minimo, giro, unidade
  - dados/produtos.csv      sku, descricao, familia, unidade, giro, custo,
                     preco_tabela, estoque_minimo, fornecedor_id
  - dados/transito.csv      pedido_ref, sku, fornecedor_id, quantidade,
                     data_prevista (única fonte de "previsão de chegada")
  - agentes/saidas/relatorio_ruptura.md   saída do Agente 01: o nível de
                     urgência e o estoque dela têm de bater com a base;
                     divergência = parar (relatório velho ou base alterada)

REGRAS DE ATENDIMENTO (a fronteira deste agente):
  1) STATUS_PEDIDO: responde a compra mais recente do cliente em
     vendas.csv — data, itens e total recalculado das linhas daquela data.
     Nada além do histórico: sem prometer status de entrega que a base
     não registra.
  2) DISPONIBILIDADE: estoque > 0 → informa a quantidade em estoque na
     data de referência. Estoque = 0 → item em ruptura (nível do Agente
     01); se houver pedido em trânsito, informa a PREVISÃO de chegada
     dele (data de transito.csv, dita como previsão, nunca garantia de
     entrega); sem trânsito, diz que não há previsão cadastrada.
  3) PRECO: responde o preco_tabela cadastrado. O agente não oferece
     desconto, prazo nem condição diferente da cadastrada — condição
     comercial é da equipe comercial.
  4) DESCONTO e RECLAMACAO: o agente não decide nem responde o mérito;
     registra a mensagem de recebimento e ENCAMINHA para humano.
  5) Cliente inativo (última compra há mais de 30 dias da referência):
     o atendimento acontece normalmente, mas o relatório SINALIZA a
     inatividade para a equipe fazer contato comercial. A sinalização é
     interna — não vai na resposta ao lojista.

CONSISTÊNCIA (fidelidade ao dado, como nos demais agentes):
  - ultima_compra de clientes.csv tem de bater com a maior data de
    vendas.csv daquele cliente; divergência = parar.
  - Para SKU consultado, o estoque do relatório do Agente 01 (quando o
    SKU consta nele) tem de bater com estoque.csv; item com estoque 0
    precisa constar no relatório do Agente 01 — senão, parar.

O agente NÃO faz: não promete data de entrega, não oferece desconto nem
condição não cadastrada, não fecha pedido de venda (isso é de Pedidos e
Orçamentos, do backlog), não altera preço, estoque ou cadastro, não
atende cliente fora do cadastro.

Exceções (falha limpa): arquivo faltando, coluna obrigatória ausente ou
renomeada, valor inválido, mensagem duplicada, cliente ou SKU
desconhecido, tipo de mensagem fora do conjunto, divergência entre
clientes.csv e vendas.csv ou entre o relatório do Agente 01 e a base ->
o agente PARA, diz qual arquivo e qual campo falhou, não gera relatório
parcial e sai com código 2.

Saída: agentes/saidas/relatorio_atendimento.md (atendimentos do dia).

Uso:
  python3 agentes/agente_05_atendimento.py [--dados PASTA]
                     [--mensagens ARQUIVO] [--ruptura ARQUIVO]
                     [--saida ARQUIVO]

Somente biblioteca padrão do Python 3.
"""

import argparse
import csv
import re
import sys
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

# Tipos de mensagem: respondidos pelo agente x encaminhados para humano.
TIPOS_RESPONDIDOS = ["STATUS_PEDIDO", "DISPONIBILIDADE", "PRECO"]
TIPOS_ENCAMINHADOS = ["DESCONTO", "RECLAMACAO"]
TIPOS = TIPOS_RESPONDIDOS + TIPOS_ENCAMINHADOS
TIPOS_COM_SKU = ["DISPONIBILIDADE", "PRECO"]
LIMITE_INATIVIDADE_DIAS = 30

COLUNAS_MENSAGENS = ["mensagem_id", "cliente_id", "tipo", "sku", "texto"]
COLUNAS_CLIENTES = ["cliente_id", "nome", "bairro", "perfil", "tabela",
                    "limite_credito", "frequencia_media_dias", "ultima_compra"]
COLUNAS_VENDAS = ["data", "sku", "cliente_id", "quantidade", "preco_unitario"]
COLUNAS_ESTOQUE = ["sku", "descricao", "familia", "estoque_atual",
                   "estoque_minimo", "giro", "unidade"]
COLUNAS_PRODUTOS = ["sku", "descricao", "familia", "unidade", "giro", "custo",
                    "preco_tabela", "estoque_minimo", "fornecedor_id"]
COLUNAS_TRANSITO = ["pedido_ref", "sku", "fornecedor_id", "quantidade",
                    "data_prevista"]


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


def data_iso(valor, arquivo, campo, rotulo):
    """Converte 'AAAA-MM-DD' para date; formato inválido é falha de entrada."""
    try:
        return datetime.strptime(str(valor).strip(), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        raise FalhaDeEntrada(
            f"arquivo {arquivo}: campo '{campo}' inválido para {rotulo}: "
            f"{valor!r} (esperado data AAAA-MM-DD)")


def carregar_clientes(linhas):
    """Indexa clientes por id, com a data da última compra já convertida."""
    clientes = {}
    for l in linhas:
        cid = (l["cliente_id"] or "").strip()
        if not cid:
            raise FalhaDeEntrada("arquivo clientes.csv: linha sem cliente_id")
        if cid in clientes:
            raise FalhaDeEntrada(
                f"arquivo clientes.csv: cliente_id duplicado: {cid}")
        clientes[cid] = {
            "id": cid, "nome": l["nome"],
            "ultima_compra": data_iso(l["ultima_compra"], "clientes.csv",
                                      "ultima_compra", f"o cliente {cid}"),
        }
    return clientes


def carregar_produtos(linhas):
    """Indexa produtos por SKU: descrição, unidade e preço de tabela."""
    produtos = {}
    for l in linhas:
        sku = (l["sku"] or "").strip()
        if not sku:
            raise FalhaDeEntrada("arquivo produtos.csv: linha sem SKU")
        if sku in produtos:
            raise FalhaDeEntrada(f"arquivo produtos.csv: SKU duplicado: {sku}")
        produtos[sku] = {
            "sku": sku, "descricao": l["descricao"], "unidade": l["unidade"],
            "preco_tabela": decimal(l["preco_tabela"], "produtos.csv",
                                    "preco_tabela", f"o SKU {sku}"),
        }
    return produtos


def carregar_estoque(linhas):
    """Indexa o estoque por SKU. Estoque negativo é falha (não se 'corrige')."""
    estoque = {}
    for l in linhas:
        sku = (l["sku"] or "").strip()
        if not sku:
            raise FalhaDeEntrada("arquivo estoque.csv: linha sem SKU")
        if sku in estoque:
            raise FalhaDeEntrada(f"arquivo estoque.csv: SKU duplicado: {sku}")
        atual = inteiro(l["estoque_atual"], "estoque.csv", "estoque_atual",
                        f"o SKU {sku}")
        if atual < 0:
            raise FalhaDeEntrada(
                f"arquivo estoque.csv: campo 'estoque_atual' negativo para o "
                f"SKU {sku}: {atual}. Estoque negativo é erro de entrada — "
                f"o agente para em vez de interpretar o número.")
        estoque[sku] = {"sku": sku, "descricao": l["descricao"],
                        "atual": atual, "unidade": l["unidade"]}
    return estoque


def carregar_transito(linhas, estoque):
    """Agrupa o trânsito por SKU: quantidade total e menor data prevista."""
    transito = {}
    for l in linhas:
        sku = (l["sku"] or "").strip()
        if sku not in estoque:
            raise FalhaDeEntrada(
                f"arquivo transito.csv: SKU {sku!r} não consta em estoque.csv")
        qtd = inteiro(l["quantidade"], "transito.csv", "quantidade",
                      f"o pedido {l['pedido_ref']}")
        if qtd <= 0:
            raise FalhaDeEntrada(
                f"arquivo transito.csv: 'quantidade' deve ser maior que zero "
                f"no pedido {l['pedido_ref']}: {qtd}")
        prevista = data_iso(l["data_prevista"], "transito.csv",
                            "data_prevista", f"o pedido {l['pedido_ref']}")
        t = transito.setdefault(sku, {"quantidade": 0, "chegada": prevista})
        t["quantidade"] += qtd
        t["chegada"] = min(t["chegada"], prevista)
    return transito


def analisar_vendas(linhas, clientes, produtos):
    """Data de referência e, por cliente, a compra mais recente.

    Retorna (referencia, {cliente_id: {"data": date, "itens": [...],
    "total": Decimal}}). Também devolve o conjunto de clientes com venda,
    para a conferência de consistência com clientes.csv.
    """
    if not linhas:
        raise FalhaDeEntrada("arquivo vendas.csv: nenhuma venda registrada")
    referencia = None
    por_cliente = {}
    for l in linhas:
        d = data_iso(l["data"], "vendas.csv", "data", "uma linha de venda")
        referencia = d if referencia is None else max(referencia, d)
        cid = (l["cliente_id"] or "").strip()
        sku = (l["sku"] or "").strip()
        if cid not in clientes:
            raise FalhaDeEntrada(
                f"arquivo vendas.csv: cliente_id {cid!r} não consta em "
                f"clientes.csv")
        if sku not in produtos:
            raise FalhaDeEntrada(
                f"arquivo vendas.csv: SKU {sku!r} não consta em produtos.csv")
        qtd = inteiro(l["quantidade"], "vendas.csv", "quantidade",
                      f"a venda do SKU {sku}")
        preco = decimal(l["preco_unitario"], "vendas.csv", "preco_unitario",
                        f"a venda do SKU {sku}")
        por_cliente.setdefault(cid, []).append(
            {"data": d, "sku": sku, "quantidade": qtd, "preco": preco})
    ultimas = {}
    for cid, vendas in por_cliente.items():
        ultima = max(v["data"] for v in vendas)
        do_dia = sorted((v for v in vendas if v["data"] == ultima),
                        key=lambda v: v["sku"])
        ultimas[cid] = {
            "data": ultima, "itens": do_dia,
            "total": sum((v["quantidade"] * v["preco"] for v in do_dia),
                         Decimal("0")),
        }
    return referencia, ultimas


def conferir_clientes(clientes, ultimas):
    """ultima_compra do cadastro tem de bater com o histórico de vendas."""
    for cid, c in clientes.items():
        if cid not in ultimas:
            raise FalhaDeEntrada(
                f"cliente {cid} ({c['nome']}): ultima_compra "
                f"{c['ultima_compra'].strftime('%d/%m/%Y')} em clientes.csv, "
                f"mas nenhuma venda dele em vendas.csv. Cadastro e histórico "
                f"divergem — o agente para em vez de escolher uma versão.")
        if ultimas[cid]["data"] != c["ultima_compra"]:
            raise FalhaDeEntrada(
                f"cliente {cid} ({c['nome']}): ultima_compra em clientes.csv "
                f"({c['ultima_compra'].strftime('%d/%m/%Y')}) difere da maior "
                f"data em vendas.csv "
                f"({ultimas[cid]['data'].strftime('%d/%m/%Y')}). Cadastro "
                f"desatualizado ou histórico alterado — o agente para.")


def ler_relatorio_ruptura(caminho: Path):
    """Lê o relatório do Agente 01: {sku: {"estoque": int, "secao": str}}.

    Recolhe as tabelas que têm coluna 'Estoque' (níveis de urgência,
    'Revisar mínimo' e 'Sem mínimo definido'). Formato inesperado = parar.
    """
    if not caminho.exists():
        raise FalhaDeEntrada(
            f"relatório do Agente 01 não encontrado: {caminho}. "
            f"Rode o Agente 01 antes do Agente 05.")
    texto = caminho.read_text(encoding="utf-8")
    nome = caminho.name
    if "# Relatório de Ruptura" not in texto:
        raise FalhaDeEntrada(
            f"arquivo {nome}: não parece o relatório do Agente 01 "
            f"(título esperado: 'Relatório de Ruptura')")
    m = re.search(r"Data de referência: (\d{2}/\d{2}/\d{4})", texto)
    if not m:
        raise FalhaDeEntrada(f"arquivo {nome}: 'Data de referência' não encontrada")
    try:
        referencia = datetime.strptime(m.group(1), "%d/%m/%Y").date()
    except ValueError:
        raise FalhaDeEntrada(
            f"arquivo {nome}: data de referência inválida: {m.group(1)}")

    def celulas(l):
        return [c.strip() for c in l.strip().strip("|").split("|")]

    itens = {}
    secao = ""
    linhas = texto.splitlines()
    i = 0
    while i < len(linhas):
        l = linhas[i]
        if l.startswith("## "):
            secao = l[3:].strip()
            i += 1
            continue
        if l.startswith("|") and "Estoque" in celulas(l):
            cab = celulas(l)
            idx_estoque = cab.index("Estoque")
            i += 2  # pula cabeçalho e separador
            while i < len(linhas) and linhas[i].startswith("|"):
                c = celulas(linhas[i])
                if len(c) != len(cab):
                    raise FalhaDeEntrada(
                        f"arquivo {nome}: linha de tabela com número de "
                        f"colunas inesperado: {linhas[i]!r}")
                sku = c[0]
                if sku in itens:
                    raise FalhaDeEntrada(
                        f"arquivo {nome}: SKU repetido nas tabelas: {sku}")
                itens[sku] = {
                    "estoque": inteiro(c[idx_estoque], nome, "Estoque",
                                       f"o SKU {sku}"),
                    "secao": secao,
                }
                i += 1
            continue
        i += 1
    return referencia, itens


def nivel_do_agente_01(secao):
    """Rótulo curto do nível a partir do título da seção do relatório."""
    for nivel in ("CRÍTICA", "ALTA", "MÉDIA", "BAIXA"):
        if secao == nivel:
            return nivel
    if secao.startswith("Revisar mínimo"):
        return "Revisar mínimo"
    if secao.startswith("Sem mínimo"):
        return "Sem mínimo definido"
    return secao


def ler_mensagens(caminho: Path, clientes, produtos):
    """Lê e valida as mensagens simuladas dos lojistas."""
    if not caminho.exists():
        raise FalhaDeEntrada(
            f"arquivo de mensagens dos lojistas não encontrado: {caminho}. "
            f"Sem mensagens não há atendimento — o Agente 05 não inventa "
            f"conversa.")
    mensagens, vistos = [], set()
    for l in ler_csv(caminho, COLUNAS_MENSAGENS, "mensagens dos lojistas"):
        mid = (l["mensagem_id"] or "").strip()
        if not mid:
            raise FalhaDeEntrada(f"arquivo {caminho.name}: linha sem mensagem_id")
        if mid in vistos:
            raise FalhaDeEntrada(
                f"arquivo {caminho.name}: mensagem_id duplicado: {mid}")
        vistos.add(mid)
        cid = (l["cliente_id"] or "").strip()
        if cid not in clientes:
            raise FalhaDeEntrada(
                f"arquivo {caminho.name}, mensagem {mid}: cliente_id {cid!r} "
                f"não consta em clientes.csv. O agente não atende cliente "
                f"fora do cadastro.")
        tipo = (l["tipo"] or "").strip()
        if tipo not in TIPOS:
            raise FalhaDeEntrada(
                f"arquivo {caminho.name}, mensagem {mid}: campo 'tipo' "
                f"inválido: {tipo!r} (esperado um de: {', '.join(TIPOS)})")
        sku = (l["sku"] or "").strip()
        if tipo in TIPOS_COM_SKU:
            if not sku:
                raise FalhaDeEntrada(
                    f"arquivo {caminho.name}, mensagem {mid}: tipo {tipo} "
                    f"exige o campo 'sku' preenchido")
            if sku not in produtos:
                raise FalhaDeEntrada(
                    f"arquivo {caminho.name}, mensagem {mid}: SKU {sku!r} "
                    f"não consta em produtos.csv")
        mensagens.append({"id": mid, "cliente_id": cid, "tipo": tipo,
                          "sku": sku, "texto": (l["texto"] or "").strip()})
    if not mensagens:
        raise FalhaDeEntrada(
            f"arquivo {caminho.name}: nenhuma mensagem registrada")
    mensagens.sort(key=lambda m: m["id"])
    return mensagens


# ---------------------------------------------------------------- atendimento ---
def atender(m, ctx):
    """Classifica a mensagem e monta (situacao, fato, resposta).

    situacao: "RESPONDIDA" ou "ENCAMINHADA". fato: resumo estruturado do
    que a base diz (vai para a tabela do relatório). resposta: texto que
    seria enviado ao lojista pelo canal.
    """
    cliente = ctx["clientes"][m["cliente_id"]]
    nome = cliente["nome"]
    if m["tipo"] == "STATUS_PEDIDO":
        u = ctx["ultimas"][m["cliente_id"]]
        fato = (f"última compra em {fmt_data(u['data'])} · "
                f"{len(u['itens'])} "
                f"{'item' if len(u['itens']) == 1 else 'itens'} · "
                f"total {fmt_moeda(u['total'])}")
        itens_txt = "; ".join(
            f"{ctx['produtos'][v['sku']]['descricao']} "
            f"({v['quantidade']} "
            f"{ctx['produtos'][v['sku']]['unidade']} × "
            f"{fmt_moeda(v['preco'])})" for v in u["itens"])
        resposta = (
            f"Olá, {nome}! Sua compra mais recente na Distribuidora "
            f"Horizonte foi em {fmt_data(u['data'])}: "
            f"{len(u['itens'])} "
            f"{'item' if len(u['itens']) == 1 else 'itens'}, total de "
            f"{fmt_moeda(u['total'])}. Itens: {itens_txt}. "
            f"Posso ajudar em mais alguma coisa?")
        return "RESPONDIDA", fato, resposta

    if m["tipo"] == "DISPONIBILIDADE":
        sku = m["sku"]
        prod = ctx["produtos"][sku]
        est = ctx["estoque"][sku]
        un = prod["unidade"]
        if est["atual"] > 0:
            fato = f"estoque atual: {fmt_num(est['atual'])} {un}"
            resposta = (
                f"Olá, {nome}! Temos {prod['descricao']} em estoque: "
                f"{fmt_num(est['atual'])} {un} na data de hoje "
                f"({fmt_data(ctx['referencia'])}). "
                f"Posso ajudar em mais alguma coisa?")
            return "RESPONDIDA", fato, resposta
        # Estoque zero: ruptura. O nível vem do relatório do Agente 01,
        # já conferido com a base na carga.
        nivel = nivel_do_agente_01(ctx["ruptura"][sku]["secao"])
        t = ctx["transito"].get(sku)
        if t:
            fato = (f"estoque 0 — ruptura (Ag. 01: {nivel}); chegada em "
                    f"trânsito: {fmt_num(t['quantidade'])} {un} em "
                    f"{fmt_data(t['chegada'])}")
            resposta = (
                f"Olá, {nome}! No momento, {prod['descricao']} está em "
                f"falta no nosso estoque. Há um pedido nosso a caminho, "
                f"com previsão de chegada em {fmt_data(t['chegada'])} "
                f"({fmt_num(t['quantidade'])} {un}). É a previsão de "
                f"chegada ao nosso centro de distribuição, não uma "
                f"garantia de data de entrega — quando o item chegar, a "
                f"equipe confirma com você.")
        else:
            fato = (f"estoque 0 — ruptura (Ag. 01: {nivel}); sem chegada "
                    f"em trânsito")
            resposta = (
                f"Olá, {nome}! No momento, {prod['descricao']} está em "
                f"falta no nosso estoque e ainda não há previsão de "
                f"chegada cadastrada. Registrei sua consulta — se "
                f"quiser, a equipe comercial te avisa quando houver "
                f"novidade.")
        return "RESPONDIDA", fato, resposta

    if m["tipo"] == "PRECO":
        prod = ctx["produtos"][m["sku"]]
        fato = f"preço de tabela: {fmt_moeda(prod['preco_tabela'])}"
        resposta = (
            f"Olá, {nome}! O preço de tabela cadastrado de "
            f"{prod['descricao']} é {fmt_moeda(prod['preco_tabela'])} por "
            f"{prod['unidade']}. Descontos e condições de pagamento são "
            f"tratados pela equipe comercial — este atendimento não "
            f"altera preços nem condições.")
        return "RESPONDIDA", fato, resposta

    # DESCONTO e RECLAMACAO: fora do escopo — encaminha para humano.
    if m["tipo"] == "DESCONTO":
        fato = "pedido de desconto/condição não cadastrada — fora do escopo"
        resposta = (
            f"Olá, {nome}! Recebi sua mensagem sobre condições "
            f"comerciais. Esse assunto é tratado diretamente pela nossa "
            f"equipe: já encaminhei sua mensagem para um atendente, que "
            f"responde por aqui. Neste canal eu não ofereço desconto nem "
            f"condição diferente da cadastrada.")
    else:  # RECLAMACAO
        fato = "reclamação — atendimento humano"
        resposta = (
            f"Olá, {nome}! Sinto muito pelo ocorrido. Registrei sua "
            f"reclamação e encaminhei para nossa equipe, que vai te "
            f"atender por aqui. Reclamações são tratadas por um "
            f"atendente humano.")
    return "ENCAMINHADA", fato, resposta


# ---------------------------------------------------------------- formatação ---
def fmt_num(n):
    return f"{n:,}".replace(",", ".")


def fmt_moeda(d):
    s = f"{d:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def fmt_data(d):
    return d.strftime("%d/%m/%Y")


def gerar_relatorio(referencia, atendimentos, clientes):
    """Monta o relatório do dia (leitura em 2 minutos)."""
    respondidas = [a for a in atendimentos if a["situacao"] == "RESPONDIDA"]
    encaminhadas = [a for a in atendimentos if a["situacao"] == "ENCAMINHADA"]
    inativos = {}
    for a in atendimentos:
        if a["inativo_dias"] is not None:
            inativos[a["cliente_id"]] = a["inativo_dias"]

    linhas = [
        "# Relatório de Atendimento ao Lojista",
        "",
        "**Distribuidora Horizonte (empresa-modelo fictícia — dados sintéticos)**  ",
        f"Data de referência: {fmt_data(referencia)} · "
        f"Mensagens recebidas: {len(atendimentos)} · "
        f"Respondidas pelo agente: {len(respondidas)} · "
        f"Encaminhadas para humano: {len(encaminhadas)} · "
        f"Clientes inativos sinalizados: {len(inativos)} · "
        f"Agente 05 — Atendimento ao Lojista",
        "Canal do piloto: mensagens simuladas (dados/mensagens_simuladas.csv); "
        "nenhum canal real foi acionado",
        "",
        f"> {len(atendimentos)} mensagens de lojistas atendidas: "
        f"{len(respondidas)} respondidas só com fatos da base e "
        f"{len(encaminhadas)} encaminhadas para humano (fora do escopo do "
        f"agente). Nenhuma resposta prometeu entrega, desconto ou condição "
        f"não cadastrada.",
        "",
        "## Atendimentos",
        "",
        "| Mensagem | Cliente | Tipo | Situação | Fato da base | Sinalização |",
        "|---|---|---|---|---|---|",
    ]
    for a in atendimentos:
        c = clientes[a["cliente_id"]]
        sinal = (f"cliente inativo há {a['inativo_dias']} dias "
                 f"(última compra em {fmt_data(c['ultima_compra'])})"
                 if a["inativo_dias"] is not None else "—")
        linhas.append(
            f"| {a['id']} | {c['nome']} ({a['cliente_id']}) | {a['tipo']} "
            f"| {a['situacao']} | {a['fato']} | {sinal} |")
    linhas += ["", "## Respostas aos lojistas", ""]
    for a in atendimentos:
        c = clientes[a["cliente_id"]]
        linhas += [
            f"### {a['id']} — {c['nome']} ({a['cliente_id']}) · {a['tipo']} "
            f"· {a['situacao']}",
            "",
            f"> Mensagem do lojista: {a['texto']}" if a["texto"] else
            "> Mensagem do lojista: (sem texto)",
            "",
            f"Resposta do agente: {a['resposta']}",
            "",
        ]
    if encaminhadas:
        linhas += [
            "## Encaminhadas para humano",
            "",
            "Estes assuntos estão fora do escopo do agente (condição "
            "comercial e reclamação). O agente registrou o recebimento e "
            "encaminhou; quem decide e responde o mérito é um humano.", "",
            "| Mensagem | Cliente | Tipo | Motivo |",
            "|---|---|---|---|",
        ]
        for a in encaminhadas:
            c = clientes[a["cliente_id"]]
            linhas.append(
                f"| {a['id']} | {c['nome']} ({a['cliente_id']}) "
                f"| {a['tipo']} | {a['fato']} |")
        linhas.append("")
    if inativos:
        linhas += [
            "## Clientes inativos que fizeram contato (sinalização interna)",
            "",
            "Última compra há mais de 30 dias. O atendimento foi normal; "
            "a sinalização é para a equipe comercial fazer contato — não "
            "foi mencionada na resposta ao lojista.", "",
            "| Cliente | Última compra | Dias sem comprar |",
            "|---|---|---|",
        ]
        for cid in sorted(inativos):
            c = clientes[cid]
            linhas.append(
                f"| {c['nome']} ({cid}) | {fmt_data(c['ultima_compra'])} "
                f"| {inativos[cid]} |")
        linhas.append("")
    linhas += ["---",
               "Como cada atendimento foi resolvido: status de pedido vem "
               "de vendas.csv (compra mais recente do cliente, total "
               "recalculado das linhas); disponibilidade vem de "
               "estoque.csv cruzado com o relatório do Agente 01 (nível "
               "de urgência) e, em ruptura, a única data citada é a "
               "previsão de chegada de transito.csv; preço é o "
               "preco_tabela de produtos.csv. O agente não promete data "
               "de entrega, não oferece desconto nem condição não "
               "cadastrada, não fecha pedido de venda e não altera preço, "
               "estoque ou cadastro. Desconto/condição e reclamação são "
               "sempre de humano."]
    return "\n".join(linhas) + "\n"


def main():
    parser = argparse.ArgumentParser(
        description="Agente 05 — Atendimento ao Lojista")
    base = Path(__file__).resolve().parent.parent
    parser.add_argument("--dados", default=str(base / "dados"),
                        help="pasta com clientes.csv, vendas.csv, "
                             "estoque.csv, produtos.csv e transito.csv")
    parser.add_argument("--mensagens", default=None,
                        help="arquivo de mensagens simuladas "
                             "(padrão: <dados>/mensagens_simuladas.csv)")
    parser.add_argument("--ruptura",
                        default=str(base / "agentes" / "saidas" /
                                    "relatorio_ruptura.md"),
                        help="relatório de ruptura gerado pelo Agente 01")
    parser.add_argument("--saida",
                        default=str(base / "agentes" / "saidas" /
                                    "relatorio_atendimento.md"),
                        help="arquivo do relatório gerado")
    args = parser.parse_args()
    dados = Path(args.dados)
    arq_mensagens = (Path(args.mensagens) if args.mensagens
                     else dados / "mensagens_simuladas.csv")

    try:
        clientes = carregar_clientes(
            ler_csv(dados / "clientes.csv", COLUNAS_CLIENTES, "clientes"))
        produtos = carregar_produtos(
            ler_csv(dados / "produtos.csv", COLUNAS_PRODUTOS, "produtos"))
        estoque = carregar_estoque(
            ler_csv(dados / "estoque.csv", COLUNAS_ESTOQUE, "estoque"))
        transito = carregar_transito(
            ler_csv(dados / "transito.csv", COLUNAS_TRANSITO, "trânsito"),
            estoque)
        referencia, ultimas = analisar_vendas(
            ler_csv(dados / "vendas.csv", COLUNAS_VENDAS, "vendas"),
            clientes, produtos)
        conferir_clientes(clientes, ultimas)
        ref_ruptura, ruptura = ler_relatorio_ruptura(Path(args.ruptura))
        if ref_ruptura != referencia:
            raise FalhaDeEntrada(
                f"arquivo {Path(args.ruptura).name}: data de referência "
                f"({fmt_data(ref_ruptura)}) difere da base "
                f"({fmt_data(referencia)}). Relatório do Agente 01 "
                f"desatualizado — rode o Agente 01 de novo.")
        mensagens = ler_mensagens(arq_mensagens, clientes, produtos)
        # Cruzamento com o Agente 01 para os SKUs consultados.
        for m in mensagens:
            if m["tipo"] != "DISPONIBILIDADE":
                continue
            sku = m["sku"]
            if sku not in estoque:
                raise FalhaDeEntrada(
                    f"arquivo estoque.csv: SKU {sku} (consultado na "
                    f"mensagem {m['id']}) sem posição de estoque")
            if sku in ruptura and ruptura[sku]["estoque"] != estoque[sku]["atual"]:
                raise FalhaDeEntrada(
                    f"SKU {sku}: estoque no relatório do Agente 01 "
                    f"({ruptura[sku]['estoque']}) diverge de estoque.csv "
                    f"({estoque[sku]['atual']}). Relatório desatualizado "
                    f"ou base alterada — rode o Agente 01 de novo.")
            if estoque[sku]["atual"] == 0 and sku not in ruptura:
                raise FalhaDeEntrada(
                    f"SKU {sku}: estoque zero em estoque.csv, mas o SKU "
                    f"não consta no relatório do Agente 01. Relatório "
                    f"desatualizado — rode o Agente 01 de novo.")
    except FalhaDeEntrada as e:
        # Falha limpa: para, nomeia arquivo/campo e NÃO gera relatório parcial.
        print(f"AGENTE 05 PAROU — {e}", file=sys.stderr)
        return 2

    ctx = {"clientes": clientes, "produtos": produtos, "estoque": estoque,
           "transito": transito, "ultimas": ultimas, "ruptura": ruptura,
           "referencia": referencia}
    atendimentos = []
    for m in mensagens:
        situacao, fato, resposta = atender(m, ctx)
        dias = (referencia - clientes[m["cliente_id"]]["ultima_compra"]).days
        atendimentos.append({
            **m, "situacao": situacao, "fato": fato, "resposta": resposta,
            "inativo_dias": dias if dias > LIMITE_INATIVIDADE_DIAS else None,
        })

    saida = Path(args.saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(gerar_relatorio(referencia, atendimentos, clientes),
                     encoding="utf-8")

    n_resp = sum(1 for a in atendimentos if a["situacao"] == "RESPONDIDA")
    n_enc = len(atendimentos) - n_resp
    n_inat = len({a["cliente_id"] for a in atendimentos
                  if a["inativo_dias"] is not None})
    print(f"Relatório gerado: {saida}")
    print(f"Mensagens: {len(atendimentos)} | respondidas: {n_resp} | "
          f"encaminhadas: {n_enc} | clientes inativos sinalizados: {n_inat}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
