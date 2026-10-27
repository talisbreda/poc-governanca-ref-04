# Avaliação do classificador de risco (lr, calibração isotonic)

Dados: `solicitacoes_42.jsonl` (seed 42). Holdout: 981 solicitações.

| Métrica | Valor |
|---|---|
| F1 nível 1 | 0.9137 |
| F1 nível 2 | 0.9005 |
| F1 nível 3 | 0.9058 |
| F1 macro | 0.9067 |
| Brier (multiclasse) | 0.1625 |
| ECE (10 faixas) | 0.0608 |
| Acurácia do piso sozinho | 0.7492 |
| Acurácia de max(piso, IA) | 0.9052 |
| Violações do piso | 0 |

Elevações: 246 necessárias; 177 corretas, 8 indevidas, 69 omitidas.

Brier na validação por método de calibração: {'sigmoid': 0.1841, 'isotonic': 0.1808}.

Matriz de confusão (linhas: rótulo; colunas: sugestão; níveis 1, 2, 3):

      217      6      0
       35    421      5
        0     47    250
