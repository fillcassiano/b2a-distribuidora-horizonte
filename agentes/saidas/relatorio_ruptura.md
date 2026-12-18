# Relatório de Ruptura e Estoque Mínimo

**Distribuidora Horizonte (empresa-modelo fictícia — dados sintéticos)**  
Data de referência: 17/12/2026 · Itens monitorados: 120 · Agente 01 — Ruptura e Estoque Mínimo

> Hoje 8 itens em ruptura, 6 itens em nível crítico exigindo ação imediata: ALI-004, ALI-017, LIM-001, LIM-004, LIM-006, LIM-007.

## Resumo por urgência

| Urgência | Itens |
|---|---|
| CRÍTICA | 6 |
| ALTA | 4 |
| MÉDIA | 5 |
| BAIXA | 1 |
| Revisar mínimo (parados) | 2 |
| Sem mínimo definido | 3 |

## CRÍTICA

| SKU | Descrição | Estoque | Mínimo | Cobertura | Em trânsito |
|---|---|---|---|---|---|
| ALI-004 | Feijão preto 1kg | 0 | 110 | 0.0 dias | não |
| ALI-017 | Molho de tomate 340g | 0 | 136 | 0.0 dias | não |
| LIM-001 | Detergente líquido 500ml | 0 | 304 | 0.0 dias | não |
| LIM-004 | Amaciante 2L | 0 | 220 | 0.0 dias | não |
| LIM-006 | Desinfetante 1L Três Irmãos | 0 | 170 | 0.0 dias | não |
| LIM-007 | Álcool líquido 70% 1L | 0 | 120 | 0.0 dias | não |

## ALTA

| SKU | Descrição | Estoque | Mínimo | Cobertura | Em trânsito |
|---|---|---|---|---|---|
| ALI-003 | Feijão carioca 1kg | 0 | 156 | 0.0 dias | sim — cobre o mínimo |
| UTI-004 | Guardanapo de papel pacote 50un Serra Azul | 27 | 144 | 2.1 dias | não |
| UTI-009 | Pilha alcalina AAA pacote 4un Três Irmãos | 11 | 49 | 2.1 dias | não |
| HIG-010 | Papel higiênico pacote 12 rolos | 4 | 10 | 2.9 dias | não |

## MÉDIA

| SKU | Descrição | Estoque | Mínimo | Cobertura | Em trânsito |
|---|---|---|---|---|---|
| SNA-018 | Cookies 150g | 0 | 33 | 0.0 dias | não |
| ALI-019 | Milho verde em conserva 170g Três Irmãos | 65 | 210 | 1.6 dias | sim — cobre o mínimo |
| UTI-008 | Pilha alcalina AA pacote 4un Boa Praça | 6 | 39 | 3.6 dias | não |
| SNA-002 | Biscoito cream cracker 400g | 16 | 60 | 3.7 dias | não |
| HIG-003 | Condicionador 350ml | 109 | 130 | 4.7 dias | não |

## BAIXA

| SKU | Descrição | Estoque | Mínimo | Cobertura | Em trânsito |
|---|---|---|---|---|---|
| BEB-007 | Refresco em pó 25g Boa Praça | 45 | 65 | 15.0 dias | sim |

## Revisar mínimo — itens parados (sem urgência)

Sem movimentação há 60 dias ou mais: não é alerta de ruptura; o mínimo cadastrado precisa ser revisto.

| SKU | Descrição | Estoque | Mínimo | Última venda |
|---|---|---|---|---|
| SNA-011 | Pipoca para micro-ondas 100g Monte Claro | 19 | 60 | 08/10/2026 |
| SNA-015 | Bolo pronto 300g Boa Praça | 11 | 55 | 11/10/2026 |

## Sem mínimo definido — sem alerta de ruptura

Itens sem estoque mínimo cadastrado: cadastrar o mínimo para entrarem no monitoramento.

| SKU | Descrição | Estoque | Giro |
|---|---|---|---|
| BEB-013 | Isotônico 500ml | 17 | medio |
| LIM-002 | Sabão em pó 1kg Boa Praça | 39 | medio |
| SNA-009 | Bala sortida pacote 600g | 29 | medio |

---
Relatório gerado pelo Agente 01 a partir de estoque.csv, vendas.csv e transito.csv. Cobertura = estoque ÷ média diária de vendas dos últimos 30 dias. O agente não sugere quantidade de compra (Agente 02) nem contata fornecedores.
