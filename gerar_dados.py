#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Gerador do dataset sintético da Distribuidora Horizonte (empresa-modelo FICTÍCIA).

Tudo aqui é dado de teste, criado do zero, com seed fixa (42) para ser
reprodutível: rodar de novo gera exatamente os mesmos arquivos.

Saídas (pasta dados/):
  - produtos.csv               catálogo: 120 SKUs em 6 famílias
  - fornecedores.csv           12 fornecedores (2 cronicamente atrasados, plantados)
  - clientes.csv               40 lojistas (5 inativos há 30+ dias, plantados)
  - estoque.csv                posição atual por SKU (arquivo de entrada do Agente 01)
  - vendas.csv                 90 dias de vendas (data, sku, cliente, quantidade, preço)
  - transito.csv               pedidos de compra a caminho (2ª entrada do Agente 01)
  - contagem_fisica_simulada.csv  contagem "física" simulada (3 divergências plantadas;
                               material do futuro Agente de Recebimento e Inventário)
  - gabarito_validacao.md      lista EXATA de todos os erros plantados (o agente nunca lê)

Erros plantados (detalhe no gabarito):
  - 8 rupturas: estoque zero com giro ativo (1 delas com trânsito que cobre o mínimo)
  - itens abaixo do mínimo (regra 3 do Agente 01)
  - 2 itens parados há 60+ dias e abaixo do mínimo ("revisar mínimo", regra 5)
  - 3 itens sem estoque mínimo cadastrado (lista à parte, sem alerta de ruptura)
  - 2 fornecedores cronicamente atrasados
  - 5 clientes inativos
  - 2 itens com preço de tabela abaixo do custo
  - 3 itens com estoque divergente da contagem física simulada

Uso:  python3 gerar_dados.py
"""

import csv
import random
from datetime import date, timedelta
from pathlib import Path

SEED = 42
rng = random.Random(SEED)

PASTA_DADOS = Path(__file__).resolve().parent / "dados"

# Janela do histórico: 90 dias terminando em 17/12/2026 (véspera do plano do piloto).
DATA_FIM = date(2026, 12, 17)
DATA_INICIO = DATA_FIM - timedelta(days=89)
DIAS = [(DATA_INICIO + timedelta(days=i)) for i in range(90)]

# ---------------------------------------------------------------- catálogo ---
# 6 famílias x 20 itens. Nomes e marcas são inventados para o teste.
FAMILIAS = {
    "ALI": ("Alimentos Básicos", [
        "Arroz branco 5kg", "Arroz integral 1kg", "Feijão carioca 1kg",
        "Feijão preto 1kg", "Açúcar cristal 1kg", "Açúcar refinado 1kg",
        "Sal refinado 1kg", "Farinha de trigo 1kg", "Farinha de mandioca 1kg",
        "Macarrão espaguete 500g", "Macarrão parafuso 500g", "Óleo de soja 900ml",
        "Café torrado e moído 500g", "Leite em pó 400g", "Fubá de milho 1kg",
        "Aveia em flocos 500g", "Molho de tomate 340g", "Extrato de tomate 350g",
        "Milho verde em conserva 170g", "Sardinha em lata 125g",
    ]),
    "BEB": ("Bebidas", [
        "Refrigerante cola 2L", "Refrigerante guaraná 2L", "Refrigerante laranja 2L",
        "Água mineral sem gás 1,5L", "Água mineral sem gás 500ml", "Suco néctar 1L",
        "Refresco em pó 25g", "Cerveja pilsen lata 350ml", "Cerveja pilsen long neck 355ml",
        "Bebida energética 250ml", "Água de coco 1L", "Chá mate pronto 1L",
        "Isotônico 500ml", "Vinho tinto suave 750ml", "Cachaça 965ml",
        "Refrigerante cola lata 350ml", "Suco néctar 200ml", "Água com gás 500ml",
        "Vinho branco 750ml", "Espumante 660ml",
    ]),
    "HIG": ("Higiene Pessoal", [
        "Sabonete em barra 90g", "Shampoo 350ml", "Condicionador 350ml",
        "Creme dental 90g", "Escova dental macia", "Fio dental 50m",
        "Desodorante aerossol 150ml", "Desodorante roll-on 50ml",
        "Papel higiênico pacote 4 rolos", "Papel higiênico pacote 12 rolos",
        "Absorvente pacote 8un", "Fralda infantil pacote M",
        "Fralda geriátrica pacote G", "Álcool em gel 500ml",
        "Sabonete líquido 250ml", "Aparelho de barbear 2 lâminas",
        "Creme de barbear 65g", "Hidratante corporal 200ml",
        "Protetor solar FPS30 120ml", "Enxaguante bucal 250ml",
    ]),
    "LIM": ("Limpeza", [
        "Detergente líquido 500ml", "Sabão em pó 1kg", "Sabão líquido 2L",
        "Amaciante 2L", "Água sanitária 1L", "Desinfetante 1L",
        "Álcool líquido 70% 1L", "Esponja multiuso pacote 3un",
        "Limpador multiuso 500ml", "Sabão em barra pacote 5un",
        "Palha de aço pacote 8un", "Saco de lixo 30L pacote 20un",
        "Saco de lixo 100L pacote 10un", "Vassoura de piaçava",
        "Rodo de madeira 40cm", "Pano de chão alvejado", "Balde plástico 10L",
        "Desengordurante 500ml", "Limpa-vidros 500ml", "Inseticida aerossol 300ml",
    ]),
    "SNA": ("Snacks e Biscoitos", [
        "Biscoito recheado 130g", "Biscoito cream cracker 400g",
        "Biscoito maisena 400g", "Salgadinho de milho 100g", "Batata chips 120g",
        "Amendoim torrado 500g", "Chocolate em barra 90g", "Caixa de bombom 250g",
        "Bala sortida pacote 600g", "Goma de mascar display 100un",
        "Pipoca para micro-ondas 100g", "Torrada integral 160g",
        "Barra de cereal 25g", "Castanha de caju 200g", "Bolo pronto 300g",
        "Rosquinha de leite 300g", "Biscoito wafer 120g", "Cookies 150g",
        "Goiabada 300g", "Doce de leite 400g",
    ]),
    "UTI": ("Utilidades e Descartáveis", [
        "Copo descartável 200ml pacote 100un", "Prato descartável pacote 10un",
        "Garfo descartável pacote 50un", "Guardanapo de papel pacote 50un",
        "Papel toalha pacote 2 rolos", "Papel alumínio rolo 30m",
        "Filme de PVC rolo 15m", "Pilha alcalina AA pacote 4un",
        "Pilha alcalina AAA pacote 4un", "Lâmpada LED 9W",
        "Vela branca pacote 8un", "Caixa de fósforos grande",
        "Isqueiro grande", "Cola instantânea 20g", "Fita adesiva 45mm",
        "Bobina de saco plástico 500un", "Marmita de alumínio pacote 10un",
        "Palito dental caixa 200un", "Carvão vegetal 3kg", "Gelo em cubos 5kg",
    ]),
}

MARCAS = ["Serra Azul", "Vale Verde", "Boa Praça", "Monte Claro", "Rio Doce", "Três Irmãos"]
UNIDADES = ["un", "pct", "cx", "fd"]

# Faixa de custo (R$) por família, só para os números parecerem de distribuidora.
FAIXA_CUSTO = {
    "ALI": (3.0, 28.0), "BEB": (1.5, 45.0), "HIG": (2.0, 35.0),
    "LIM": (2.5, 22.0), "SNA": (1.8, 18.0), "UTI": (2.0, 25.0),
}

# Demanda base diária total (unidades/dia somando todos os clientes), por giro.
DEMANDA_BASE = {"alto": (18, 45), "medio": (6, 17), "baixo": (1, 5)}
# Dias de cobertura usados para montar o estoque mínimo de cada giro.
DIAS_MINIMO = {"alto": (5, 8), "medio": (7, 10), "baixo": (10, 14)}


def escrever_csv(nome, cabecalho, linhas):
    caminho = PASTA_DADOS / nome
    with caminho.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cabecalho)
        w.writerows(linhas)
    print(f"  {nome}: {len(linhas)} linhas")


def main():
    PASTA_DADOS.mkdir(parents=True, exist_ok=True)
    print("Gerando dataset sintético da Distribuidora Horizonte (seed 42)...")

    # ---------------------------------------------------------- fornecedores
    nomes_fornecedores = [
        "Indústria Serra Azul Alimentos", "Vale Verde Bebidas Ltda",
        "Monte Claro Higiene e Limpeza", "Rio Doce Distribuidora de Insumos",
        "Boa Praça Atacado de Secos", "Três Irmãos Alimentos",
        "Planalto Bebidas e Conservas", "Casa Grande Utilidades",
        "Sul Minas Laticínios e Derivados", "Oeste Papéis e Descartáveis",
        "Aurora Química Doméstica", "Cerrado Snacks e Doces",
    ]
    fornecedores = []
    for i, nome in enumerate(nomes_fornecedores, start=1):
        fornecedores.append({
            "id": f"F{i:02d}", "nome": nome,
            "prazo": rng.randint(3, 12),
            "condicao": rng.choice(["28 dias", "30 dias", "21/28 dias", "30/45 dias", "à vista"]),
            "pedido_minimo": rng.choice([500, 800, 1000, 1500, 2000]),
            "atraso_medio": round(rng.uniform(0.0, 1.5), 1),
            "pct_atraso": rng.randint(0, 15),
        })
    # PLANTADO: 2 fornecedores cronicamente atrasados (F04 e F09).
    fornecedores_atrasados = ["F04", "F09"]
    for f in fornecedores:
        if f["id"] in fornecedores_atrasados:
            f["atraso_medio"] = rng.choice([6.0, 8.0])
            f["pct_atraso"] = rng.choice([70, 80])

    # -------------------------------------------------------------- clientes
    nomes_clientes = [
        "Mercadinho Bom Preço", "Empório Central", "Mercearia do Bairro",
        "Mercado Família", "Empório São José", "Mercadinho Estrela",
        "Mercearia Três Poderes", "Mercado Novo Horizonte", "Empório da Praça",
        "Mercadinho União", "Mercearia Vitória", "Mercado Santa Rosa",
        "Empório do Vale", "Mercadinho Esperança", "Mercearia Progresso",
        "Mercado Boa Vista", "Empório Mineiro", "Mercadinho Paraíso",
        "Mercearia São Paulo", "Mercado Central do Sul", "Empório Primavera",
        "Mercadinho Alvorada", "Mercearia Santo Antônio", "Mercado Rio Claro",
        "Empório das Palmeiras", "Mercadinho Sol Nascente", "Mercearia União do Sul",
        "Mercado Bela Vista", "Empório Tradição", "Mercadinho Ouro Verde",
        "Mercearia Nova Era", "Mercado do Povo", "Empório Casa Grande",
        "Mercadinho Jardim", "Mercearia Alto da Serra", "Mercado Ponte Alta",
        "Empório Vila Rica", "Mercadinho Beira Rio", "Mercearia Campos",
        "Mercado Vista Alegre",
    ]
    bairros = ["Centro", "Jardim das Flores", "Vila Nova", "São Cristóvão",
               "Alto da Serra", "Boa Vista", "Santa Rosa", "Industrial"]
    clientes = []
    for i, nome in enumerate(nomes_clientes, start=1):
        clientes.append({
            "id": f"C{i:02d}", "nome": nome,
            "bairro": rng.choice(bairros),
            "perfil": rng.choice(["mercearia", "conveniência", "minimercado"]),
            "tabela": rng.choice(["A", "B", "C"]),
            "limite": rng.choice([3000, 5000, 8000, 12000, 20000]),
            "freq": rng.randint(2, 9),
            "peso": round(rng.uniform(0.5, 2.0), 2),
            "parou_dia": 89,  # último dia (índice) em que compra; inativos param antes
        })
    # PLANTADO: 5 clientes inativos — param de comprar entre os dias 40 e 55
    # (última compra 34 a 49 dias antes do fim do histórico).
    clientes_inativos = ["C07", "C15", "C23", "C31", "C38"]
    for c in clientes:
        if c["id"] in clientes_inativos:
            c["parou_dia"] = rng.randint(40, 55)

    # -------------------------------------------------------------- produtos
    produtos = []
    for prefixo, (familia, itens) in FAMILIAS.items():
        forn_familia = [f["id"] for f in fornecedores]
        for j, nome_item in enumerate(itens, start=1):
            giro = rng.choices(["alto", "medio", "baixo"], weights=[40, 35, 25])[0]
            custo_min, custo_max = FAIXA_CUSTO[prefixo]
            custo = round(rng.uniform(custo_min, custo_max), 2)
            preco = round(custo * rng.uniform(1.18, 1.45), 2)
            demanda = rng.randint(*DEMANDA_BASE[giro])
            minimo = max(1, round(demanda * rng.randint(*DIAS_MINIMO[giro])))
            descricao = nome_item
            if rng.random() < 0.5:
                descricao = f"{nome_item} {rng.choice(MARCAS)}"
            produtos.append({
                "sku": f"{prefixo}-{j:03d}", "descricao": descricao,
                "familia": familia, "unidade": rng.choice(UNIDADES),
                "giro": giro, "custo": custo, "preco": preco,
                "minimo": minimo, "demanda": demanda,
                "fornecedor": rng.choice(forn_familia),
            })

    por_sku = {p["sku"]: p for p in produtos}

    # PLANTADO: 2 itens com preço de tabela abaixo do custo.
    abaixo_do_custo = ["SNA-007", "UTI-013"]
    for sku in abaixo_do_custo:
        por_sku[sku]["preco"] = round(por_sku[sku]["custo"] * 0.94, 2)

    # PLANTADO: 8 rupturas — estoque zero com giro ativo.
    # Escolha determinística por giro: 5 alto, 2 médio, 1 baixo.
    def por_giro(g):
        return sorted(p["sku"] for p in produtos if p["giro"] == g)

    # Amostra sorteada (seed fixa) espalhada pelas famílias, não concentrada.
    rupturas = sorted(rng.sample(por_giro("alto"), 5)
                      + rng.sample(por_giro("medio"), 2)
                      + rng.sample(por_giro("baixo"), 1))
    # 1 das rupturas (giro alto) terá pedido em trânsito que cobre o mínimo (regra 4).
    ruptura_com_transito = next(s for s in rupturas if por_sku[s]["giro"] == "alto")

    # PLANTADO: 2 itens parados (sem venda nos últimos 60+ dias) e abaixo do mínimo.
    parados = sorted(rng.sample([s for s in por_giro("baixo") if s not in rupturas], 2))

    # PLANTADO: 3 itens sem estoque mínimo cadastrado.
    sem_minimo = sorted(rng.sample([s for s in por_giro("medio") if s not in rupturas], 3))

    # PLANTADO: itens abaixo do mínimo (regra 3) — fora das rupturas/parados/sem-mínimo.
    usados = set(rupturas) | set(parados) | set(sem_minimo)
    candidatos = [p["sku"] for p in produtos if p["sku"] not in usados]
    rng.shuffle(candidatos)
    abaixo_do_minimo = sorted(candidatos[:8])
    # Desses, 1 com trânsito que cobre o mínimo e 1 com trânsito que NÃO cobre.
    abaixo_transito_cobre = abaixo_do_minimo[0]
    abaixo_transito_nao_cobre = abaixo_do_minimo[1]

    # ------------------------------------------------------------- estoque
    estoque = {}
    for p in produtos:
        sku = p["sku"]
        if sku in rupturas:
            estoque[sku] = 0
        elif sku in parados or sku in abaixo_do_minimo:
            estoque[sku] = rng.randint(1, max(1, p["minimo"] - 1))
        elif sku in sem_minimo:
            estoque[sku] = rng.randint(15, 40)
        else:
            estoque[sku] = round(p["minimo"] * rng.uniform(1.2, 3.5))

    # -------------------------------------------------------------- trânsito
    transito = []
    ref = 1
    def add_transito(sku, qtd):
        nonlocal ref
        transito.append({
            "pedido": f"PC-{ref:03d}", "sku": sku,
            "fornecedor": por_sku[sku]["fornecedor"], "qtd": qtd,
            "prevista": (DATA_FIM + timedelta(days=rng.randint(1, 6))).isoformat(),
        })
        ref += 1

    add_transito(ruptura_com_transito, por_sku[ruptura_com_transito]["minimo"] + 20)  # cobre
    add_transito(abaixo_transito_cobre,
                 por_sku[abaixo_transito_cobre]["minimo"] - estoque[abaixo_transito_cobre] + 10)  # cobre
    add_transito(abaixo_transito_nao_cobre, 2)  # não cobre o mínimo
    # Mais alguns pedidos normais a caminho, de itens saudáveis.
    for sku in sorted(set(candidatos[8:12])):
        add_transito(sku, rng.randint(20, 80))

    # --------------------------------------------------------------- vendas
    # Sazonalidade simples: sexta e sábado vendem mais; domingo, bem menos;
    # fim de mês (dia 25+) tem reforço. Ruído por item/dia.
    fator_semana = {0: 0.90, 1: 0.95, 2: 1.00, 3: 1.05, 4: 1.25, 5: 1.35, 6: 0.55}
    prob_venda = {"alto": 0.95, "medio": 0.80, "baixo": 0.45}
    clientes_ativos = {c["id"]: c for c in clientes}

    vendas = []
    ultima_venda_sku = {}
    ultima_compra_cliente = {}
    for idx, dia in enumerate(DIAS):
        fator = fator_semana[dia.weekday()] * (1.15 if dia.day >= 25 else 1.0)
        for p in produtos:
            sku = p["sku"]
            if sku in parados and idx > 24:
                continue  # item parado: só vendeu nos primeiros 25 dias
            if rng.random() > prob_venda[p["giro"]]:
                continue
            qtd_total = max(1, round(p["demanda"] * fator * rng.uniform(0.7, 1.3)))
            # Divide a venda do dia entre 1 e 5 clientes que ainda compram.
            disponiveis = [c for c in clientes if idx <= c["parou_dia"]]
            escolhidos = rng.choices(disponiveis,
                                     weights=[c["peso"] for c in disponiveis],
                                     k=rng.randint(1, 5))
            vistos = []
            for c in escolhidos:
                if c["id"] not in vistos:
                    vistos.append(c["id"])
            parte = max(1, qtd_total // len(vistos))
            for cid in vistos:
                vendas.append([dia.isoformat(), sku, cid, parte, f"{p['preco']:.2f}"])
                ultima_venda_sku[sku] = dia
                ultima_compra_cliente[cid] = dia

    # Garantias de consistência do gabarito:
    # - toda ruptura tem venda recente (últimos 7 dias) -> "giro ativo" de verdade;
    # - todo item não-parado vendeu ao menos uma vez nos últimos 30 dias
    #   (para a regra 5 não capturar ninguém por acidente).
    def forcar_venda(sku, dia):
        c = rng.choice([c for c in clientes if c["id"] not in clientes_inativos])
        vendas.append([dia.isoformat(), sku, c["id"], 3, f"{por_sku[sku]['preco']:.2f}"])
        ultima_venda_sku[sku] = dia
        ultima_compra_cliente[c["id"]] = dia

    for sku in rupturas:
        if (DATA_FIM - ultima_venda_sku.get(sku, DATA_INICIO)).days > 7:
            forcar_venda(sku, DATA_FIM - timedelta(days=2))
    for p in produtos:
        sku = p["sku"]
        if sku in parados:
            continue
        if (DATA_FIM - ultima_venda_sku.get(sku, DATA_INICIO)).days > 30:
            forcar_venda(sku, DATA_FIM - timedelta(days=rng.randint(1, 10)))

    vendas.sort(key=lambda l: (l[0], l[1], l[2]))

    # ultima_compra real de cada cliente (derivada das vendas geradas).
    for c in clientes:
        c["ultima_compra"] = ultima_compra_cliente.get(c["id"], DATA_INICIO).isoformat()

    # ------------------------------------------- contagem física simulada
    # PLANTADO: 3 itens com divergência entre estoque do sistema e físico simulado.
    divergentes = sorted(set(candidatos[12:15]))
    contagem = []
    for p in produtos:
        fisico = estoque[p["sku"]]
        if p["sku"] in divergentes:
            fisico = max(0, fisico + rng.choice([-7, -4, 5]))
        contagem.append([p["sku"], estoque[p["sku"]], fisico])

    # ------------------------------------------------------------ gravação
    escrever_csv("produtos.csv",
                 ["sku", "descricao", "familia", "unidade", "giro", "custo",
                  "preco_tabela", "estoque_minimo", "fornecedor_id"],
                 [[p["sku"], p["descricao"], p["familia"], p["unidade"], p["giro"],
                   f"{p['custo']:.2f}", f"{p['preco']:.2f}",
                   "" if p["sku"] in sem_minimo else p["minimo"], p["fornecedor"]]
                  for p in produtos])

    escrever_csv("fornecedores.csv",
                 ["fornecedor_id", "nome", "prazo_prometido_dias", "condicao_pagamento",
                  "pedido_minimo_reais", "atraso_medio_dias", "entregas_atrasadas_pct"],
                 [[f["id"], f["nome"], f["prazo"], f["condicao"], f["pedido_minimo"],
                   f"{f['atraso_medio']:.1f}", f["pct_atraso"]]
                  for f in fornecedores])

    escrever_csv("clientes.csv",
                 ["cliente_id", "nome", "bairro", "perfil", "tabela", "limite_credito",
                  "frequencia_media_dias", "ultima_compra"],
                 [[c["id"], c["nome"], c["bairro"], c["perfil"], c["tabela"],
                   c["limite"], c["freq"], c["ultima_compra"]] for c in clientes])

    escrever_csv("estoque.csv",
                 ["sku", "descricao", "familia", "estoque_atual", "estoque_minimo",
                  "giro", "unidade"],
                 [[p["sku"], p["descricao"], p["familia"], estoque[p["sku"]],
                   "" if p["sku"] in sem_minimo else p["minimo"], p["giro"], p["unidade"]]
                  for p in produtos])

    escrever_csv("vendas.csv",
                 ["data", "sku", "cliente_id", "quantidade", "preco_unitario"],
                 vendas)

    escrever_csv("transito.csv",
                 ["pedido_ref", "sku", "fornecedor_id", "quantidade", "data_prevista"],
                 [[t["pedido"], t["sku"], t["fornecedor"], t["qtd"], t["prevista"]]
                  for t in transito])

    escrever_csv("contagem_fisica_simulada.csv",
                 ["sku", "estoque_sistema", "contagem_fisica_simulada"],
                 contagem)

    # -------------------------------------------------------------- gabarito
    def lista_skus(skus):
        return "\n".join(
            f"- `{s}` — {por_sku[s]['descricao']} (giro {por_sku[s]['giro']}, "
            f"mínimo {por_sku[s]['minimo']}, estoque {estoque[s]})" for s in skus)

    gabarito = f"""# Gabarito de validação — Distribuidora Horizonte (dados SINTÉTICOS)

> Este arquivo lista exatamente os erros plantados pelo `gerar_dados.py` (seed 42).
> É material do validador humano. **Os agentes nunca leem este arquivo.**
> Histórico: {DATA_INICIO.isoformat()} a {DATA_FIM.isoformat()} (90 dias).

## 1. Rupturas plantadas — 8 SKUs com estoque zero e giro ativo

O Agente 01 tem de encontrar os 8, sem inventar nenhum outro zerado.

{lista_skus(rupturas)}

- Com pedido em trânsito que cobre o mínimo (regra 4 — urgência rebaixada,
  anotação "em trânsito"): `{ruptura_com_transito}`.

## 2. Abaixo do mínimo (regra 3 do Agente 01) — 8 SKUs

{lista_skus(abaixo_do_minimo)}

- Com trânsito que cobre o mínimo (rebaixa um nível): `{abaixo_transito_cobre}`.
- Com trânsito que NÃO cobre o mínimo (mantém o nível): `{abaixo_transito_nao_cobre}`.

## 3. Parados há 60+ dias e abaixo do mínimo — "revisar mínimo" (regra 5)

{lista_skus(parados)}

Última venda desses itens: dia 25 do histórico ou antes
(65+ dias antes de {DATA_FIM.isoformat()}). Não podem virar urgência.

## 4. Sem estoque mínimo cadastrado — 3 SKUs (lista à parte, sem alerta)

{lista_skus(sem_minimo)}

## 5. Fornecedores cronicamente atrasados — 2

- `F04` — {fornecedores[3]['nome']}: atraso médio alto e maioria das entregas atrasadas.
- `F09` — {fornecedores[8]['nome']}: idem.
(Detalhe numérico em `fornecedores.csv`, colunas atraso_medio_dias e entregas_atrasadas_pct.)

## 6. Clientes inativos há mais de 30 dias — 5

{chr(10).join(f"- `{cid}` — {clientes_ativos[cid]['nome']} (última compra {clientes_ativos[cid]['ultima_compra']})" for cid in clientes_inativos)}

## 7. Preço de tabela abaixo do custo — 2 SKUs

{chr(10).join(f"- `{s}` — custo R$ {por_sku[s]['custo']:.2f}, tabela R$ {por_sku[s]['preco']:.2f}" for s in abaixo_do_custo)}

## 8. Estoque divergente da contagem física simulada — 3 SKUs

Material do futuro Agente de Recebimento e Inventário (o Agente 01 não usa).
Ver `contagem_fisica_simulada.csv`.

{chr(10).join(f"- `{s}` — sistema {estoque[s]}, físico simulado {[l[2] for l in contagem if l[0] == s][0]}" for s in divergentes)}

## O que NÃO está plantado na base principal

- Estoque negativo: NÃO existe em `estoque.csv`. É cenário de teste da
  validação (cria-se uma cópia adulterada e o agente tem de parar e reportar).
- Arquivo ausente / coluna renomeada: idem — cenários de teste com cópias.
"""
    (PASTA_DADOS / "gabarito_validacao.md").write_text(gabarito, encoding="utf-8")
    print("  gabarito_validacao.md gravado")
    print(f"Rupturas plantadas: {rupturas}")
    print(f"Abaixo do mínimo: {abaixo_do_minimo}")
    print(f"Parados: {parados} | Sem mínimo: {sem_minimo} | Divergentes: {divergentes}")


if __name__ == "__main__":
    main()
