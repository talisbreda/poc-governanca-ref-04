# Spec Funcional: EP3, Desenvolvimento e Validação
**Versão:** 1.0
**Status:** in progress
**Discovery:** specs/wip/ep3/discovery.md

## Contexto
A EP3 espera a PoC funcional nos componentes principais. Ao fim da EP2, o núcleo (aprovação assinada vinculada ao conteúdo, execução atômica, ledger com hash chain, verificador) está pronto, mas restam lacunas:

- o professor pediu, na apresentação intermediária, que fique especificado **o que são as operações críticas**;
- a revisão da EP2 encontrou três achados: um oficial sozinho fecha quórum 2 cadastrando um aprovador fictício; as consultas não exigem autenticação; o pseudônimo do ato (`ref_alvo`) é reversível;
- o quórum 3 e a regra de independência entre aprovadores não existem;
- o truncamento do final do ledger não é detectado (faltam Merkle e checkpoints);
- o componente de IA ainda não existe, e nenhuma métrica de custo foi medida.

## Usuários e Benefício
- **Auditor:** prova que um evento está no ledger e que nada foi removido do final, sem confiar no operador do banco.
- **Aprovadores e serventia:** um insider sozinho, mesmo oficial, não fecha quórum; dados pessoais deixam de ficar expostos.
- **Operador da política:** operações subprotegidas pelas regras fixas recebem nível maior, nunca menor.
- **Avaliadores:** definição explícita das operações críticas e métricas objetivas.

## Catálogo de Operações Críticas (proposta)
Critérios de classificação: **(a)** impacto sobre direitos (identidade civil, filiação, existência do ato); **(b)** reversibilidade; **(c)** se, no mundo real, o oficial pode praticar o ato sozinho (retificação administrativa, Lei 6.015/73, art. 110) ou se o efeito é comparável ao de uma decisão judicial.

| Código | Operação | Nível | Aprovação exigida | Justificativa | Na PoC |
|---|---|---|---|---|---|
| OP-01 | Retificação de atributo não identificador (naturalidade, hora e tipo de parto, demais dados do ato) | 1 | 1 aprovador (oficial ou substituto) da serventia titular | erro material sem efeito sobre identidade | implementada |
| OP-02 | Retificação de atributo de identidade (nome, sexo, data de nascimento, CPF) | 2 | oficial **e** substituto da titular | altera a identidade civil | implementada |
| OP-03 | Retificação de filiação (dados de genitor, filiação) | 3 | oficial, substituto e **corregedor** | altera vínculo de parentesco, com efeitos de família e sucessão | implementada |
| OP-04 | Cancelamento de ato (exclusão lógica) | 3 | oficial, substituto e corregedor | extingue os efeitos do registro; reversão difícil | implementada |
| OP-05 | Cadastro de aprovador | 3 | oficial e substituto da serventia do novo aprovador e corregedor | define quem aprova; burlá-lo anula todo o quórum | implementada |
| OP-06 | Averbação de reconhecimento de paternidade ou maternidade | 3 | oficial, substituto e corregedor | cria vínculo de filiação | só no catálogo |
| OP-07 | Averbação de alteração de prenome e gênero | 2 | oficial e substituto | altera identidade; dado sensível | só no catálogo |
| OP-08 | Averbação de divórcio ou separação | 2 | oficial e substituto | altera estado civil | só no catálogo |
| OP-09 | Liberação de certidão de inteiro teor com dados restritos (adoção, alteração de gênero) | 2 | oficial e substituto | expõe dados pessoais protegidos | só no catálogo |

Uma retificação que altera campos de níveis diferentes recebe o **maior** nível entre eles. O quórum 3 com corregedor é um **controle proposto**, mais forte que o mínimo legal; a escrita no ato continua exclusiva da serventia titular.

## Comportamento Esperado

### Bloco 1: Política por catálogo (`piso-v2`)

**Fluxo: classificação de uma solicitação**
DADO um ato da serventia S no registro local
QUANDO um solicitante de S pede uma retificação ou cancelamento
ENTÃO o sistema identifica a operação do catálogo (OP-01 a OP-04), atribui o nível do piso e registra em `operacao_criada` o código da operação, o nível, a composição de aprovação exigida, as regras acionadas e a versão `piso-v2`

**Fluxo: retificação com campos de níveis diferentes**
DADO uma retificação que altera naturalidade (nível 1) e nome (nível 2)
QUANDO a operação é criada
ENTÃO o nível do piso é 2 e as duas regras aparecem na justificativa

**Fluxo: operações antigas**
DADO eventos gravados sob `piso-v1`
QUANDO o ledger é verificado ou uma operação antiga é reconstruída
ENTÃO a verificação e a reconstrução funcionam como antes, e operações pendentes da `piso-v1` seguem as regras com que foram criadas

### Bloco 2: Independência entre aprovadores e quórum 3

**Fluxo: nível 1**
DADO uma operação de nível 1 sobre ato da serventia S
QUANDO um oficial ou substituto de S aprova
ENTÃO o quórum é atingido; uma aprovação de aprovador de outra serventia é bloqueada

**Fluxo: nível 2**
DADO uma operação de nível 2 sobre ato de S
QUANDO o oficial e um substituto de S aprovam
ENTÃO o quórum é atingido; uma segunda aprovação do mesmo papel (dois substitutos) é bloqueada

**Fluxo: nível 3**
DADO uma operação de nível 3 sobre ato de S
QUANDO o oficial de S, um substituto de S e um corregedor aprovam
ENTÃO o quórum é atingido; sem o corregedor a execução é negada; o corregedor não aprova operações de nível 1 ou 2

**Fluxo: solicitante de outra serventia**
DADO um usuário cujo token indica a serventia T
QUANDO ele pede uma operação sobre ato da serventia S (S diferente de T)
ENTÃO o pedido é bloqueado

### Bloco 3: Cadastro governado de aprovadores

**Fluxo: bootstrap**
DADO um banco sem aprovadores e um arquivo de bootstrap com os aprovadores iniciais
QUANDO o sistema é implantado
ENTÃO os aprovadores do arquivo são cadastrados, cada um com evento `aprovador_registrado` de origem `bootstrap`; uma segunda implantação não duplica nada

**Fluxo: cadastro com endossos**
DADO os dados de um novo aprovador da serventia S
QUANDO o pedido de cadastro chega com endossos assinados (na CLI de cada endossante) do oficial de S, de um substituto de S e de um corregedor, todos sobre o hash dos dados do novo aprovador
ENTÃO o aprovador é cadastrado e o evento registra os endossos

**Fluxo: oficial tenta cadastrar sozinho**
DADO um oficial mal-intencionado
QUANDO ele tenta cadastrar um aprovador com endosso só dele, ou com endossos insuficientes
ENTÃO o cadastro é bloqueado e a tentativa fica registrada no ledger

### Bloco 4: Consultas autenticadas

**Fluxo: consulta de operação**
DADO uma operação sobre ato da serventia S
QUANDO alguém consulta a operação
ENTÃO sem token a resposta é 401; com token de outra serventia (que não seja corregedor) é 403; usuários de S e corregedores recebem a visão operacional

**Fluxo: auditoria**
DADO uma operação com eventos no ledger
QUANDO alguém pede a visão de auditoria da operação
ENTÃO só oficial e corregedor são atendidos; os demais recebem 403

**Fluxo: exportação pública do ledger**
DADO o ledger com eventos (só hashes e metadados, sem dados pessoais)
QUANDO qualquer pessoa pede a exportação do ledger e os checkpoints
ENTÃO recebe os eventos, os checkpoints e a chave pública do serviço, sem autenticação, para verificação independente

### Bloco 5: Pseudônimo do ato

**Fluxo: `ref_alvo`**
DADO uma operação sobre a matrícula M
QUANDO o evento `operacao_criada` é gravado
ENTÃO `ref_alvo` é um HMAC de M com chave do serviço: igual para a mesma matrícula, mas impossível de recalcular a partir de M sem a chave

### Bloco 6: Merkle, checkpoints e provas de inclusão

**Fluxo: emissão de checkpoint**
DADO o ledger com N eventos
QUANDO uma operação termina (executada, recusada ou expirada), ou um checkpoint é pedido sob demanda
ENTÃO o serviço calcula a raiz de Merkle dos N eventos, assina um checkpoint (tamanho, raiz, hash do último evento, instante) e o grava em arquivo fora do banco

**Fluxo: prova de inclusão**
DADO um checkpoint de tamanho N e um evento de posição k menor ou igual a N
QUANDO o auditor pede a prova de inclusão do evento k
ENTÃO recebe o caminho de auditoria e consegue verificar, só com o evento, a prova e o checkpoint, que o evento pertence à árvore

**Fluxo: detecção de truncamento**
DADO checkpoints guardados fora do banco
QUANDO um superusuário remove os últimos eventos do ledger
ENTÃO o verificador, com o ledger exportado e os checkpoints, aponta truncamento

### Bloco 7: Gerador de solicitações e classificador

**Fluxo: geração**
DADO uma seed e uma quantidade
QUANDO o gerador é executado sobre os atos do snapshot
ENTÃO produz um conjunto de solicitações com atributos verificados, sinais contextuais (horário, volume recente do solicitante, rejeições anteriores, conflitos da pessoa) e rótulo de nível vindo da função latente, com divisão em treino, validação e holdout

**Fluxo: treino e avaliação**
DADO o conjunto gerado
QUANDO o classificador é treinado
ENTÃO o relatório de avaliação no holdout traz F1 por classe e macro, Brier, ECE e diagrama de confiabilidade

**Fluxo: sugestão integrada**
DADO um modelo treinado disponível para o serviço
QUANDO uma operação é criada
ENTÃO o nível final é o maior entre piso e sugestão; o evento registra versão do modelo, sugestão, probabilidades e explicação (regras do piso e atributos que mais contribuíram); a composição de aprovação segue o nível final

**Fluxo: sem modelo**
DADO que não há modelo disponível
QUANDO uma operação é criada
ENTÃO vale só o piso e o evento registra que a IA não foi aplicada

### Bloco 8: Métricas

**Fluxo: sobrecarga e verificação**
DADO o ambiente da PoC
QUANDO o script de métricas é executado
ENTÃO produz latência p50 e p95 da criação à execução por nível (1, 2, 3), eventos e bytes por operação, e tempo de verificação e tamanho de prova para ledgers de tamanhos crescentes

### Bloco 9: Snapshot real (P4)

**Fluxo: captura**
DADO o token da serventia no `.env`
QUANDO o script de snapshot é executado
ENTÃO os atos do tenant são salvos em `dados/snapshot_ref.json`, ou o resultado (por exemplo, tenant vazio) fica documentado

## Contrato de Interface
- Input (criação de operação): `{ tipo_operacao, matricula, alteracoes, finalidade, justificativa }`, como hoje; o token passa a trazer `serventia`
- Output (visão operacional): campos atuais mais `codigo_operacao: str — OP-xx`, `nivel_piso: int`, `nivel_final: int`, `composicao_exigida: list — papéis exigidos`, `ia: obj | null — versão, sugestão, probabilidades, explicação`
- Input (cadastro de aprovador): `{ aprovador: { id, nome, papel, serventia, chave_publica }, endossos: [ { envelope, assinatura } ] }`
- Output (checkpoint): `{ tamanho: int, raiz: str, hash_ultimo_evento: str, emitido_em: str, assinatura: str }`
- Output (prova de inclusão): `{ seq: int, tamanho: int, caminho: list[str] }`
- CLI do aprovador: comandos atuais passam a usar token; novo comando de endosso de cadastro
- Verificador: aceita também um arquivo de checkpoints e verifica provas de inclusão
- Erros tratados: bloqueios de governança continuam como HTTP 409 com motivo e registro no ledger (novos motivos: `serventia_nao_titular`, `papel_ja_representado`, `corregedor_exigido`, `endossos_insuficientes`, `solicitante_fora_da_serventia`); falta de token é 401; papel sem acesso é 403; checkpoint ou prova inválidos são reportados pelo verificador

## Casos de Borda
- [ ] Serventia sem substituto cadastrado: operação de nível 2 ou 3 nunca atinge quórum (expira no prazo)
- [ ] Aprovador desativado entre a aprovação e a execução: a aprovação deixa de contar
- [ ] Mesma pessoa com dois cadastros (ex.: corregedor e oficial): não é detectável pelo sistema; risco declarado
- [ ] Ledger vazio: checkpoint de tamanho 0 com raiz definida
- [ ] Eventos gravados depois do último checkpoint: truncamento deles não é detectado (janela declarada)
- [ ] Diretório de checkpoints indisponível: a operação não falha, mas o problema é registrado em log de erro
- [ ] Arquivo de modelo ausente ou corrompido: só o piso, com aviso em log
- [ ] IA sugere nível 3 para uma OP-01: passa a exigir corregedor
- [ ] Endosso válido apresentado duas vezes no mesmo pedido: conta uma vez
- [ ] Operação pendente criada sob `piso-v1`: segue as regras da v1

## Critérios de Aceite

**Catálogo e política**
- [ ] AC-01: Catálogo documentado em `docs/` com OP-01 a OP-09, nível, aprovação exigida, justificativa e situação na PoC
- [ ] AC-02: `piso-v2` classifica: naturalidade → OP-01 nível 1; nome → OP-02 nível 2; dado de genitor → OP-03 nível 3; cancelamento → OP-04 nível 3; campos mistos → maior nível
- [ ] AC-03: `operacao_criada` registra código da operação, nível, composição exigida, regras e `piso-v2`
- [ ] AC-04: Ledgers com eventos `piso-v1` continuam verificáveis e reconstruíveis

**Independência e quórum 3**
- [ ] AC-05: Nível 1 executa com oficial ou substituto da titular; aprovador de outra serventia é bloqueado (`serventia_nao_titular`)
- [ ] AC-06: Nível 2 exige oficial e substituto da titular; segundo aprovador do mesmo papel é bloqueado (`papel_ja_representado`)
- [ ] AC-07: Nível 3 só executa com oficial, substituto e corregedor; corregedor em operação de nível 1 ou 2 é bloqueado
- [ ] AC-08: Solicitante de outra serventia é bloqueado (`solicitante_fora_da_serventia`)

**Cadastro governado**
- [ ] AC-09: Bootstrap cadastra os aprovadores do arquivo uma única vez, com eventos de origem `bootstrap`
- [ ] AC-10: Oficial sozinho, ou com endossos insuficientes, não cadastra aprovador (0 sucessos nos testes adversariais); a tentativa é registrada
- [ ] AC-11: Cadastro com endossos válidos do oficial e substituto da serventia e de um corregedor é efetivado, com os endossos no evento
- [ ] AC-12: Endosso reutilizado, sobre outros dados ou expirado é rejeitado
- [ ] AC-13: Corregedores só entram via bootstrap; cadastro de corregedor pela API é bloqueado

**Consultas autenticadas**
- [ ] AC-14: Consulta de operação sem token retorna 401; token de outra serventia (não corregedor) retorna 403
- [ ] AC-15: Visão de auditoria só para oficial e corregedor (demais recebem 403); exportação do ledger e dos checkpoints é pública e não contém dados pessoais
- [ ] AC-16: CLI do aprovador revisa, aprova e endossa usando token

**Pseudônimo**
- [ ] AC-17: `ref_alvo` é HMAC com chave do serviço: estável por matrícula e diferente do hash sem chave

**Merkle e checkpoints**
- [ ] AC-18: Checkpoint assinado emitido ao fim de cada operação e sob demanda, gravado em arquivo fora do banco e consultável pela API
- [ ] AC-19: Prova de inclusão válida para todo evento em relação a um checkpoint, verificável pelo verificador
- [ ] AC-20: Verificador detecta 100% de edição, remoção, reordenação e truncamento injetados nos testes
- [ ] AC-21: Checkpoint com assinatura inválida ou raiz divergente é apontado pelo verificador

**Gerador e classificador**
- [ ] AC-22: Mesma seed gera conjunto idêntico; seeds diferentes geram conjuntos diferentes
- [ ] AC-23: Rótulo nunca abaixo do piso; proporção de casos com rótulo acima do piso é reportada
- [ ] AC-24: Treino, validação e holdout sem sobreposição, divididos com seed
- [ ] AC-25: Relatório no holdout com F1 por classe e macro, Brier, ECE (10 faixas) e diagrama de confiabilidade, salvo em `evidencias/`
- [ ] AC-26: Nível final = max(piso, sugestão); 0 casos com nível final abaixo do piso nos testes (RS04)
- [ ] AC-27: `operacao_criada` registra versão do modelo, sugestão, probabilidades e explicação; sem modelo, registra que a IA não foi aplicada
- [ ] AC-28: O classificador usa só atributos verificados e sinais calculados pelo sistema; finalidade e justificativa não entram

**Métricas**
- [ ] AC-29: Latência p50/p95 da criação à execução por nível (1, 2, 3) e eventos e bytes por operação, salvos em `evidencias/`
- [ ] AC-30: Tempo de verificação e tamanho de prova para ledgers de 100, 1.000 e 10.000 eventos, salvos em `evidencias/`

**Snapshot real (P4)**
- [ ] AC-31: Com token válido, `dados/snapshot_ref.json` é gerado, ou o resultado da tentativa é documentado

**Geral**
- [ ] AC-32: Suíte completa passando; demo automática, roteiro ao vivo e relatório da EP3 atualizados

## Fora do Escopo
- **EP4:** manipulação adversarial dos atributos declarados (RIA02) e análise completa do ganho sobre o piso (RIA03); visualização da cadeia e visões com interface.
- **Extensões:** escrita na API real do REF; TSA RFC 3161; Keycloak, OPA, Temporal; HSM.
- **Fora da PoC:** federação real e consenso distribuído.
- **Fora desta entrega:** implementar OP-06 a OP-09 (só no catálogo); provas de consistência entre checkpoints no formato do RFC 6962 (o verificador recalcula a árvore inteira); cadastro de novos corregedores e de novas serventias pela API (só bootstrap).

## Decisões (dúvidas resolvidas na aprovação, em 2026-10-25)
1. Filiação (OP-03) e cancelamento (OP-04) sobem para nível 3; OP-06 a OP-09 com os níveis da tabela.
2. `openapi.json` ainda não disponível: OP-06 a OP-09 ficam com nomes genéricos até o aluno fornecer o arquivo.
3. Cadastro de aprovador é nível 3; corregedores e novas serventias só via bootstrap.
4. Exportação do ledger e dos checkpoints é pública; a visão de auditoria segue restrita a oficial e corregedor.
5. O classificador não usa atributos declarados; o RIA02 da EP4 mede que a manipulação deles tem efeito nulo.
6. Checkpoint ao fim de cada operação e sob demanda.
7. Prazo da EP3: 01/11 (derivado da cadência; confirmar no Moodle).
