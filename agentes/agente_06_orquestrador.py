#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Agente 06 — Gerente Orquestrador (Projeto Piloto Distribuidora, B2A).

Missão: rodar a cadeia do dia na ordem certa — Agente 01 (Ruptura) →
Agente 02 (Reposição) → Agente 03 (Cotação) → Agente 04 (Pedidos) —,
conferir se cada etapa terminou bem e gerou sua saída íntegra, e
consolidar os quatro relatórios num resumo executivo único do dia.
O orquestrador NÃO acrescenta fato novo: cada número do consolidado é
extraído de um dos quatro relatórios, no formato exato em que eles o
publicam. Se o formato mudar ou um número não for encontrado, ele para
em vez de adivinhar.

Entradas: as saídas dos Agentes 01–04 em agentes/saidas/
(relatorio_ruptura.md, relatorio_reposicao.md, relatorio_cotacao.md,
relatorio_pedidos.md), geradas por ele mesmo nesta ordem ao rodar cada
agente como subprocesso, com a mesma pasta de dados para todos.

CONFERÊNCIA DE CADA ETAPA (antes de seguir para a próxima):
  - o subprocesso terminou com código 0;
  - o arquivo de saída existe, não está vazio e tem o título esperado
    daquele relatório.
Se qualquer etapa falhar, o orquestrador PARA, nomeia a etapa e o erro
que ela reportou, e NÃO gera consolidado — um consolidado parcial
parecendo completo é pior do que consolidado nenhum.

CONFERÊNCIA DO CONSOLIDADO (antes de escrever):
  - os quatro relatórios têm a MESMA data de referência; divergência =
    parar (relatórios de dias diferentes não se consolidam);
  - cada número extraído veio de um padrão estrito do relatório-fonte;
    padrão não encontrado = parar, nomeando o relatório.

O agente NÃO faz: não recalcula nada da base (quem calcula são os
Agentes 01–04), não corrige relatório, não aprova pedido, não contata
fornecedor nem lojista, não roda o Agente 05 (atendimento tem cadência
própria, a cada mensagem, não a do fechamento do dia).

Saída: agentes/saidas/relatorio_consolidado.md (resumo do dia).

Uso:
  python3 agentes/agente_06_orquestrador.py [--dados PASTA]
                     [--saidas PASTA] [--saida ARQUIVO]

Somente biblioteca padrão do Python 3.
"""

import argparse
import re
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

# A cadeia do dia: (número, nome, script, relatório, título esperado).
ETAPAS = [
    ("01", "Ruptura e Estoque Mínimo", "agente_01_ruptura.py",
     "relatorio_ruptura.md", "# Relatório de Ruptura e Estoque Mínimo"),
    ("02", "Previsão e Reposição", "agente_02_reposicao.py",
     "relatorio_reposicao.md", "# Relatório de Previsão e Reposição"),
    ("03", "Cotação", "agente_03_cotacao.py",
     "relatorio_cotacao.md", "# Relatório de Cotação"),
    ("04", "Pedidos de Compra", "agente_04_pedidos.py",
     "relatorio_pedidos.md", "# Relatório de Pedidos de Compra"),
]
NIVEIS = ["CRÍTICA", "ALTA", "MÉDIA", "BAIXA"]


class FalhaDeEntrada(Exception):
    """Erro na cadeia ou nos relatórios: para, sem consolidado parcial."""


# ------------------------------------------------------------- execução ---
def rodar_etapa(numero, nome, script, relatorio, titulo, base, dados,
                saidas):
    """Roda um agente da cadeia e confere a saída que ele gerou."""
    caminho_script = base / "agentes" / script
    caminho_saida = saidas / relatorio
    comando = [sys.executable, str(caminho_script),
               "--dados", str(dados), "--saida", str(caminho_saida)]
    if numero == "03":
        comando += ["--reposicao", str(saidas / "relatorio_reposicao.md")]
    if numero == "04":
        comando += ["--cotacao", str(saidas / "relatorio_cotacao.md")]
    proc = subprocess.run(comando, capture_output=True, text=True)
    if proc.returncode != 0:
        detalhe = proc.stderr.strip().splitlines()
        motivo = detalhe[0] if detalhe else \
            f"código de saída {proc.returncode}, sem mensagem de erro"
        raise FalhaDeEntrada(
            f"Agente {numero} ({nome}) falhou e a cadeia parou nele. "
            f"Erro reportado por ele: {motivo}")
    if not caminho_saida.exists() or \
            not caminho_saida.read_text(encoding="utf-8").strip():
        raise FalhaDeEntrada(
            f"Agente {numero} ({nome}) terminou sem gerar a saída "
            f"esperada: {caminho_saida}")
    texto = caminho_saida.read_text(encoding="utf-8")
    if titulo not in texto:
        raise FalhaDeEntrada(
            f"saída do Agente {numero} ({nome}) não tem o título esperado "
            f"({titulo!r}): {caminho_saida}")
    return texto


# -------------------------------------------------------------- extração ---
def buscar(padrao, texto, relatorio, campo):
    """Regex estrita: não achou = falha nomeando relatório e campo."""
    m = re.search(padrao, texto)
    if not m:
        raise FalhaDeEntrada(
            f"arquivo {relatorio}: não encontrei '{campo}' no formato "
            f"esperado. Relatório em formato inesperado — o orquestrador "
            f"para em vez de adivinhar o número.")
    return m


def moeda(txt):
    """'R$ 1.234,56' -> Decimal('1234.56')."""
    return Decimal(txt.replace("R$", "").strip().strip("*").strip()
                   .replace(".", "").replace(",", "."))


def fmt_moeda(d):
    s = f"{d:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def referencia_de(texto, relatorio):
    m = buscar(r"Data de referência: (\d{2}/\d{2}/\d{4})", texto,
               relatorio, "Data de referência")
    return m.group(1)


def secao(texto, titulo, relatorio):
    """Trecho entre '## titulo' e o próximo '## ' (ou o fim do texto)."""
    if f"## {titulo}" not in texto:
        raise FalhaDeEntrada(
            f"arquivo {relatorio}: seção '{titulo}' não encontrada")
    resto = texto.split(f"## {titulo}", 1)[1]
    fim = resto.find("\n## ", 1)
    return resto if fim == -1 else resto[:fim]


def celulas(l):
    return [c.strip() for c in l.strip().strip("|").split("|")]


def extrair_ruptura(texto):
    """Agente 01: monitorados, rupturas, críticos e contagem por nível."""
    rel = "relatorio_ruptura.md"
    monitorados = int(buscar(r"Itens monitorados: (\d+)", texto, rel,
                             "Itens monitorados").group(1))
    m = buscar(r"Hoje (\d+) itens em ruptura, (\d+) itens em nível "
               r"crítico", texto, rel, "resumo de rupturas do dia")
    niveis = {}
    trecho = secao(texto, "Resumo por urgência", rel)
    for l in trecho.splitlines():
        if l.startswith("|"):
            c = celulas(l)
            if len(c) == 2 and c[0] in NIVEIS + ["Revisar mínimo (parados)",
                                                 "Sem mínimo definido"]:
                niveis[c[0]] = int(c[1])
    faltando = [n for n in NIVEIS if n not in niveis]
    if faltando:
        raise FalhaDeEntrada(
            f"arquivo {rel}: resumo por urgência sem a(s) linha(s): "
            f"{', '.join(faltando)}")
    criticos = []
    trecho = secao(texto, "CRÍTICA", rel)
    for l in trecho.splitlines():
        if l.startswith("|") and "SKU" not in l and "---" not in l:
            criticos.append(celulas(l)[0])
    if len(criticos) != niveis["CRÍTICA"]:
        raise FalhaDeEntrada(
            f"arquivo {rel}: a seção CRÍTICA lista {len(criticos)} SKUs, "
            f"mas o resumo por urgência diz {niveis['CRÍTICA']}. "
            f"Relatório inconsistente — o orquestrador para.")
    return {"monitorados": monitorados, "rupturas": int(m.group(1)),
            "criticos_qtd": int(m.group(2)), "niveis": niveis,
            "criticos": criticos}


def extrair_reposicao(texto):
    """Agente 02: alertas considerados, sugestões e 'pedir já'."""
    rel = "relatorio_reposicao.md"
    alertas = int(buscar(r"Alertas do Agente 01 considerados: (\d+)",
                         texto, rel, "Alertas do Agente 01").group(1))
    m = buscar(r"> (\d+) sugestões de compra a partir dos alertas do "
               r"Agente 01; (\d+) com data limite já vencida",
               texto, rel, "resumo das sugestões")
    return {"alertas": alertas, "sugestoes": int(m.group(1)),
            "pedir_ja": int(m.group(2))}


def extrair_cotacao(texto):
    """Agente 03: itens cotados, total recomendado e concorrência."""
    rel = "relatorio_cotacao.md"
    m = buscar(r"> (\d+) itens cotados a partir das sugestões do "
               r"Agente 02; custo total recomendado (R\$ [\d.,]+)\. "
               r"(\d+) com mais de uma cotação, (\d+) só com o "
               r"fornecedor usual", texto, rel, "resumo da cotação")
    return {"itens": int(m.group(1)), "total": moeda(m.group(2)),
            "com_concorrente": int(m.group(3)),
            "so_usual": int(m.group(4))}


def extrair_pedidos(texto):
    """Agente 04: aprovados, recusados, pedidos e total geral."""
    rel = "relatorio_pedidos.md"
    m = buscar(r"Itens aprovados: (\d+) · Itens recusados: (\d+) · "
               r"Pedidos gerados: (\d+)", texto, rel,
               "resumo dos pedidos")
    total = moeda(buscar(r"total geral (R\$ [\d.,]+)", texto, rel,
                         "total geral").group(1))
    pedidos = []
    trecho = secao(texto, "Resumo dos pedidos", rel)
    for l in trecho.splitlines():
        if l.startswith("| PC-"):
            c = celulas(l)
            if len(c) != 4:
                raise FalhaDeEntrada(
                    f"arquivo {rel}: linha de pedido com número de "
                    f"colunas inesperado: {l!r}")
            pedidos.append({"numero": c[0], "fornecedor": c[1],
                            "itens": int(c[2].strip("*")),
                            "total": moeda(c[3])})
    if len(pedidos) != int(m.group(3)):
        raise FalhaDeEntrada(
            f"arquivo {rel}: o resumo lista {len(pedidos)} pedidos, mas "
            f"o cabeçalho diz {m.group(3)}. Relatório inconsistente.")
    soma = sum((p["total"] for p in pedidos), Decimal("0"))
    if soma != total:
        raise FalhaDeEntrada(
            f"arquivo {rel}: a soma dos pedidos ({fmt_moeda(soma)}) "
            f"difere do total geral publicado ({fmt_moeda(total)}). "
            f"Relatório inconsistente — o orquestrador para.")
    recusados = []
    if "## Itens recusados pelo humano" in texto:
        trecho = secao(texto, "Itens recusados pelo humano "
                              "(fora dos pedidos)", rel)
        for l in trecho.splitlines():
            if l.startswith("|") and "SKU" not in l and "---" not in l:
                recusados.append(celulas(l)[0])
    if len(recusados) != int(m.group(2)):
        raise FalhaDeEntrada(
            f"arquivo {rel}: a seção de recusados lista "
            f"{len(recusados)} SKUs, mas o cabeçalho diz {m.group(2)}. "
            f"Relatório inconsistente.")
    return {"aprovados": int(m.group(1)), "recusados": int(m.group(2)),
            "pedidos_qtd": int(m.group(3)), "total": total,
            "pedidos": pedidos, "recusados_skus": recusados}


# ------------------------------------------------------------- relatório ---
def gerar_consolidado(referencia, r01, r02, r03, r04):
    """Monta o resumo executivo do dia — só com números extraídos."""
    frase = (
        f"Dia {referencia}: dos {r01['monitorados']} itens monitorados, "
        f"{r01['rupturas']} em ruptura ({r01['criticos_qtd']} em nível "
        f"crítico). O Agente 02 sugeriu compra para os "
        f"{r02['sugestoes']} alertas ({r02['pedir_ja']} para pedir já); "
        f"a cotação do Agente 03 somou {fmt_moeda(r03['total'])}; com a "
        f"aprovação humana registrada, o Agente 04 gerou "
        f"{r04['pedidos_qtd']} pedidos-rascunho totalizando "
        f"{fmt_moeda(r04['total'])} — aguardando aprovação de envio. "
        f"{r04['recusados']} item(ns) recusado(s) pelo humano ficaram "
        f"fora dos pedidos.")
    linhas = [
        "# Relatório Consolidado do Dia",
        "",
        "**Distribuidora Horizonte (empresa-modelo fictícia — dados sintéticos)**  ",
        f"Data de referência: {referencia} · "
        f"Cadeia executada: Agente 01 ✔ → Agente 02 ✔ → Agente 03 ✔ → "
        f"Agente 04 ✔ · Agente 06 — Gerente Orquestrador",
        "",
        f"> {frase}",
        "",
        "## A operação do dia",
        "",
        "| Etapa | Agente | Resultado |",
        "|---|---|---|",
        f"| 01 | Ruptura e Estoque Mínimo | {r01['monitorados']} itens "
        f"monitorados; {r01['rupturas']} em ruptura "
        f"({r01['criticos_qtd']} em nível crítico) |",
        f"| 02 | Previsão e Reposição | {r02['sugestoes']} sugestões de "
        f"compra a partir de {r02['alertas']} alertas; "
        f"{r02['pedir_ja']} com data limite vencida (pedir já) |",
        f"| 03 | Cotação | {r03['itens']} itens cotados; custo total "
        f"recomendado {fmt_moeda(r03['total'])}; "
        f"{r03['com_concorrente']} com mais de uma cotação, "
        f"{r03['so_usual']} só com o fornecedor usual |",
        f"| 04 | Pedidos de Compra | {r04['pedidos_qtd']} "
        f"pedidos-rascunho de {r04['aprovados']} itens aprovados; "
        f"total geral {fmt_moeda(r04['total'])}; "
        f"{r04['recusados']} item(ns) recusado(s) |",
        "",
        "## Níveis de urgência (Agente 01)",
        "",
        "| Urgência | Itens |",
        "|---|---|",
    ]
    for rotulo in NIVEIS + ["Revisar mínimo (parados)",
                            "Sem mínimo definido"]:
        if rotulo in r01["niveis"]:
            linhas.append(f"| {rotulo} | {r01['niveis'][rotulo]} |")
    linhas += [
        "",
        "## Alertas do dia",
        "",
        f"- **Itens em nível CRÍTICA** (Agente 01): "
        f"{', '.join(r01['criticos'])}.",
        f"- **Pedir já** (Agente 02): {r02['pedir_ja']} sugestões com "
        f"data limite já vencida na data de referência.",
    ]
    if r04["recusados_skus"]:
        linhas.append(
            f"- **Recusado(s) na aprovação humana** (Agente 04): "
            f"{', '.join(r04['recusados_skus'])} — fora de todos os "
            f"pedidos.")
    if r03["com_concorrente"] == 0:
        linhas.append(
            "- **Cotação sem concorrência** (Agente 03): nenhum item "
            "teve mais de uma cotação; todos foram cotados só com o "
            "fornecedor usual (a base não tem cotacoes.csv).")
    linhas += [
        "",
        "## Pedidos aguardando aprovação de envio (rascunhos do Agente 04)",
        "",
        "Pedidos-rascunho gerados a partir da cotação aprovada pelo "
        "humano. Não foram enviados a nenhum fornecedor: aguardam a "
        "aprovação de envio.", "",
        "| Pedido | Fornecedor | Itens | Total do pedido |",
        "|---|---|---|---|",
    ]
    for p in r04["pedidos"]:
        linhas.append(
            f"| {p['numero']} | {p['fornecedor']} | {p['itens']} "
            f"| {fmt_moeda(p['total'])} |")
    linhas += [
        f"| **Total geral** | — | **{r04['aprovados']}** "
        f"| **{fmt_moeda(r04['total'])}** |",
        "",
        "---",
        "Como este consolidado foi montado: o Agente 06 rodou os "
        "Agentes 01–04 nesta ordem, conferiu a saída de cada um e "
        "extraiu os números acima dos quatro relatórios — não recalculou "
        "nada da base nem acrescentou fato novo. Se uma etapa falha ou "
        "um relatório sai do formato esperado, o orquestrador para, "
        "nomeia a etapa/relatório e não gera consolidado parcial. Os "
        "pedidos são rascunhos: nada foi enviado a fornecedor, pago ou "
        "baixado de estoque.",
    ]
    return "\n".join(linhas) + "\n"


def main():
    parser = argparse.ArgumentParser(
        description="Agente 06 — Gerente Orquestrador")
    base = Path(__file__).resolve().parent.parent
    parser.add_argument("--dados", default=str(base / "dados"),
                        help="pasta com os CSVs de entrada (repassada a "
                             "todos os agentes da cadeia)")
    parser.add_argument("--saidas",
                        default=str(base / "agentes" / "saidas"),
                        help="pasta dos relatórios dos Agentes 01–04")
    parser.add_argument("--saida", default=None,
                        help="arquivo do consolidado (padrão: "
                             "<saidas>/relatorio_consolidado.md)")
    args = parser.parse_args()
    dados = Path(args.dados)
    saidas = Path(args.saidas)
    saida = Path(args.saida) if args.saida else \
        saidas / "relatorio_consolidado.md"
    saidas.mkdir(parents=True, exist_ok=True)

    try:
        textos = {}
        for numero, nome, script, relatorio, titulo in ETAPAS:
            textos[numero] = rodar_etapa(numero, nome, script, relatorio,
                                         titulo, base, dados, saidas)
            print(f"Agente {numero} ({nome}): OK — {relatorio}")
        referencias = {n: referencia_de(textos[n], ETAPAS[int(n) - 1][3])
                       for n in textos}
        if len(set(referencias.values())) != 1:
            raise FalhaDeEntrada(
                f"datas de referência divergentes entre os relatórios: "
                f"{referencias}. Relatórios de dias diferentes não se "
                f"consolidam — o orquestrador para.")
        referencia = next(iter(referencias.values()))
        r01 = extrair_ruptura(textos["01"])
        r02 = extrair_reposicao(textos["02"])
        r03 = extrair_cotacao(textos["03"])
        r04 = extrair_pedidos(textos["04"])
    except FalhaDeEntrada as e:
        # Falha limpa: para, nomeia a etapa/relatório e NÃO gera
        # consolidado parcial (nem atualiza um consolidado anterior).
        print(f"ORQUESTRADOR PAROU — {e}", file=sys.stderr)
        return 2

    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(gerar_consolidado(referencia, r01, r02, r03, r04),
                     encoding="utf-8")
    print(f"Relatório consolidado gerado: {saida}")
    print(f"Cadeia completa: 01 ✔ 02 ✔ 03 ✔ 04 ✔ | referência "
          f"{referencia} | rupturas {r01['rupturas']} | pedidos "
          f"{r04['pedidos_qtd']} | total geral {fmt_moeda(r04['total'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
