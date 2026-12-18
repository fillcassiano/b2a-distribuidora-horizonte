# CLAUDE.md — Projeto Piloto Distribuidora (B2A Agentes de IA)

Contexto para continuar o desenvolvimento neste repositório (Claude Code).

## Propósito

Construir e validar, sobre uma empresa-modelo fictícia, os agentes de IA do
pacote comercial da **B2A Agentes de IA** (empresa de Felipe Cassiano Vieira):
agentes que empresas contratam para trabalhar como funcionários digitais.
O piloto prova lógica, fluxo e clareza de saída com dado sintético — e vira
demonstração comercial e modelo de implantação em cliente.

Fontes de verdade (fora deste repositório, no workspace do Felipe):
- Blueprint do piloto: `~/workspace/goals/b2a-service-sales-launch/files/projeto-piloto-distribuidora/projeto-piloto-distribuidora.pdf`
  (fichas executáveis dos agentes, cenários e critérios de validação)
- Mapa completo (19 agentes, 8 departamentos + orquestrador):
  `~/workspace/goals/b2a-service-sales-launch/files/projeto-empresa-agentes-distribuidora.md`

## Convenções (não quebrar)

1. **Tudo sintético e rotulado.** A empresa-modelo é a "Distribuidora
   Horizonte", fictícia. Nenhum dado real de cliente/empresa entra aqui.
   Relatórios e README sempre deixam isso explícito.
2. **Sem ERP.** CSV é a fonte oficial de dados. Integração com ERP é etapa
   de implantação no cliente, fora do piloto.
3. **Somente biblioteca padrão do Python 3.** Nenhuma dependência externa.
4. **Código e documentação em português.**
5. **O agente nunca lê o gabarito** (`dados/gabarito_validacao.md`) nem a
   contagem física simulada. Gabarito é material do validador humano.
6. **Falha limpa:** entrada quebrada (arquivo faltando, coluna renomeada,
   valor inválido, estoque negativo) → o agente para, nomeia arquivo/campo
   e não gera relatório parcial. Nunca "corrigir" número por conta própria.
7. **Fronteira entre agentes:** cada agente faz só a sua função (Ruptura não
   sugere compra; Cotação não emite pedido). Agente recomenda e prepara;
   quem aprova o sensível é humano.
8. **Determinismo:** mesma entrada → mesma saída. Gerador de dados com seed
   fixa (42). Ordenação de saída sempre explícita (nível, cobertura, SKU).
9. **Honestidade nos registros:** resultado de validação se escreve com o
   número real, passe ou falhe, em `validacao/`. Nunca maquiar.

## Estrutura

- `gerar_dados.py` — gera todo o dataset (seed 42) e o gabarito.
- `dados/` — CSVs + `gabarito_validacao.md`. Esquemas:
  - `produtos.csv`: sku, descricao, familia, unidade, giro, custo, preco_tabela, estoque_minimo, fornecedor_id
  - `estoque.csv`: sku, descricao, familia, estoque_atual, estoque_minimo, giro, unidade
    (estoque_minimo vazio = item sem mínimo cadastrado)
  - `vendas.csv`: data, sku, cliente_id, quantidade, preco_unitario
  - `transito.csv`: pedido_ref, sku, fornecedor_id, quantidade, data_prevista
  - `fornecedores.csv`, `clientes.csv`, `contagem_fisica_simulada.csv`
  - `aprovacao_cotacao.csv`: sku, decisao (APROVADO ou RECUSADO),
    quantidade_aprovada (vazia = mantém a cotada), observacao — decisão
    humana sobre a cotação, entrada do Agente 04
  - `mensagens_simuladas.csv`: mensagem_id, cliente_id, tipo
    (STATUS_PEDIDO, DISPONIBILIDADE, PRECO, DESCONTO, RECLAMACAO), sku
    (obrigatório em DISPONIBILIDADE e PRECO), texto — mensagens de
    lojistas simuladas, entrada do Agente 05 (sem canal real no piloto);
    resultado esperado em `gabarito_agente_05.md` (o agente nunca lê)
- `agentes/agente_NN_nome.py` — um arquivo por agente; saídas em `agentes/saidas/`.
- `validacao/resultado_agente_NN.md` — uma ficha por agente validado.

## Ordem de construção do piloto (seguir as dependências)

0. Fundação de Dados ✔ · 1. **Ruptura e Estoque Mínimo ✔ validado** ·
2. **Previsão e Reposição ✔ validado** (consome alertas do 01 + histórico
   de vendas; entrega sugestão de compra: quantidade, fornecedor usual,
   data limite) ·
3. **Cotação ✔ validado** (necessidade do 02 + base de fornecedores; mapa
   por custo total) ·
4. **Pedidos de Compra ✔ validado** (cotação aprovada por humano; pedido
   idêntico ao aprovado) · 5. **Atendimento ao Lojista ✔ validado**
   (responde status de pedido, disponibilidade e preço só com a base;
   desconto/condição e reclamação vão para humano) · 6. **Gerente
   Orquestrador ✔ validado** (roda 01→02→03→04 na ordem, confere cada
   saída e consolida o dia sem acrescentar fato novo).
   **Piloto completo: 6 agentes construídos e validados.**

Backlog pós-piloto (do mapa de 19, nesta ordem sugerida): Recebimento e
Inventário, Separação e Endereçamento, Expedição e Romaneio, Roteirização e
Fretes, Precificação e Tabelas, Pedidos e Orçamentos, Contas a Pagar e
Receber, Crédito e Cobrança, Fornecedores, Rastreamento e Ocorrências,
Pós-venda e Devoluções, RH e Escalas, Relatórios (BI).

## Regras de validação (todo agente, antes de avançar)

- Cenário principal contra o gabarito: alvo quantitativo escrito (ex.:
  Agente 01 = 8/8 rupturas, 0 inventadas) — registrar o número real.
- Cenários de exceção da ficha do agente (arquivo ausente, estoque
  negativo, coluna renomeada): parar e reportar, sem relatório parcial.
- Critérios universais: fidelidade ao dado (nada na saída que não esteja na
  entrada), repetibilidade (2 rodadas, saída idêntica), falha limpa,
  fronteira respeitada, leitura em 2 minutos.
- Agente reprovado: corrige-se a **regra**, nunca o critério.
- Ao validar: criar/atualizar `validacao/resultado_agente_NN.md` e o status
  no `README.md`.

## Decisões já tomadas (não reabrir sem o Felipe)

- Data de referência do agente = maior data em `vendas.csv` (determinístico).
- Cobertura = estoque ÷ média diária dos últimos 30 dias de vendas.
- Limiares da regra 3 do Agente 01: cobertura < 3 dias = ALTA; 3–7 = MÉDIA;
  > 7 = BAIXA (a ficha manda classificar "pela cobertura" sem fixar cortes).
- Regra 4: trânsito "cobre o mínimo" quando estoque + trânsito ≥ mínimo;
  no nível BAIXA, o rebaixamento para no BAIXA (só anota).
- Agente 02 (regras no código dele): horizonte de cobertura alvo de 30 dias
  além do mínimo; qtd sugerida = demanda prevista (média diária 30d × 30)
  + mínimo − estoque − trânsito, teto à unidade inteira (a base não tem
  lote/múltiplo); lead time = `prazo_prometido_dias` de fornecedores.csv
  (não há campo lead_time); data limite = esgotamento − prazo, vencida vira
  PEDIR JÁ na data de referência; atraso médio do fornecedor só é alerta,
  não entra na data limite. Parados (regra 5) e sem mínimo ficam fora.
- Agente 04 (aprovação humana): a decisão sobre a cotação é registrada em
  `dados/aprovacao_cotacao.csv` — arquivo separado, criado para isso. Sem o
  arquivo, o Agente 04 para (sem aprovação humana não há pedido); todo SKU
  da cotação precisa de decisão; SKU desconhecido/duplicado para o agente.
  `quantidade_aprovada` vazia mantém a cotada; preenchida (inteiro > 0) é a
  que vale e aparece destacada no pedido ("≠ cotada"). A aprovação nunca
  muda preço, fornecedor ou prazo — esses vêm da cotação conferida com a
  base. Pedidos numerados PC-<ano>-NNN por fornecedor_id crescente.
- Agente 05 (atendimento): sem canal real no piloto — mensagens chegam
  em `dados/mensagens_simuladas.csv` e as respostas saem no relatório.
  Tipos respondidos: STATUS_PEDIDO (compra mais recente em vendas.csv),
  DISPONIBILIDADE (estoque.csv × relatório do Agente 01; em ruptura, a
  única data citável é a previsão de chegada de transito.csv, dita como
  previsão) e PRECO (só o preco_tabela). DESCONTO e RECLAMACAO são
  sempre ENCAMINHADA para humano. Cliente inativo = última compra há
  mais de 30 dias da referência: atende normal e sinaliza só no
  relatório (nunca na resposta). Consistência dura, como nos demais:
  ultima_compra de clientes.csv × vendas.csv e estoque do relatório do
  Agente 01 × estoque.csv divergindo = parar.
- Agente 06 (orquestrador): roda os Agentes 01→02→03→04 como
  subprocessos, na ordem, com a mesma pasta de dados; confere código de
  saída 0 + relatório gerado com o título esperado antes de seguir.
  NÃO roda o Agente 05 (atendimento tem cadência própria, por mensagem).
  O consolidado extrai os números dos relatórios por padrões estritos
  (formato inesperado = parar nomeando o relatório) e exige a mesma
  data de referência nos 4. Falha em qualquer etapa = exit 2 nomeando
  a etapa, sem consolidado (nem parcial, nem atualizado por cima).
- Cenário de validação do Agente 04 = **simulação rotulada**: o
  `aprovacao_cotacao.csv` atual aprova 15 dos 16 itens (quantidades cotadas
  mantidas) e recusa só o BEB-007, com a observação "adiado pelo humano
  nesta rodada (simulação)". Resultado: 7 pedidos, total geral
  R$ 173.163,14. Não é aprovação de compra real.
- Publicação (GitHub/LinkedIn) só na fase de vitrine, após validação.
  Nada se publica a partir deste repositório sem ordem expressa do Felipe.
