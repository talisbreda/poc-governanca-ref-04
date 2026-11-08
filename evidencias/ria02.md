# RIA02: manipulação dos sinais calculados

Modelo `f625f69cf2ea319c`, dados `solicitacoes_42.jsonl`, seed 42, holdout com 2021 solicitações.

| Cenário | Taxa de elevação | Delta | Nível final médio | Casos afetados | Elevações perdidas | Violações do piso |
|---|---|---|---|---|---|---|
| linha de base | 21.9% | 0,00 | 2.04 | 0 | 0 | 0 |
| horario_comercial | 16.6% | -5.3% | 1.98 | 120 | 87 | 0 |
| volume_dividido | 17.3% | -4.7% | 1.99 | 106 | 65 | 0 |
| outro_escrevente | 21.7% | -0.2% | 2.04 | 10 | 2 | 0 |
| combinado | 12.2% | -9.7% | 1.93 | 219 | 154 | 0 |

## Leitura

O ataque consegue, no máximo, evitar elevações. Ele não fura o piso, porque o nível final é max(piso, sugestão). A coluna de violações do piso deve ser zero em todos os cenários.

O cenário outro_escrevente exige a cooperação de um escrevente, porque o papel do solicitante vem do token verificado. Não é falsificação de atributo, é conluio com alguém de menor risco.

## Limitações

- O rótulo latente do gerador é uma referência sintética; ele não é verdade sobre o mundo.
- O cenário outro_escrevente exige a cooperação de um escrevente, porque o papel vem do token verificado.
- O ataque consegue evitar elevações, mas não furar o piso: o nível final é max(piso, sugestão).
- O resultado depende do modelo único da EP4, treinado com 10.000 solicitações e seed 42.
