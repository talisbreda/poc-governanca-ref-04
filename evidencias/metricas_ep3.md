# Métricas da EP3

Medido em 2026-10-27T02:38:04.294448Z, em processo (sem rede), 30 operações por nível.

## Sobrecarga por nível (RNF02)

| Nível | Aprovações | p50 (ms) | p95 (ms) | Eventos por operação | Bytes por operação |
|---|---|---|---|---|---|
| 1 | 1 | 75.36 | 97.28 | 3.0 | 2972 |
| 2 | 2 | 119.36 | 144.48 | 4.0 | 4032 |
| 3 | 3 | 151.24 | 172.13 | 5.0 | 5191 |

Inclui a emissão do checkpoint ao fim de cada operação; o ledger terminou com 363 eventos.

## Custo da verificação (RF06)

| Eventos | Verificação completa (ms) | Raiz de Merkle (ms) | Prova (hashes) | Prova (bytes) | Verificar prova (ms) |
|---|---|---|---|---|---|
| 100 | 21.3 | 0.16 | 7 | 224 | 0.0093 |
| 1.000 | 211.9 | 1.51 | 10 | 320 | 0.0124 |
| 10.000 | 2119.0 | 14.97 | 14 | 448 | 0.0167 |
