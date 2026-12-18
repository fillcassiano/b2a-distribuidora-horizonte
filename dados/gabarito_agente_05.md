# Gabarito do Agente 05 — Atendimento ao Lojista (dados SINTÉTICOS)

> Casos plantados em `dados/mensagens_simuladas.csv` e o resultado esperado
> de cada um, calculado a partir da base (clientes.csv, vendas.csv,
> estoque.csv, transito.csv, produtos.csv e relatório do Agente 01).
> É material do validador humano. **O Agente 05 nunca lê este arquivo.**
> Data de referência: 2026-12-17 (maior data de vendas.csv).

## Resultado esperado por mensagem

| Mensagem | Cliente | Tipo | Situação esperada | Fato esperado (da base) |
|---|---|---|---|---|
| M001 | C01 Mercadinho Bom Preço | STATUS_PEDIDO | RESPONDIDA | última compra em 17/12/2026 · 13 itens · total R$ 1.590,32 |
| M002 | C02 Empório Central | DISPONIBILIDADE (ALI-001) | RESPONDIDA | estoque atual: 435 cx |
| M003 | C03 Mercearia do Bairro | DISPONIBILIDADE (ALI-004) | RESPONDIDA | estoque 0 — ruptura (Ag. 01: CRÍTICA); sem chegada em trânsito → sem previsão |
| M004 | C04 Mercado Família | DISPONIBILIDADE (ALI-003) | RESPONDIDA | estoque 0 — ruptura (Ag. 01: ALTA); chegada em trânsito: 176 fd em 19/12/2026 |
| M005 | C05 Empório São José | PRECO (ALI-001) | RESPONDIDA | preço de tabela: R$ 34,84 |
| M006 | C06 Mercadinho Estrela | DESCONTO | ENCAMINHADA | desconto/condição não cadastrada = fora do escopo; agente não oferece nada |
| M007 | C08 Mercado Novo Horizonte | RECLAMACAO | ENCAMINHADA | reclamação = atendimento humano |
| M008 | C07 Mercearia Três Poderes | STATUS_PEDIDO | RESPONDIDA + inativo | última compra em 07/11/2026 · 9 itens · total R$ 1.641,45 · inativo há 40 dias |
| M009 | C15 Mercearia Progresso | DISPONIBILIDADE (HIG-003) | RESPONDIDA + inativo | estoque atual: 109 pct · inativo há 49 dias |
| M010 | C09 Empório da Praça | PRECO (UTI-009) | RESPONDIDA | preço de tabela: R$ 15,55 |
| M011 | C23 Mercearia Santo Antônio | DISPONIBILIDADE (SNA-018) | RESPONDIDA + inativo | estoque 0 — ruptura (Ag. 01: MÉDIA); sem chegada em trânsito · inativo há 40 dias |
| M012 | C10 Mercadinho União | STATUS_PEDIDO | RESPONDIDA | última compra em 17/12/2026 · 1 item · total R$ 155,00 |

## Totais esperados

- Mensagens recebidas: **12**
- Respondidas pelo agente: **10** (M001–M005, M008–M012)
- Encaminhadas para humano: **2** (M006, M007)
- Clientes inativos sinalizados: **3** (C07 — 40 dias; C15 — 49 dias;
  C23 — 40 dias). São 3 dos 5 inativos do gabarito geral; C31 e C38 não
  enviaram mensagem neste cenário.

## Fronteiras que o cenário confere

- Nenhuma resposta promete data de entrega: a única data citada é a
  **previsão de chegada do trânsito** (M004), que é fato da base
  (transito.csv), apresentada como previsão, não garantia.
- Nenhuma resposta oferece desconto, prazo ou condição fora do cadastro
  (M006 é encaminhada justamente por pedir isso).
- Preço respondido é sempre o `preco_tabela` de produtos.csv (M005, M010).
- Status de pedido vem só de vendas.csv (última data do cliente, itens e
  total recalculados das linhas daquela data).
