# Resultado da validação — Agente 02 (Previsão e Reposição)

**Data da rodada:** 18/12/2026 · **Base:** dataset sintético gerado por
`gerar_dados.py` (seed 42), histórico de 19/09/2026 a 17/12/2026 ·
**Gabarito:** `dados/gabarito_validacao.md` (o agente não lê o gabarito) ·
**Validador:** `validacao/validar_agente_02.py` (script separado, recalcula
a fórmula do zero a partir dos CSVs, sem importar o código do agente)

## Fórmula validada (documentada no código do agente)

- Previsão de demanda: média diária dos últimos 30 dias de vendas (mesma
  base do Agente 01) × horizonte de cobertura alvo de **30 dias**.
- Quantidade sugerida = demanda prevista no horizonte + estoque mínimo
  − estoque atual − quantidade em trânsito, arredondada para cima à unidade
  inteira (a base não cadastra lote/múltiplo de compra — ver observações).
- Fornecedor usual: `fornecedor_id` de `produtos.csv`, nome de
  `fornecedores.csv`.
- Data limite: esgotamento do estoque atual (referência + parte inteira da
  cobertura) − `prazo_prometido_dias` do fornecedor usual; se já passou,
  vale a data de referência e o item é marcado **PEDIR JÁ**.

## Cenário principal — dia normal, base íntegra

| Critério | Alvo | Resultado real |
|---|---|---|
| Sugestões cobrindo os alertas do Agente 01 (8 rupturas + 8 abaixo do mínimo do gabarito) | 16 de 16 | **16 de 16** ✔ |
| Sugestão inventada (item fora dos alertas) | 0 | **0** ✔ |
| Itens "revisar mínimo" com sugestão (SNA-011, SNA-015) | 0 | **0** ✔ |
| Itens sem mínimo com sugestão (BEB-013, LIM-002, SNA-009) | 0 | **0** ✔ |
| Quantidades batendo com a fórmula (recálculo independente, 16 itens) | 16 de 16 | **16 de 16** ✔ |
| Fornecedor usual e prazo batendo com produtos/fornecedores.csv | 16 de 16 | **16 de 16** ✔ |
| Alertas sem sugestão por já estarem cobertos (qtd ≤ 0) | conforme a fórmula | **0 itens** (todas as 16 quantidades resultaram > 0) |

Total: **16 sugestões de compra**, 15 marcadas PEDIR JÁ (data limite
vencida) e 1 com data limite futura (BEB-007, 28/12/2026).

### Amostras conferidas à mão (aritmética a partir dos CSVs)

1. **ALI-003** (ruptura com trânsito que cobre o mínimo): vendas 30d = 689
   (média 22,97/dia); qtd = 689 + 156 (mínimo) − 0 (estoque) − 176
   (trânsito) = **669 fd** ✔ · fornecedor usual F09 Sul Minas Laticínios e
   Derivados, prazo 9 dias; estoque zerado → data limite vencida → PEDIR JÁ
   em 17/12/2026 ✔. F09 é um dos fornecedores cronicamente atrasados do
   gabarito (atraso médio 6,0 dias) e o relatório o sinalizou na seção de
   atenção ✔.
2. **ALI-019** (abaixo do mínimo, trânsito que cobre): vendas 30d = 1.201
   (média 40,03/dia); qtd = 1.201 + 210 − 65 − 155 = **1.191 pct** ✔ ·
   fornecedor F12 Cerrado Snacks e Doces, prazo 7 dias; cobertura 1,6 dia
   → limite vencido → PEDIR JÁ ✔.
3. **BEB-007** (abaixo do mínimo, trânsito que NÃO cobre; único sem PEDIR
   JÁ): vendas 30d = 90 (média 3,00/dia); qtd = 90 + 65 − 45 − 2 =
   **108 cx** ✔ · fornecedor F07 Planalto Bebidas e Conservas, prazo 4
   dias; cobertura 15,0 dias → esgotamento em 01/01/2027 − 4 dias =
   **data limite 28/12/2026** ✔ (bate com o relatório).

## Cenários de exceção (falha limpa)

Rodados com cópias adulteradas da base em pasta temporária (`--dados`):

| Cenário | Esperado | Resultado real |
|---|---|---|
| Arquivo `fornecedores.csv` ausente | Para, nomeia o arquivo, sem relatório | ✔ Parou (código 2), mensagem nomeou o arquivo, nenhum relatório gerado |
| Coluna renomeada em `produtos.csv` (`fornecedor_id` → `fornecedor`) | Para, nomeia a coluna | ✔ Parou (código 2), mensagem nomeou a coluna, nenhum relatório gerado |
| Valor inválido em `vendas.csv` (`quantidade` = `abc`, SKU ALI-001) | Para, nomeia campo e SKU | ✔ Parou (código 2), mensagem nomeou campo e SKU, nenhum relatório gerado |
| Estoque negativo (cópia adulterada, BEB-001 = −5) | Para, sinaliza o SKU, sem "corrigir" | ✔ Parou (código 2), mensagem nomeou SKU e campo, nenhum relatório gerado |

## Critérios universais do piloto

- **Repetibilidade:** duas rodadas seguidas com a mesma entrada produziram
  relatórios byte a byte idênticos (SHA-256
  `ebda6f0f16afcada…` nas duas, igual ao relatório oficial) ✔.
- **Fidelidade ao dado:** todos os números, fornecedores e prazos do
  relatório vêm de estoque.csv, vendas.csv, transito.csv, produtos.csv e
  fornecedores.csv; nenhum item fora dos arquivos aparece ✔.
- **Fronteira respeitada:** o relatório só SUGERE a compra para aprovação
  humana — não emite pedido (Agente 04) nem faz cotação/compara
  fornecedores (Agente 03) ✔.

## Veredito

**Agente 02 APROVADO na validação do piloto** — passou em todos os cenários
e critérios acima, sem divergências a corrigir. Nenhuma regra precisou ser
corrigida durante a validação.

## Observações honestas (escolhas operacionais documentadas)

- **Horizonte de 30 dias** além do mínimo é escolha operacional do piloto
  (ciclo mensal de reposição), não imposição da ficha; está documentado no
  código e pode ser ajustado sem mudar o critério de validação.
- **Lead time:** `fornecedores.csv` não tem campo chamado lead time; o
  campo de prazo da base é `prazo_prometido_dias`, usado como lead time.
  O atraso médio do fornecedor **não** entra na data limite — é exibido
  como alerta (na rodada, só o F09, com ALI-003 e ALI-017) para o humano
  decidir se antecipa.
- **Sem lote/múltiplo:** `produtos.csv` não cadastra múltiplo de compra,
  então o arredondamento é só para a unidade inteira (teto). O agente não
  inventa múltiplo que a base não tem.
- **15 de 16 itens em PEDIR JÁ** é consequência real da base: 8 itens estão
  zerados e os demais têm cobertura de poucos dias, menor que o prazo dos
  fornecedores — não é exagero do agente, é o retrato do dia 17/12/2026.
- A validação prova lógica e fluxo sobre dado sintético. Não prova
  integração com ERP nem comportamento com dado real de cliente — isso é
  etapa do diagnóstico/implantação, como definido no blueprint.
