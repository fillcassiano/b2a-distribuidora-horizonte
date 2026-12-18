# Gabarito de validação — Distribuidora Horizonte (dados SINTÉTICOS)

> Este arquivo lista exatamente os erros plantados pelo `gerar_dados.py` (seed 42).
> É material do validador humano. **Os agentes nunca leem este arquivo.**
> Histórico: 2026-09-19 a 2026-12-17 (90 dias).

## 1. Rupturas plantadas — 8 SKUs com estoque zero e giro ativo

O Agente 01 tem de encontrar os 8, sem inventar nenhum outro zerado.

- `ALI-003` — Feijão carioca 1kg (giro alto, mínimo 156, estoque 0)
- `ALI-004` — Feijão preto 1kg (giro alto, mínimo 110, estoque 0)
- `ALI-017` — Molho de tomate 340g (giro medio, mínimo 136, estoque 0)
- `LIM-001` — Detergente líquido 500ml (giro alto, mínimo 304, estoque 0)
- `LIM-004` — Amaciante 2L (giro alto, mínimo 220, estoque 0)
- `LIM-006` — Desinfetante 1L Três Irmãos (giro medio, mínimo 170, estoque 0)
- `LIM-007` — Álcool líquido 70% 1L (giro alto, mínimo 120, estoque 0)
- `SNA-018` — Cookies 150g (giro baixo, mínimo 33, estoque 0)

- Com pedido em trânsito que cobre o mínimo (regra 4 — urgência rebaixada,
  anotação "em trânsito"): `ALI-003`.

## 2. Abaixo do mínimo (regra 3 do Agente 01) — 8 SKUs

- `ALI-019` — Milho verde em conserva 170g Três Irmãos (giro alto, mínimo 210, estoque 65)
- `BEB-007` — Refresco em pó 25g Boa Praça (giro baixo, mínimo 65, estoque 45)
- `HIG-003` — Condicionador 350ml (giro alto, mínimo 130, estoque 109)
- `HIG-010` — Papel higiênico pacote 12 rolos (giro baixo, mínimo 10, estoque 4)
- `SNA-002` — Biscoito cream cracker 400g (giro medio, mínimo 60, estoque 16)
- `UTI-004` — Guardanapo de papel pacote 50un Serra Azul (giro medio, mínimo 144, estoque 27)
- `UTI-008` — Pilha alcalina AA pacote 4un Boa Praça (giro baixo, mínimo 39, estoque 6)
- `UTI-009` — Pilha alcalina AAA pacote 4un Três Irmãos (giro medio, mínimo 49, estoque 11)

- Com trânsito que cobre o mínimo (rebaixa um nível): `ALI-019`.
- Com trânsito que NÃO cobre o mínimo (mantém o nível): `BEB-007`.

## 3. Parados há 60+ dias e abaixo do mínimo — "revisar mínimo" (regra 5)

- `SNA-011` — Pipoca para micro-ondas 100g Monte Claro (giro baixo, mínimo 60, estoque 19)
- `SNA-015` — Bolo pronto 300g Boa Praça (giro baixo, mínimo 55, estoque 11)

Última venda desses itens: dia 25 do histórico ou antes
(65+ dias antes de 2026-12-17). Não podem virar urgência.

## 4. Sem estoque mínimo cadastrado — 3 SKUs (lista à parte, sem alerta)

- `BEB-013` — Isotônico 500ml (giro medio, mínimo 63, estoque 17)
- `LIM-002` — Sabão em pó 1kg Boa Praça (giro medio, mínimo 117, estoque 39)
- `SNA-009` — Bala sortida pacote 600g (giro medio, mínimo 99, estoque 29)

## 5. Fornecedores cronicamente atrasados — 2

- `F04` — Rio Doce Distribuidora de Insumos: atraso médio alto e maioria das entregas atrasadas.
- `F09` — Sul Minas Laticínios e Derivados: idem.
(Detalhe numérico em `fornecedores.csv`, colunas atraso_medio_dias e entregas_atrasadas_pct.)

## 6. Clientes inativos há mais de 30 dias — 5

- `C07` — Mercearia Três Poderes (última compra 2026-11-07)
- `C15` — Mercearia Progresso (última compra 2026-10-29)
- `C23` — Mercearia Santo Antônio (última compra 2026-11-07)
- `C31` — Mercearia Nova Era (última compra 2026-11-01)
- `C38` — Mercadinho Beira Rio (última compra 2026-11-02)

## 7. Preço de tabela abaixo do custo — 2 SKUs

- `SNA-007` — custo R$ 14.23, tabela R$ 13.38
- `UTI-013` — custo R$ 21.08, tabela R$ 19.82

## 8. Estoque divergente da contagem física simulada — 3 SKUs

Material do futuro Agente de Recebimento e Inventário (o Agente 01 não usa).
Ver `contagem_fisica_simulada.csv`.

- `ALI-008` — sistema 43, físico simulado 48
- `ALI-010` — sistema 543, físico simulado 548
- `BEB-018` — sistema 148, físico simulado 141

## O que NÃO está plantado na base principal

- Estoque negativo: NÃO existe em `estoque.csv`. É cenário de teste da
  validação (cria-se uma cópia adulterada e o agente tem de parar e reportar).
- Arquivo ausente / coluna renomeada: idem — cenários de teste com cópias.
