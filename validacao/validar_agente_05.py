#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Validador do Agente 05 — Atendimento ao Lojista (material do validador humano).

Este script NÃO é o agente e NÃO importa o código dele: recalcula tudo do
zero a partir das fontes (mensagens_simuladas.csv, clientes.csv,
vendas.csv, estoque.csv, produtos.csv, transito.csv e o relatório do
Agente 01) e confere o relatorio_atendimento.md:
  1) os totais do cabeçalho (mensagens, respondidas, encaminhadas,
     inativos sinalizados) batem com o recálculo;
  2) cada linha da tabela de atendimentos tem cliente, tipo e situação
     esperados (DESCONTO e RECLAMACAO são sempre ENCAMINHADA; os demais
     tipos são RESPONDIDA);
  3) o "fato da base" de cada linha é exatamente o recalculado:
     - STATUS_PEDIDO: data da compra mais recente do cliente em
       vendas.csv, nº de itens e total somado das linhas daquela data;
     - DISPONIBILIDADE: estoque de estoque.csv; em ruptura, o nível da
       seção do relatório do Agente 01 e a chegada de transito.csv
       (quantidade total e menor data prevista), ou a ausência dela;
     - PRECO: preco_tabela de produtos.csv;
     - encaminhadas: o motivo de fora de escopo do tipo;
  4) a sinalização de inatividade aparece exatamente nos clientes cuja
     ultima_compra está a mais de 30 dias da referência, com os dias
     certos, e a seção de inativos lista os mesmos clientes;
  5) as respostas citam os fatos recalculados (total, preço, quantidade,
     data de chegada) e, em ruptura sem trânsito, dizem que não há
     previsão cadastrada — nenhuma data inventada;
  6) a seção de encaminhadas lista exatamente as mensagens fora de
     escopo, e a fronteira está declarada no rodapé.

Uso: python3 validacao/validar_agente_05.py [--dados PASTA]
Sai com código 0 se tudo confere; 1 listando as divergências.
Somente biblioteca padrão do Python 3.
"""

import argparse
import csv
import re
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
falhas = []

TIPOS_ENCAMINHADOS = {"DESCONTO", "RECLAMACAO"}


def confere(condicao, mensagem):
    print(("✔ " if condicao else "✘ ") + mensagem)
    if not condicao:
        falhas.append(mensagem)


def ler(pasta, nome):
    with (pasta / nome).open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def moeda(d):
    s = f"{d:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def num(n):
    return f"{n:,}".replace(",", ".")


def data_br(d):
    return d.strftime("%d/%m/%Y")


def secao(texto, titulo):
    """Trecho entre '## titulo' e o próximo '## ' (ou o fim)."""
    ini = texto.index(f"## {titulo}")
    resto = texto[ini:]
    fim = resto.find("\n## ", 1)
    return resto if fim == -1 else resto[:fim]


def linhas_tabela(trecho):
    """Linhas de dados das tabelas markdown do trecho (sem cabeçalho)."""
    linhas = []
    for l in trecho.splitlines():
        if l.startswith("|") and not l.startswith("|---") \
                and "Mensagem" not in l and "Cliente" not in l:
            linhas.append([c.strip() for c in l.strip().strip("|").split("|")])
    return linhas


def main():
    parser = argparse.ArgumentParser(
        description="Validador do Agente 05 — Atendimento ao Lojista")
    parser.add_argument("--dados", default=str(BASE / "dados"),
                        help="pasta com os CSVs da base")
    parser.add_argument(
        "--relatorio",
        default=str(BASE / "agentes" / "saidas" / "relatorio_atendimento.md"),
        help="relatório gerado pelo Agente 05")
    parser.add_argument(
        "--ruptura",
        default=str(BASE / "agentes" / "saidas" / "relatorio_ruptura.md"),
        help="relatório gerado pelo Agente 01")
    args = parser.parse_args()
    dados = Path(args.dados)

    clientes = {c["cliente_id"]: c for c in ler(dados, "clientes.csv")}
    produtos = {p["sku"]: p for p in ler(dados, "produtos.csv")}
    estoque = {e["sku"]: e for e in ler(dados, "estoque.csv")}
    mensagens = ler(dados, "mensagens_simuladas.csv")
    vendas = ler(dados, "vendas.csv")
    transito_linhas = ler(dados, "transito.csv")

    referencia = max(datetime.strptime(v["data"], "%Y-%m-%d").date()
                     for v in vendas)
    # Compra mais recente por cliente, recalculada das linhas de vendas.
    ultimas = {}
    for cid in clientes:
        do_cliente = [v for v in vendas if v["cliente_id"] == cid]
        ultima = max(v["data"] for v in do_cliente)
        do_dia = [v for v in do_cliente if v["data"] == ultima]
        ultimas[cid] = {
            "data": datetime.strptime(ultima, "%Y-%m-%d").date(),
            "n_itens": len(do_dia),
            "total": sum(int(v["quantidade"]) * Decimal(v["preco_unitario"])
                         for v in do_dia),
        }
    # Trânsito por SKU: quantidade total e menor data prevista.
    transito = {}
    for t in transito_linhas:
        d = datetime.strptime(t["data_prevista"], "%Y-%m-%d").date()
        atual = transito.setdefault(
            t["sku"], {"quantidade": 0, "chegada": d})
        atual["quantidade"] += int(t["quantidade"])
        atual["chegada"] = min(atual["chegada"], d)
    # Nível do Agente 01 por SKU, das tabelas com coluna Estoque.
    texto_ruptura = Path(args.ruptura).read_text(encoding="utf-8")
    nivel_ag01 = {}
    secao_atual = ""
    linhas_r = texto_ruptura.splitlines()
    i = 0
    while i < len(linhas_r):
        l = linhas_r[i]
        if l.startswith("## "):
            secao_atual = l[3:].strip()
            i += 1
            continue
        if l.startswith("|") and "Estoque" in l:
            i += 2
            while i < len(linhas_r) and linhas_r[i].startswith("|"):
                sku = linhas_r[i].strip().strip("|").split("|")[0].strip()
                nivel_ag01[sku] = secao_atual
                i += 1
            continue
        i += 1

    def nivel_curto(secao_txt):
        for n in ("CRÍTICA", "ALTA", "MÉDIA", "BAIXA"):
            if secao_txt == n:
                return n
        if secao_txt.startswith("Revisar mínimo"):
            return "Revisar mínimo"
        if secao_txt.startswith("Sem mínimo"):
            return "Sem mínimo definido"
        return secao_txt

    def esperado(m):
        """(situacao, fato, sinalizacao) esperados para a mensagem."""
        cid, tipo, sku = m["cliente_id"], m["tipo"], m["sku"].strip()
        if tipo == "STATUS_PEDIDO":
            u = ultimas[cid]
            fato = (f"última compra em {data_br(u['data'])} · "
                    f"{u['n_itens']} "
                    f"{'item' if u['n_itens'] == 1 else 'itens'} · "
                    f"total {moeda(u['total'])}")
            sit = "RESPONDIDA"
        elif tipo == "DISPONIBILIDADE":
            atual = int(estoque[sku]["estoque_atual"])
            un = produtos[sku]["unidade"]
            if atual > 0:
                fato = f"estoque atual: {num(atual)} {un}"
            else:
                nivel = nivel_curto(nivel_ag01[sku])
                t = transito.get(sku)
                if t:
                    fato = (f"estoque 0 — ruptura (Ag. 01: {nivel}); "
                            f"chegada em trânsito: {num(t['quantidade'])} "
                            f"{un} em {data_br(t['chegada'])}")
                else:
                    fato = (f"estoque 0 — ruptura (Ag. 01: {nivel}); "
                            f"sem chegada em trânsito")
            sit = "RESPONDIDA"
        elif tipo == "PRECO":
            fato = f"preço de tabela: {moeda(Decimal(produtos[sku]['preco_tabela']))}"
            sit = "RESPONDIDA"
        elif tipo == "DESCONTO":
            fato = "pedido de desconto/condição não cadastrada — fora do escopo"
            sit = "ENCAMINHADA"
        else:  # RECLAMACAO
            fato = "reclamação — atendimento humano"
            sit = "ENCAMINHADA"
        dias = (referencia - ultimas[cid]["data"]).days
        sinal = (f"cliente inativo há {dias} dias (última compra em "
                 f"{data_br(ultimas[cid]['data'])})" if dias > 30 else "—")
        return sit, fato, sinal

    texto = Path(args.relatorio).read_text(encoding="utf-8")

    # 1) Totais do cabeçalho.
    esperados = [esperado(m) for m in mensagens]
    n_resp = sum(1 for s, _, _ in esperados if s == "RESPONDIDA")
    n_enc = len(esperados) - n_resp
    inativos_esperados = {}
    for m, (_, _, sinal) in zip(mensagens, esperados):
        if sinal != "—":
            dias = (referencia - ultimas[m["cliente_id"]]["data"]).days
            inativos_esperados[m["cliente_id"]] = dias
    cab = re.search(
        r"Mensagens recebidas: (\d+) · Respondidas pelo agente: (\d+) · "
        r"Encaminhadas para humano: (\d+) · Clientes inativos "
        r"sinalizados: (\d+)", texto)
    confere(cab is not None, "cabeçalho do relatório encontrado")
    if cab:
        obtidos = tuple(int(g) for g in cab.groups())
        confere(obtidos == (len(mensagens), n_resp, n_enc,
                            len(inativos_esperados)),
                f"totais do cabeçalho = {len(mensagens)} mensagens, "
                f"{n_resp} respondidas, {n_enc} encaminhadas, "
                f"{len(inativos_esperados)} inativos (obtido: {obtidos})")
    confere(f"Data de referência: {data_br(referencia)}" in texto,
            "data de referência do relatório = maior data de vendas.csv")

    # 2–4) Tabela de atendimentos, linha a linha.
    linhas = linhas_tabela(secao(texto, "Atendimentos"))
    confere(len(linhas) == len(mensagens),
            f"tabela de atendimentos tem {len(mensagens)} linhas "
            f"(obtido: {len(linhas)})")
    por_id = {m["mensagem_id"]: m for m in mensagens}
    for linha in linhas:
        mid = linha[0]
        m = por_id.get(mid)
        if m is None:
            confere(False, f"mensagem desconhecida na tabela: {mid}")
            continue
        sit, fato, sinal = esperado(m)
        nome_esp = f"{clientes[m['cliente_id']]['nome']} ({m['cliente_id']})"
        confere(linha[1] == nome_esp and linha[2] == m["tipo"],
                f"{mid}: cliente e tipo corretos ({linha[1]}, {linha[2]})")
        confere(linha[3] == sit, f"{mid}: situação = {sit} "
                                 f"(obtido: {linha[3]})")
        confere(linha[4] == fato, f"{mid}: fato da base confere")
        if linha[4] != fato:
            print(f"    esperado: {fato}\n    obtido:   {linha[4]}")
        confere(linha[5] == sinal, f"{mid}: sinalização de inatividade "
                                   f"confere")

    # 5) Respostas citam os fatos; ruptura sem trânsito não ganha data.
    respostas = secao(texto, "Respostas aos lojistas")
    for m in mensagens:
        mid, tipo, sku = m["mensagem_id"], m["tipo"], m["sku"].strip()
        trecho = respostas.split(f"### {mid} ", 1)
        if len(trecho) < 2:
            confere(False, f"{mid}: resposta não encontrada no relatório")
            continue
        resp = trecho[1].split("\n### ", 1)[0]
        if tipo == "STATUS_PEDIDO":
            u = ultimas[m["cliente_id"]]
            confere(data_br(u["data"]) in resp
                    and moeda(u["total"]) in resp,
                    f"{mid}: resposta cita data e total da última compra")
        elif tipo == "PRECO":
            preco = moeda(Decimal(produtos[sku]["preco_tabela"]))
            confere(preco in resp, f"{mid}: resposta cita o preço de "
                                   f"tabela ({preco})")
        elif tipo == "DISPONIBILIDADE":
            atual = int(estoque[sku]["estoque_atual"])
            if atual > 0:
                confere(f"{num(atual)} {produtos[sku]['unidade']}" in resp,
                        f"{mid}: resposta cita a quantidade em estoque")
            elif sku in transito:
                confere(data_br(transito[sku]["chegada"]) in resp
                        and "previsão de chegada" in resp,
                        f"{mid}: resposta cita a previsão de chegada do "
                        f"trânsito como previsão")
            else:
                confere("não há previsão de chegada cadastrada" in resp,
                        f"{mid}: resposta declara ausência de previsão "
                        f"(nenhuma data inventada)")
        else:
            confere("encaminh" in resp.lower(),
                    f"{mid}: resposta registra o encaminhamento para humano")

    # 6) Seções de encaminhadas e de inativos + fronteira.
    linhas_enc = linhas_tabela(secao(texto, "Encaminhadas para humano"))
    ids_enc = sorted(l[0] for l in linhas_enc)
    ids_enc_esp = sorted(m["mensagem_id"] for m in mensagens
                         if m["tipo"] in TIPOS_ENCAMINHADOS)
    confere(ids_enc == ids_enc_esp,
            f"seção de encaminhadas = {ids_enc_esp} (obtido: {ids_enc})")
    linhas_inat = linhas_tabela(
        secao(texto, "Clientes inativos que fizeram contato "
                     "(sinalização interna)"))
    inat_rel = {l[0].rsplit("(", 1)[1].rstrip(")"): int(l[2])
                for l in linhas_inat}
    confere(inat_rel == inativos_esperados,
            f"seção de inativos = {inativos_esperados} "
            f"(obtido: {inat_rel})")
    confere("não oferece desconto nem condição não cadastrada" in texto,
            "fronteira declarada no rodapé (sem desconto/condição)")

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
