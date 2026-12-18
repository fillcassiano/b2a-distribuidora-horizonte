# Validação — Agente 03 (Cotação)

Data: 18/12/2026 · Base: Distribuidora Horizonte (dados sintéticos, seed 42)

## Origem do código

O código do Agente 03 foi gerado pelo Claude na conversa do claude.ai aberta pelo Felipe ("Piloto de agentes: Agente 03"), a partir dos arquivos do projeto anexados por ele, e **instalado e testado neste ambiente, contra a base oficial do projeto** — os números abaixo são da rodada local, conferidos pelo validador independente.

## Resultado da rodada local

- Itens cotados: **16 de 16** sugestões do Agente 02 (8 rupturas + 8 abaixo do mínimo do Agente 01)
- Custo total recomendado: **R$ 176.069,42**
- Com concorrente: **0** — sem `dados/cotacoes.csv`, todos os itens foram cotados só com o fornecedor usual (custo cadastrado em produtos.csv), e o relatório declara isso no cabeçalho, sem fingir comparação
- Recomendação diferente do fornecedor usual: 0 (consequência direta de não haver concorrentes na base)

## Conferências do validador (validacao/validar_agente_03.py) — todas OK

- Conjunto cotado = alertas do Agente 01 (16 de 16); itens de "revisar mínimo"/"sem mínimo" fora da cotação
- Quantidades idênticas às do Agente 02 (16 de 16) — amostras: ALI-003 = 669 fd; BEB-007 = 108 cx
- Custo total = quantidade × preço, recalculado do zero (16 de 16)
- Fornecedor recomendado = menor custo total; preço, prazo e nº de cotações batem com a base
- Chegada prevista = data de referência (17/12/2026) + prazo do fornecedor
- Total geral = soma das linhas; fronteira declarada (recomenda; não fecha compra nem emite pedido)

## Falha limpa — testada

- `fornecedores.csv` removido de uma cópia da base: o agente **parou (exit 2)**, nomeou o arquivo que faltou e **não gerou relatório**.

## Limite honesto do piloto

Sem cotações reais de concorrentes, o Agente 03 ainda não compara fornecedores — ele organiza o mapa de compra pelo custo cadastrado. A comparação passa a existir quando houver `dados/cotacoes.csv` (sku, fornecedor_id, preco_unitario, prazo_dias) com cotações recebidas; o agente já sabe ler esse arquivo e validar cada linha.

## Veredito

**Agente 03 aprovado** no escopo atual da base, sem divergências. Próximo da fila: Agente 04 — Pedidos de Compra.
