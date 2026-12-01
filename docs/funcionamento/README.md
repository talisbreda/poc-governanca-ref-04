# Funcionamento do sistema REF-04

Explicação completa de como o gateway de governança funciona por dentro: quem participa, que dados existem, como uma operação nasce, é aprovada e executada, como as evidências são produzidas e verificadas, como a IA entra na decisão e quais garantias e limites resultam disso.

O documento 0 situa o sistema: o que é o REF, qual problema existe nele e que lacuna a PoC preenche. Os demais descrevem o **como**.

Os documentos refletem o código em 07/11/2026, com o modelo de risco `f625f69cf2ea319c`. Cada seção aponta o arquivo e a função em que o comportamento está implementado.

## Roteiro de leitura

| # | Documento | O que explica |
|---|---|---|
| 0 | [Contexto: o REF, o problema e a lacuna](00-contexto.md) | registro civil, o que o REF faz, por que uma credencial única é um risco, onde a REF-04 entra e por que existe o registrador externo |
| 1 | [Visão geral e arquitetura](01-visao-geral.md) | atores, componentes, tabelas, fronteiras de confiança e o caminho de uma operação de ponta a ponta |
| 2 | [Identidade, papéis e cadastro de aprovadores](02-identidade-e-aprovadores.md) | token, serventia, quem pode o quê, bootstrap e cadastro governado por endossos |
| 3 | [Política: catálogo, níveis e vagas](03-politica-e-vagas.md) | como uma solicitação é reconhecida no catálogo de operações críticas e vira um nível e uma composição de aprovadores |
| 4 | [Ciclo de vida da operação](04-ciclo-de-vida.md) | criação, alteração, decisão, execução, expiração, estados e todos os motivos de bloqueio |
| 5 | [Aprovação assinada e vínculo ao conteúdo](05-aprovacao-assinada.md) | JSON canônico, hashes, envelope, CLI do aprovador e as defesas contra TOCTOU e replay |
| 6 | [Ledger, Merkle, checkpoints e verificação](06-ledger-e-verificacao.md) | estrutura dos eventos, hash chain, árvore de Merkle, checkpoints, provas, verificador e visualização |
| 7 | [Componente de IA](07-ia.md) | dados sintéticos, função latente, treino calibrado, assinatura do modelo, integração e resistência à manipulação dos sinais |
| 8 | [Dados, registro local e integração com o REF](08-dados-e-ref.md) | formato dos atos, caminhos de campo, carga, conflitos, executores e snapshot real |
| 9 | [Implantação, operação e avaliação](09-implantacao-e-avaliacao.md) | Compose, chaves e arquivos, variáveis, scripts, demo, testes e runner de avaliação |
| 10 | [Garantias, ameaças e limites](10-garantias-e-limites.md) | o que cada mecanismo garante, contra quem, e o que continua exposto |

Para quem tem pouco tempo: leia o 0 e o 1, depois o 4, e consulte os demais quando precisar do detalhe.

## Documentos relacionados

- `docs/operacoes-criticas.md`: o catálogo das nove operações críticas, com os critérios de classificação.
- `docs/metodologia-avaliacao.md`: modelo de ameaça e catálogo de 37 falhas, ataques e riscos aceitos.
- `docs/fluxo-do-codigo.md`: guia curto do fluxo, para estudo antes de apresentações.
- `docs/guia-da-demo.md` e `docs/comandos-da-demo.md`: roteiro da demonstração ao vivo.
