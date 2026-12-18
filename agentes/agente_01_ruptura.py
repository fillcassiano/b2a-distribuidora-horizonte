#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Agente 01 — Ruptura e Estoque Mínimo (Projeto Piloto Distribuidora, B2A).

Missão (ficha do blueprint): nenhum item de giro fica zerado ou abaixo do
mínimo no CD sem aviso classificado por urgência, no mesmo dia.

Entradas (CSV, pasta dados/ por padrão):
  - estoque.csv   sku, descricao, familia, estoque_atual, estoque_minimo, giro, unidade
  - vendas.csv    data, sku, cliente_id, quantidade, preco_unitario
                  (usado para cobertura = dias de venda restantes e para a
                  regra do item parado; a data de referência é a maior data
                  presente em vendas.csv)
  - transito.csv  pedido_ref, sku, fornecedor_id, quantidade, data_prevista

Regras de urgência, aplicadas nesta ordem (ficha do blueprint):
  1) Estoque = 0 e giro alto ou médio  -> CRÍTICA
  2) Estoque = 0 e giro baixo          -> MÉDIA
  3) Estoque abaixo do mínimo          -> nível pela cobertura (dias de venda
     restantes, calculados da média diária dos últimos 30 dias de vendas):
     cobertura < 3 dias -> ALTA | 3 a 7 dias -> MÉDIA | acima de 7 -> BAIXA
     (limiares operacionais adotados no piloto; a ficha manda classificar
     "pela cobertura" sem fixar os cortes)
  4) Pedido em trânsito que cobre o mínimo (estoque + trânsito >= mínimo):
     rebaixa UM nível e anota "em trânsito". No nível mais baixo (BAIXA),
     mantém o nível e apenas anota.
  5) Sem movimentação há 60 dias ou mais (e zerado ou abaixo do mínimo):
     NÃO alerta ruptura — vai para a lista "revisar mínimo".

O agente NÃO faz: não sugere quantidade de compra (isso é do Agente 02),
não contata fornecedor, não altera estoque. Item sem estoque mínimo
cadastrado não gera alerta: vai para a lista "sem mínimo definido".

Exceções (falha limpa): arquivo faltando, coluna obrigatória ausente ou
renomeada, valor inválido ou estoque negativo -> o agente PARA, diz qual
arquivo e qual campo falhou, não gera relatório parcial e sai com código 2.

Saída: agentes/saidas/relatorio_ruptura.md (relatório único do dia).

Uso:
  python3 agentes/agente_01_ruptura.py [--dados PASTA] [--saida ARQUIVO]

Somente biblioteca padrão do Python 3.
"""

import argparse
import csv
import sys
from datetime import date, timedelta
from pathlib import Path

# Níveis de urgência, do mais grave ao mais leve (a regra 4 rebaixa um nível).
NIVEIS = ["CRÍTICA", "ALTA", "MÉDIA", "BAIXA"]

COLUNAS_ESTOQUE = ["sku", "descricao", "familia", "estoque_atual",
                   "estoque_minimo", "giro", "unidade"]
COLUNAS_VENDAS = ["data", "sku", "cliente_id", "quantidade", "preco_unitario"]
COLUNAS_TRANSITO = ["pedido_ref", "sku", "fornecedor_id", "quantidade",
                    "data_prevista"]

JANELA_COBERTURA_DIAS = 30   # média diária calculada sobre os últimos 30 dias
DIAS_PARADO = 60             # regra 5: sem movimentação há 60 dias ou mais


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


def carregar_estoque(linhas):
    """Valida e indexa o estoque por SKU. Retorna (itens, sem_minimo)."""
    itens, sem_minimo = {}, []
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
        if item["minimo"] is None:
            sem_minimo.append(item)
    return itens, sem_minimo


def analisar_vendas(linhas, itens):
    """Calcula, por SKU: total vendido nos últimos 30 dias e última data de venda.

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
    corte = referencia - timedelta(days=JANELA_COBERTURA_DIAS - 1)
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


def classificar(item, media_diaria, dias_sem_venda, qtd_transito):
    """Aplica as regras 1–5 da ficha, nesta ordem.

    Retorna (nivel, cobertura_dias, em_transito_cobre) ou ("REVISAR", ...)
    para a regra 5, ou (None, ...) quando não há alerta.
    """
    estoque, minimo = item["estoque"], item["minimo"]
    cobertura = (estoque / media_diaria) if media_diaria > 0 else None

    zerado = estoque == 0
    abaixo = minimo is not None and estoque < minimo

    # Regra 5 — parado há 60+ dias: não alerta ruptura, marca "revisar mínimo".
    if dias_sem_venda >= DIAS_PARADO and (zerado or abaixo):
        return "REVISAR", cobertura, False
    if not zerado and not abaixo:
        return None, cobertura, False

    # Regras 1 e 2 — item zerado.
    if zerado:
        nivel = "CRÍTICA" if item["giro"] in ("alto", "medio") else "MÉDIA"
    # Regra 3 — abaixo do mínimo: nível pela cobertura.
    elif cobertura is None:
        nivel = "BAIXA"  # sem venda nos últimos 30 dias: cobertura não calculável
    elif cobertura < 3:
        nivel = "ALTA"
    elif cobertura <= 7:
        nivel = "MÉDIA"
    else:
        nivel = "BAIXA"

    # Regra 4 — trânsito que cobre o mínimo rebaixa um nível.
    cobre = qtd_transito > 0 and (estoque + qtd_transito) >= minimo
    if cobre:
        i = NIVEIS.index(nivel)
        nivel = NIVEIS[min(i + 1, len(NIVEIS) - 1)]
    return nivel, cobertura, cobre


def fmt_num(n):
    return f"{n:,}".replace(",", ".")


def gerar_relatorio(referencia, alertas, revisar, sem_minimo, total_itens):
    """Monta o relatório do dia no formato da ficha (leitura em 2 minutos)."""
    por_nivel = {n: [a for a in alertas if a["nivel"] == n] for n in NIVEIS}
    rupturas = [a for a in alertas if a["estoque"] == 0]
    criticos = por_nivel["CRÍTICA"]
    def itens(n):
        return "1 item" if n == 1 else f"{n} itens"
    if criticos:
        frase = (f"Hoje {itens(len(rupturas))} em ruptura, "
                 f"{itens(len(criticos))} em nível crítico exigindo ação "
                 f"imediata: " + ", ".join(a["sku"] for a in criticos) + ".")
    elif rupturas:
        frase = (f"Hoje {itens(len(rupturas))} em ruptura, nenhum em "
                 f"nível crítico.")
    else:
        frase = "Hoje nenhum item está em ruptura; seguem os itens abaixo do mínimo."

    linhas = [
        "# Relatório de Ruptura e Estoque Mínimo",
        "",
        f"**Distribuidora Horizonte (empresa-modelo fictícia — dados sintéticos)**  ",
        f"Data de referência: {referencia.strftime('%d/%m/%Y')} · "
        f"Itens monitorados: {total_itens} · Agente 01 — Ruptura e Estoque Mínimo",
        "",
        f"> {frase}",
        "",
        "## Resumo por urgência",
        "",
        "| Urgência | Itens |",
        "|---|---|",
    ]
    for n in NIVEIS:
        linhas.append(f"| {n} | {len(por_nivel[n])} |")
    linhas += [f"| Revisar mínimo (parados) | {len(revisar)} |",
               f"| Sem mínimo definido | {len(sem_minimo)} |", ""]

    for n in NIVEIS:
        grupo = por_nivel[n]
        if not grupo:
            continue
        linhas += [f"## {n}", "",
                   "| SKU | Descrição | Estoque | Mínimo | Cobertura | Em trânsito |",
                   "|---|---|---|---|---|---|"]
        for a in grupo:
            cob = "—" if a["cobertura"] is None else f"{a['cobertura']:.1f} dias"
            linhas.append(
                f"| {a['sku']} | {a['descricao']} | {a['estoque']} | {a['minimo']} "
                f"| {cob} | {'sim — cobre o mínimo' if a['transito_cobre'] else ('sim' if a['transito'] > 0 else 'não')} |")
        linhas.append("")

    if revisar:
        linhas += ["## Revisar mínimo — itens parados (sem urgência)", "",
                   "Sem movimentação há 60 dias ou mais: não é alerta de ruptura; "
                   "o mínimo cadastrado precisa ser revisto.", "",
                   "| SKU | Descrição | Estoque | Mínimo | Última venda |",
                   "|---|---|---|---|---|"]
        for a in revisar:
            linhas.append(f"| {a['sku']} | {a['descricao']} | {a['estoque']} | "
                          f"{a['minimo']} | {a['ultima_venda']} |")
        linhas.append("")

    if sem_minimo:
        linhas += ["## Sem mínimo definido — sem alerta de ruptura", "",
                   "Itens sem estoque mínimo cadastrado: cadastrar o mínimo para "
                   "entrarem no monitoramento.", "",
                   "| SKU | Descrição | Estoque | Giro |",
                   "|---|---|---|---|"]
        for it in sem_minimo:
            linhas.append(f"| {it['sku']} | {it['descricao']} | {it['estoque']} "
                          f"| {it['giro']} |")
        linhas.append("")

    linhas += ["---",
               "Relatório gerado pelo Agente 01 a partir de estoque.csv, "
               "vendas.csv e transito.csv. Cobertura = estoque ÷ média diária "
               "de vendas dos últimos 30 dias. O agente não sugere quantidade "
               "de compra (Agente 02) nem contata fornecedores."]
    return "\n".join(linhas) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Agente 01 — Ruptura e Estoque Mínimo")
    base = Path(__file__).resolve().parent.parent
    parser.add_argument("--dados", default=str(base / "dados"),
                        help="pasta com estoque.csv, vendas.csv e transito.csv")
    parser.add_argument("--saida", default=str(base / "agentes" / "saidas" / "relatorio_ruptura.md"),
                        help="arquivo do relatório gerado")
    args = parser.parse_args()
    dados = Path(args.dados)

    try:
        itens, sem_minimo = carregar_estoque(
            ler_csv(dados / "estoque.csv", COLUNAS_ESTOQUE, "estoque"))
        referencia, vendas_30d, ultima_venda = analisar_vendas(
            ler_csv(dados / "vendas.csv", COLUNAS_VENDAS, "vendas"), itens)
        transito = carregar_transito(
            ler_csv(dados / "transito.csv", COLUNAS_TRANSITO, "trânsito"), itens)
    except FalhaDeEntrada as e:
        # Falha limpa: para, nomeia arquivo/campo e NÃO gera relatório parcial.
        print(f"AGENTE 01 PAROU — {e}", file=sys.stderr)
        return 2

    alertas, revisar = [], []
    for sku in sorted(itens):
        item = itens[sku]
        if item["minimo"] is None:
            continue  # sem mínimo definido: lista à parte, nunca alerta
        media_diaria = vendas_30d.get(sku, 0) / JANELA_COBERTURA_DIAS
        ultima = ultima_venda.get(sku)
        dias_sem_venda = (referencia - ultima).days if ultima else 10 ** 6
        nivel, cobertura, cobre = classificar(
            item, media_diaria, dias_sem_venda, transito.get(sku, 0))
        registro = {**item, "cobertura": cobertura, "transito": transito.get(sku, 0),
                    "transito_cobre": cobre,
                    "ultima_venda": ultima.strftime("%d/%m/%Y") if ultima else "sem venda no histórico"}
        if nivel == "REVISAR":
            revisar.append(registro)
        elif nivel:
            registro["nivel"] = nivel
            alertas.append(registro)

    # Ordenação determinística: nível, cobertura crescente (sem cobertura por
    # último), SKU. Mesma entrada -> mesma saída.
    def chave(a):
        return (NIVEIS.index(a["nivel"]),
                a["cobertura"] if a["cobertura"] is not None else float("inf"),
                a["sku"])
    alertas.sort(key=chave)
    revisar.sort(key=lambda a: a["sku"])
    sem_minimo.sort(key=lambda i: i["sku"])

    saida = Path(args.saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(
        gerar_relatorio(referencia, alertas, revisar, sem_minimo, len(itens)),
        encoding="utf-8")

    rupturas = [a for a in alertas if a["estoque"] == 0]
    print(f"Relatório gerado: {saida}")
    print(f"Itens monitorados: {len(itens)} | alertas: {len(alertas)} "
          f"(rupturas: {len(rupturas)}) | revisar mínimo: {len(revisar)} | "
          f"sem mínimo: {len(sem_minimo)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
