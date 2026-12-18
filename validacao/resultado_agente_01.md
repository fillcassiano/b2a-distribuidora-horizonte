# Resultado da validação — Agente 01 (Ruptura e Estoque Mínimo)

**Data da rodada:** 18/12/2026 · **Base:** dataset sintético gerado por
`gerar_dados.py` (seed 42), histórico de 19/09/2026 a 17/12/2026 ·
**Gabarito:** `dados/gabarito_validacao.md` (o agente não lê o gabarito)

## Cenário principal — dia normal, base íntegra

| Critério do blueprint | Alvo | Resultado real |
|---|---|---|
| Rupturas plantadas encontradas | 8 de 8 (100%) | **8 de 8** ✔ |
| Rupturas inventadas (zerado que não existe) | 0 | **0** ✔ |
| Itens abaixo do mínimo classificados (regra 3) | 8 | **8** ✔ |
| Ruptura com trânsito que cobre → rebaixada + anotada | 1 (ALI-003) | **ALI-003: CRÍTICA → ALTA, anotada** ✔ |
| Abaixo do mínimo com trânsito que cobre → rebaixa | 1 (ALI-019) | **ALI-019: ALTA → MÉDIA, anotada** ✔ |
| Abaixo do mínimo com trânsito que NÃO cobre → mantém | 1 (BEB-007) | **BEB-007 mantido em BAIXA, anotado "sim"** ✔ |
| Parados 60+ dias → "revisar mínimo", sem urgência | 2 (SNA-011, SNA-015) | **2, na lista certa** ✔ |
| Sem mínimo cadastrado → lista à parte, sem alerta | 3 (BEB-013, LIM-002, SNA-009) | **3, na lista certa** ✔ |

Distribuição final do relatório: CRÍTICA 6 · ALTA 4 · MÉDIA 5 · BAIXA 1 ·
revisar mínimo 2 · sem mínimo 3 · total de alertas 16 (8 rupturas + 8 abaixo
do mínimo), sobre 120 itens monitorados.

As 8 rupturas encontradas: ALI-003, ALI-004, ALI-017, LIM-001, LIM-004,
LIM-006, LIM-007 (zerados de giro alto/médio) e SNA-018 (zerado de giro
baixo, MÉDIA pela regra 2). Nenhuma divergência contra o gabarito.

## Cenários de exceção (falha limpa)

| Cenário | Esperado | Resultado real |
|---|---|---|
| Arquivo `transito.csv` ausente | Para, nomeia o arquivo, sem relatório | ✔ Parou (código 2), mensagem nomeou o arquivo, nenhum relatório gerado |
| Estoque negativo (cópia adulterada, BEB-001 = −5) | Para, sinaliza o SKU, sem "corrigir" | ✔ Parou (código 2), mensagem nomeou SKU e campo, nenhum relatório gerado |
| Coluna renomeada (`estoque_atual` → `quantidade_atual`) | Para, nomeia a coluna | ✔ Parou (código 2), mensagem nomeou a coluna, nenhum relatório gerado |

## Critérios universais do piloto

- **Repetibilidade:** duas rodadas seguidas com a mesma entrada produziram
  relatórios byte a byte idênticos ✔. O gerador de dados também é
  reprodutível: 2ª rodada gerou dataset idêntico ✔.
- **Fidelidade ao dado:** todos os números do relatório vêm de estoque.csv,
  vendas.csv e transito.csv; nenhum item fora dos arquivos aparece ✔.
- **Fronteira respeitada:** o relatório não sugere quantidade de compra
  (Agente 02) nem contata fornecedor ✔.

## Veredito

**Agente 01 APROVADO na validação do piloto** — passou em todos os cenários
e critérios acima, sem divergências a corrigir.

## Observações honestas

- Os limiares da regra 3 (cobertura < 3 dias = ALTA; 3–7 = MÉDIA; > 7 =
  BAIXA) são escolha operacional do piloto: a ficha do blueprint manda
  classificar "pela cobertura" sem fixar cortes. Estão documentados no
  código do agente e podem ser ajustados sem mudar o critério de validação.
- A validação prova lógica e fluxo sobre dado sintético. Não prova
  integração com ERP nem comportamento com dado real de cliente — isso é
  etapa do diagnóstico/implantação, como definido no blueprint.
