# Plano: Painel web
**Spec funcional:** specs/wip/painel-web/01-spec-functional.md
**Spec técnica:** specs/wip/painel-web/02-spec-tech.md
**Status:** implementado, em avaliação

## Tarefas

### Backend

- [x] TASK-01: Ambiente simulado: banco próprio, pessoas, chaves, relógio, ações com registro de atividades
  - Spec ref: AC-01, AC-02, AC-06, AC-07
  - Done quando: cada ação passa pela rota da API com o token de quem age e registra requisição, resposta e eventos novos

- [x] TASK-02: Roteiro: 9 cenas em 66 passos, execução individual, esperado e obtido, modo automático com pausa
  - Spec ref: AC-04, AC-05
  - Done quando: o roteiro inteiro chega aos desfechos da demo automática

- [x] TASK-03: Rotas JSON e página (`app.py`, `__main__.py`)
  - Spec ref: todos
  - Done quando: `python -m ref04.painel` sobe em 127.0.0.1:8080

### Frontend

- [x] TASK-04: Telas: roteiro, pessoas, detalhe da operação, cadastro, auditoria, insider, registro de atividades
  - Spec ref: AC-01 a AC-07
  - Done quando: todas as ações têm botão e o detalhe mostra vagas, hashes, IA e linha do tempo

### Testes e documentação

- [x] TASK-05: `tests/test_painel.py` (16 testes) e documentação (README, guia, colinha, capítulo 9, atalho `painel`)
  - Spec ref: todos
  - Done quando: suíte verde e docs atualizados

## Ordem sugerida de implementação
1. TASK-01
2. TASK-02
3. TASK-03
4. TASK-04
5. TASK-05

## Pontos de incerteza técnica
- Decisões tomadas sem consulta: ver `02-spec-tech.md`, "Decisões para avaliação".
