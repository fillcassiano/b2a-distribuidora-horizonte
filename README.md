# Projeto Piloto Distribuidora — Empresa de Agentes de IA (B2A)

**Conceito:** a B2A cria agentes de IA que as empresas **contratam** para
trabalhar dentro delas, como funcionários digitais. Este projeto constrói e
valida, primeiro dentro de casa, a operação de uma distribuidora rodada por
agentes — para só depois vender o mesmo pacote, já provado, a clientes reais.

**Empresa-modelo: Distribuidora Horizonte — fictícia do início ao fim.**
Todos os dados deste repositório são **sintéticos**, gerados por script para
teste (catálogo, estoque, vendas, fornecedores e clientes inventados).
Nenhum nome, preço ou número vem de empresa real.

## O que já existe

| Peça | Estado |
|---|---|
| Fundação de Dados (dataset sintético + gabarito de erros plantados) | ✔ pronta e reprodutível |
| **Agente 01 — Ruptura e Estoque Mínimo** | ✔ construído e **validado** (8/8 rupturas do gabarito, 0 inventadas) |
| **Agente 02 — Previsão e Reposição** | ✔ construído e **validado** (16/16 alertas do Agente 01 com sugestão, quantidades 16/16 pela fórmula) |
| **Agente 03 — Cotação** | ✔ construído e **validado** (16/16 itens cotados, custo total recomendado R$ 176.069,42, sem concorrentes na base atual) |
| **Agente 04 — Pedidos de Compra** | ✔ construído e **validado** (cenário simulado de aprovação: 7 pedidos, 15 itens aprovados, BEB-007 recusado, total geral R$ 173.163,14) |
| **Agente 05 — Atendimento ao Lojista** | ✔ construído e **validado** (12 mensagens simuladas: 10 respondidas só com fatos da base, 2 encaminhadas para humano, 3 clientes inativos sinalizados) |
| **Agente 06 — Gerente Orquestrador** | ✔ construído e **validado** (cadeia 01→02→03→04 conferida etapa a etapa; consolidado fiel às 4 fontes; falha em qualquer etapa = sem consolidado) |
| **Piloto completo** | ✔ **6 agentes construídos e validados** |
| Outros 13 agentes do mapa completo | backlog (ver `CLAUDE.md`) |

Relatório do dia gerado pelo Agente 01: `agentes/saidas/relatorio_ruptura.md`
Resultado da validação: `validacao/resultado_agente_01.md`
Relatório do dia gerado pelo Agente 02: `agentes/saidas/relatorio_reposicao.md`
Resultado da validação: `validacao/resultado_agente_02.md`
Relatório do dia gerado pelo Agente 03: `agentes/saidas/relatorio_cotacao.md`
Resultado da validação: `validacao/resultado_agente_03.md`
Relatório do dia gerado pelo Agente 04: `agentes/saidas/relatorio_pedidos.md`
Resultado da validação: `validacao/resultado_agente_04.md`
Relatório do dia gerado pelo Agente 05: `agentes/saidas/relatorio_atendimento.md`
Resultado da validação: `validacao/resultado_agente_05.md`
Relatório consolidado gerado pelo Agente 06: `agentes/saidas/relatorio_consolidado.md`
Resultado da validação: `validacao/resultado_agente_06.md`

## Estrutura

```
distribuidora-horizonte/
├── README.md                  este arquivo
├── CLAUDE.md                  contexto para continuar o desenvolvimento
├── gerar_dados.py             gera o dataset sintético (seed fixa 42)
├── dados/                     CSVs da Horizonte + gabarito de validação
│   ├── produtos.csv           120 SKUs, 6 famílias
│   ├── fornecedores.csv       12 fornecedores
│   ├── clientes.csv           40 lojistas
│   ├── aprovacao_cotacao.csv  decisão humana sobre a cotação (entrada do Agente 04; cenário atual é simulação rotulada)
│   ├── mensagens_simuladas.csv  mensagens de lojistas simuladas (entrada do Agente 05; sem canal real no piloto)
│   ├── gabarito_agente_05.md  casos plantados do Agente 05 — o agente NUNCA lê este arquivo
│   ├── estoque.csv            posição atual por SKU (entrada do Agente 01)
│   ├── vendas.csv             90 dias de vendas
│   ├── transito.csv           pedidos a caminho (entrada do Agente 01)
│   ├── contagem_fisica_simulada.csv  material do futuro agente de inventário
│   └── gabarito_validacao.md  erros plantados — o agente NUNCA lê este arquivo
├── agentes/
│   ├── agente_01_ruptura.py   Agente 01 (somente biblioteca padrão do Python)
│   ├── agente_02_reposicao.py Agente 02 (somente biblioteca padrão do Python)
│   ├── agente_03_cotacao.py   Agente 03 (somente biblioteca padrão do Python)
│   ├── agente_04_pedidos.py   Agente 04 (somente biblioteca padrão do Python)
│   ├── agente_05_atendimento.py  Agente 05 (somente biblioteca padrão do Python)
│   ├── agente_06_orquestrador.py Agente 06 (somente biblioteca padrão do Python)
│   └── saidas/                relatórios gerados
└── validacao/                 registro honesto dos resultados de cada agente
```

## Como rodar

Pré-requisito: Python 3 (nenhuma dependência externa).

```bash
python3 gerar_dados.py                 # (re)gera o dataset em dados/
python3 agentes/agente_01_ruptura.py   # gera agentes/saidas/relatorio_ruptura.md
python3 agentes/agente_02_reposicao.py # gera agentes/saidas/relatorio_reposicao.md
python3 agentes/agente_03_cotacao.py   # gera agentes/saidas/relatorio_cotacao.md
python3 agentes/agente_04_pedidos.py   # gera agentes/saidas/relatorio_pedidos.md (exige dados/aprovacao_cotacao.csv)
python3 agentes/agente_05_atendimento.py # gera agentes/saidas/relatorio_atendimento.md (exige o relatório do Agente 01)
python3 agentes/agente_06_orquestrador.py # roda os Agentes 01→04 e gera agentes/saidas/relatorio_consolidado.md
```

Opções do agente: `--dados PASTA` (outra pasta de CSVs, usada nos testes de
exceção) e `--saida ARQUIVO`.

## Como a validação funciona

O gerador planta erros de propósito — 8 rupturas, itens abaixo do mínimo,
2 itens parados, 3 sem mínimo cadastrado, 2 fornecedores cronicamente
atrasados, 5 clientes inativos, 2 itens abaixo do custo, 3 divergências de
inventário — e registra tudo no gabarito. Cada agente roda contra a base e o
resultado é conferido item a item contra o gabarito: **alvo é número, não
impressão**. Agente reprovado não avança: corrige-se a regra, nunca o critério.

## Ordem de construção (piloto)

Fundação de Dados → **01 Ruptura e Estoque Mínimo** ✔ → **02 Previsão e
Reposição** ✔ → **03 Cotação** ✔ → **04 Pedidos de Compra** ✔ → **05
Atendimento ao Lojista** ✔ → **06 Gerente Orquestrador** ✔ — **piloto
completo**. Cada agente consome a saída do anterior; a ordem segue as
dependências, não a preferência.

## Limites honestos deste piloto

Dado sintético prova lógica, fluxo e clareza da saída. **Não** prova
integração com ERP de cliente, economia em operação real nem comportamento
com dado real incompleto — essas provas pertencem ao diagnóstico e à
implantação em cada cliente. Sem ERP aqui de propósito: CSV é a "fonte
oficial"; se a regra funciona no dado cru, a integração depois é tradução.

## Publicação

Este projeto vira portfólio (GitHub e LinkedIn) **somente depois de
validado**, na fase de vitrine do plano — primeiro valida, depois publica.

---

*Projeto de Felipe Cassiano Vieira — B2A Agentes de IA. Piloto iniciado em
18/12/2026 a partir do blueprint "Projeto Piloto Distribuidora" e do mapa de
19 agentes da distribuidora (18/12/2026).*
