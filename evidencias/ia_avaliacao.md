# Avaliação do classificador de risco (lr, calibração isotonic)

Dados: `solicitacoes_42.jsonl` (seed 42). Holdout: 2021 solicitações.

| Métrica | Valor |
|---|---|
| F1 nível 1 | 0.9199 |
| F1 nível 2 | 0.8948 |
| F1 nível 3 | 0.9067 |
| F1 macro | 0.9072 |
| Brier (multiclasse) | 0.1705 |
| ECE (10 faixas) | 0.0723 |
| Acurácia do piso sozinho | 0.7472 |
| Acurácia de max(piso, IA) | 0.9045 |
| Taxa de elevação | 21.9% |
| Precisão das elevações | 89.8% |
| Recall das elevações | 77.9% |
| Violações do piso | 0 |

Elevações: 511 necessárias; 398 corretas, 45 indevidas, 113 omitidas.

Distribuição dos níveis finais: 516 nível 1, 907 nível 2, 598 nível 3.

Custo em aprovações: piso médio 1.80, max(piso, IA) médio 2.04, extras por solicitação 0.24, extras no holdout 485.

A IA só eleva o nível, então o custo extra em aprovações é o preço de reduzir risco, não um efeito colateral.

Brier na validação por método de calibração: {'sigmoid': 0.177, 'isotonic': 0.1735}.

Matriz de confusão (linhas: rótulo; colunas: sugestão; níveis 1, 2, 3):

      448     10      0
       68    821     39
        0     76    559
