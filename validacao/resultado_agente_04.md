# Validação — Agente 04 (Pedidos de Compra)

Data: 18/12/2026 · Base: Distribuidora Horizonte (dados sintéticos, seed 42)

## Cenário de validação — SIMULAÇÃO (rotulado como tal)

A decisão humana sobre a cotação do Agente 03 foi registrada em
`dados/aprovacao_cotacao.csv` como **simulação**, para validar o agente:
15 dos 16 itens APROVADOS com as quantidades cotadas mantidas, e apenas
**BEB-007** (Refresco em pó 25g, urgência BAIXA, o único item sem "PEDIR JÁ")
RECUSADO, com a observação "adiado pelo humano nesta rodada (simulação)".
Não é uma compra real — a empresa é fictícia e nenhum pedido foi enviado.

## Resultado da rodada local

- Pedidos gerados: **7** — PC-2026-001 a PC-2026-007, na ordem dos
  fornecedores F02, F03, F07, F08, F09, F10, F12
- Itens em pedidos: **15** (os aprovados); recusados fora dos pedidos: **1** (BEB-007)
- Total geral: **R$ 173.163,14** — confere com o esperado:
  R$ 176.069,42 (total da cotação do Agente 03) − R$ 2.906,28 (BEB-007 recusado)
- Totais por pedido: PC-2026-001 (F02) R$ 24.450,09 · PC-2026-002 (F03)
  R$ 3.431,65 · PC-2026-003 (F07) R$ 29.499,44 · PC-2026-004 (F08)
  R$ 21.733,06 · PC-2026-005 (F09) R$ 26.242,62 · PC-2026-006 (F10)
  R$ 24.598,50 · PC-2026-007 (F12) R$ 43.207,78
- Todos os pedidos acima do pedido mínimo do fornecedor (situação "ok")
- Quantidades aprovadas divergentes da cotada: **0** neste cenário (a
  aprovação manteve todas) — o destaque "≠ cotada" existe no código e é
  conferido pelo validador quando houver divergência

## Conferências do validador (validacao/validar_agente_04.py) — todas OK

- Conjunto de itens nos pedidos = itens APROVADOS da aprovação (15 de 15);
  BEB-007 fora de todos os pedidos e presente na seção de recusados, com a observação
- Um pedido por fornecedor, só com itens dele; numeração PC-2026-001…007
  determinística, na ordem crescente de fornecedor_id
- Quantidades = aprovadas (ou cotadas, quando a aprovação mantém) — 15 de 15
- Preços = cotação conferida com produtos.csv/fornecedores.csv — 15 de 15
- Custo da linha = quantidade aprovada × preço, recalculado do zero — 15 de 15
- Total de cada pedido = soma das linhas (7 de 7); total geral = soma dos pedidos
- Chegada prevista = data de referência (17/12/2026) + prazo — 15 de 15
- Condição de pagamento e pedido mínimo batem com fornecedores.csv
- Fronteira declarada (pedidos são RASCUNHOS; não foram enviados ao fornecedor)
- Repetibilidade: 2 rodadas na base oficial, saída idêntica (mesmo MD5)

## Falha limpa — testada em cópias temporárias (base oficial intacta)

- (a) `dados/aprovacao_cotacao.csv` removido da cópia: o agente **parou
  (exit 2)**, nomeou o arquivo que faltou ("Sem aprovação humana registrada
  não há pedido de compra") e **não gerou relatório**.
- (b) Aprovação com SKU desconhecido (`XXX-999`) acrescentado na cópia: o
  agente **parou (exit 2)**, nomeou o SKU e o problema ("não consta na
  cotação do Agente 03") e **não gerou relatório**.

## Veredito

**Agente 04 aprovado**, sem divergências. Próximo da fila: Agente 05 —
Atendimento ao Lojista.
