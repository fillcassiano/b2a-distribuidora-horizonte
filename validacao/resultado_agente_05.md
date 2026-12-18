# Validação — Agente 05 (Atendimento ao Lojista)

Data: 18/12/2026 · Base: Distribuidora Horizonte (dados sintéticos, seed 42)

## Cenário de validação

12 mensagens simuladas de lojistas em `dados/mensagens_simuladas.csv`
(casos plantados e resultado esperado em `dados/gabarito_agente_05.md`):
3 de status de pedido, 5 de disponibilidade (2 com estoque, 2 em ruptura
sem trânsito, 1 em ruptura com trânsito a caminho), 2 de preço, 1 de
desconto e 1 de reclamação. Três mensagens são de clientes inativos do
gabarito geral (C07, C15, C23). Sem canal real — piloto, como desenhado.

## Resultado da rodada local

- Mensagens recebidas: **12**
- Respondidas pelo agente: **10** (M001–M005, M008–M012), só com fatos da base
- Encaminhadas para humano: **2** (M006 desconto/condição, M007 reclamação)
- Clientes inativos sinalizados: **3** — C07 (40 dias), C15 (49 dias),
  C23 (40 dias); sinalização só no relatório, nunca na resposta ao lojista
- Única data de chegada citada em resposta: **19/12/2026**, previsão do
  trânsito do ALI-003 (M004), apresentada como previsão, não garantia

## Conferências do validador (validacao/validar_agente_05.py) — todas OK (69)

- Totais do cabeçalho recalculados das fontes: 12 / 10 / 2 / 3
- Situação e fato da base de cada uma das 12 mensagens, recalculados do
  zero: status = compra mais recente em vendas.csv (data, itens e total);
  disponibilidade = estoque.csv + nível do Agente 01 + trânsito; preço =
  preco_tabela de produtos.csv
- Respostas citam os fatos recalculados; ruptura sem trânsito declara
  ausência de previsão (nenhuma data inventada)
- Seção de encaminhadas = exatamente M006 e M007; seção de inativos =
  exatamente C07/C15/C23 com os dias certos
- Fronteira declarada (não promete entrega, não oferece desconto nem
  condição não cadastrada, não fecha pedido de venda)
- Repetibilidade: 2 rodadas na base oficial, saída idêntica (mesmo MD5)

## Falha limpa — testada em cópias temporárias (base oficial intacta)

- (a) `mensagens_simuladas.csv` removido da cópia: o agente **parou
  (exit 2)**, nomeou o arquivo que faltou e **não gerou relatório**.
- (b) Mensagem com cliente desconhecido (`C99`): o agente **parou
  (exit 2)**, nomeou a mensagem e o cliente fora do cadastro e **não
  gerou relatório**.
- (c) `ultima_compra` do C01 adulterada em clientes.csv (divergência com
  vendas.csv): o agente **parou (exit 2)**, nomeou a divergência e **não
  gerou relatório**.

## Veredito

**Agente 05 aprovado**, sem divergências. Próximo da fila: Agente 06 —
Gerente Orquestrador.
