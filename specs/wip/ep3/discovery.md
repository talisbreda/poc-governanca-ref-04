# Discovery: EP3, Desenvolvimento e Validação
**Data:** 2026-10-25

## Problema
Levar a PoC a "funcional nos componentes principais" (expectativa da EP3) e fechar as lacunas apontadas na EP2 e na apresentação intermediária. Blocos, em ordem de prioridade:

**P1**
1. **Catálogo de operações críticas** (feedback do professor na apresentação intermediária): especificar quais operações do REF são críticas, com que nível de criticidade, qual quórum e por quê (impacto sobre direitos, reversibilidade, competência do oficial sem decisão judicial). Vira a política versionada `piso-v2` e é a base do quórum 3 e do gerador de solicitações.
2. **Correção dos achados da EP2 e quórum 3:**
   - regra de independência entre aprovadores: **quórum 2 = oficial e substituto da serventia titular (papéis distintos); quórum 3 = os dois mais um `corregedor`, papel externo à hierarquia da serventia**;
   - **cadastro governado de aprovadores**: cadastrar aprovador passa a ser operação crítica, com quórum de aprovadores já existentes, envelope assinado e evento no ledger; os primeiros aprovadores vêm de um arquivo de bootstrap na implantação;
   - consultas de operação, auditoria e exportação passam a exigir autenticação, com a visão de auditoria restrita por papel;
   - `ref_alvo` passa a ser HMAC com chave do serviço (hoje é hash sem segredo, reversível por força bruta).
3. **Árvore de Merkle, checkpoints assinados exportados para fora do banco e provas de inclusão**; o verificador passa a detectar truncamento.

**P2**
4. **Gerador de solicitações com seed** sobre atos do snapshot, com rótulo latente separado do piso: o piso usa só atributos verificados (tipo de operação e campos), e o rótulo vem de uma função latente diferente, com sinais de contexto e ruído, que nunca fica abaixo do piso.
5. **Classificador calibrado** (regressão logística como baseline; gradient boosting se houver tempo) com `CalibratedClassifierCV`, integrado como quórum final = máximo entre piso e sugestão, com explicação por regras e atributos.

**P3**
6. **Primeiras métricas:** sobrecarga por quórum (1, 2, 3) e custo da verificação em função do tamanho do ledger.

**P4**
7. **Snapshot real da API do REF** (depende do token no `.env`).

Ao final: relatório da EP3 (cumulativo) e demo atualizados.

## Usuários e Benefício
- **Auditor:** prova que um evento está no ledger e que nada foi removido do final, sem confiar no operador do banco (hoje o truncamento passa como íntegro).
- **Aprovadores e serventia:** um insider sozinho, mesmo oficial, não fecha mais um quórum; dados pessoais deixam de ficar expostos em consultas sem autenticação e no pseudônimo reversível.
- **Operador da política:** operações que as regras fixas subprotegem (horário atípico, volume anômalo, histórico de rejeições) recebem quórum maior, nunca menor.
- **Avaliadores da disciplina:** definição explícita das operações críticas e números objetivos de custo e eficácia, exigidos no relatório da EP3.

## Critério de Sucesso
| Bloco | Critério |
|---|---|
| Operações críticas | Catálogo documentado (operação, criticidade, quórum, justificativa) e aplicado na política versionada; cada linha do catálogo com ao menos um teste |
| Achados e quórum 3 | Oficial sozinho não fecha quórum ≥ 2 (0 sucessos nos testes adversariais); consultas sem token retornam 401; `ref_alvo` não recalculável sem a chave do serviço; quórum 3 executa só com 3 aprovações válidas, incluindo o corregedor |
| Merkle | 100% de truncamentos, edições, remoções e reordenações injetados detectados; prova de inclusão válida para todo evento; checkpoint verificável offline |
| Classificador | F1 por classe, Brier e ECE reportados em holdout; 0 violações do piso (RS04); explicação do quórum por regras e atributos |
| Métricas | Latência p50/p95 para quórum 1, 2 e 3; tempo de verificação em função do número de eventos |
| Geral | Suíte inteira passando; demo e relatório da EP3 atualizados |

## Fora do Escopo
- **EP4:** manipulação adversarial dos atributos declarados (RIA02) e análise completa do ganho sobre o piso (RIA03); visualização da cadeia (Graphviz) e visões com interface (continuam em JSON).
- **Extensões fora da PoC:** escrita na API real do REF (`ExecutorApiRef` segue testado só com mock); TSA RFC 3161; Keycloak, OPA, Temporal; HSM.
- **Fora da PoC:** federação real entre nós e consenso distribuído.
- **Fora desta entrega:** implementar novos tipos de operação além de retificação e cancelamento. O catálogo classifica todas as operações críticas do REF (averbações sensíveis, liberação de dados restritos etc.), mas só as duas existentes são implementadas; as demais ficam documentadas como cobertas pelo desenho.

## Riscos e Dependências
- **Prazo:** cerca de uma semana (vencimento derivado: 01/11, confirmar no Moodle). Se apertar, caem P3 e P4; P2 entra com escopo mínimo (só regressão logística calibrada).
- **Dependência em cadeia:** o catálogo de operações críticas alimenta política, quórum 3 e gerador; sai primeiro.
- **Insumos do aluno:** `openapi.json` exportado da API do REF (para ancorar o catálogo nos tipos de ato reais e checar se existe papel de supervisão) e token no `.env` (para P4).
- **Classificador sem ganho sobre o piso:** reportar como resultado.
- **Coexistência de versões de política:** eventos antigos citam `piso-v1`; verificador e reconstrução de estado precisam aceitar as duas versões.
- **Mudança de comportamento existente:** cadastro de aprovadores, autenticação das leituras e `ref_alvo` alteram fluxo já testado; a suíte atual (27 testes) protege contra regressões e precisa ser ajustada onde o comportamento muda de propósito.

## Notas para relatório e apresentações
- **Quórum 3 com corregedor é um controle proposto, não algo que existe hoje no REF.** A exclusividade do REF é sobre quem escreve no ato: a escrita continua só com a serventia titular (token dela, no executor); o corregedor apenas autoriza no gateway, que fica na frente do REF, sem exigir mudança na API. Pela Lei 6.015/73, art. 110 (redação da Lei 13.484/2017), a retificação administrativa é feita pelo próprio oficial, sem autorização judicial nem do Ministério Público (conferir o texto vigente): o co-aprovador externo é um controle **mais forte que o mínimo legal**, aplicado só ao nível mais crítico do catálogo. A independência é proporcional à criticidade: dentro da serventia no nível 2, fora da hierarquia dela no nível 3.
- **Feedback da apresentação intermediária:** o professor pediu que fique especificado o que são as "operações críticas". O catálogo deve aparecer com destaque no relatório da EP3 e nas próximas apresentações.
