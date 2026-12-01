# 4. Ciclo de vida da operação

## 4.1 Estados e transições

O estado de uma operação **não é guardado**: `Operacao.reconstruir` (`operacao.py`) aplica, em ordem, os eventos do ledger daquela operação a uma máquina de estados (`transitions`).

```
                    aprovar (quórum incompleto)
                 ┌──────────────┐
                 ▼              │
   criada ──aprovar──▶ em_aprovacao ──aprovar (quórum completo)──▶ aprovada ──executar──▶ executada
     ▲  │                 │  │                                       │  │
     │  │ aprovar (quórum completo de uma vez, ex.: nível 1) ────────┘  │
     │  │                 │  │                                          │
     └──┴── alterar ──────┘  └──────── alterar ◀──────────────────────┘
   (de criada, em_aprovacao ou aprovada, volta para criada e zera as aprovações)

   de qualquer estado não terminal:  recusar ──▶ recusada      expirar ──▶ expirada
```

| Evento no ledger | Efeito na reconstrução |
|---|---|
| `operacao_criada` | carrega hashes, política, vagas, prazo, solicitante, IA |
| `conteudo_alterado` | troca o hash atual, **zera as aprovações**, volta para `criada` |
| `aprovacao_registrada` | conta a aprovação só se o envelope assina o hash atual; transição `aprovar` |
| `recusa_registrada` | `recusada` (terminal) |
| `operacao_executada` | `executada` (terminal) |
| `operacao_expirada` | `expirada` (terminal) |
| `tentativa_bloqueada` | não muda o estado; entra na contagem de bloqueios |

Estados não terminais: `criada`, `em_aprovacao`, `aprovada`. Terminais: `executada`, `recusada`, `expirada`.

Se um evento `operacao_criada` não tiver algum campo obrigatório da política atual (`CAMPOS_OPERACAO_CRIADA`), a reconstrução falha e a operação é tratada como inexistente (404).

## 4.2 Criação (`POST /operacoes`, `Servico._criar_operacao`)

Entrada (`SolicitacaoEntrada`): `tipo_operacao` (`retificacao` ou `cancelamento`), `matricula`, `alteracoes` (lista de `{campo, valor_novo}`; obrigatória na retificação, proibida no cancelamento), `finalidade` e `justificativa` (texto livre, declarados). `valor_novo` aceita texto, inteiro, booleano ou nulo, nunca ponto flutuante.

Passos:
1. **Papel do solicitante** precisa estar em `PAPEIS_SOLICITANTES` → senão `papel_nao_pode_solicitar`.
2. **Gera o `id_operacao`** (UUID4) e monta o conteúdo:
   ```json
   {"versao": 1, "id_operacao": "...", "tipo_operacao": "retificacao", "matricula": "...",
    "alteracoes": [{"campo": "registrado.naturalidade", "valor_novo": "Florianopolis/SC"}],
    "finalidade": "...", "justificativa": "...", "solicitante_id": "carla"}
   ```
   O id dentro do conteúdo faz o hash ser único por operação: duas operações com o mesmo pedido têm hashes diferentes.
3. **Ensaio** (`_alvo_valido`): lê o ato pelo executor (404 se não existir) e aplica a operação numa **cópia** (`registro.aplicar`). Campo inexistente, participante não encontrado, ato já cancelado → `operacao_invalida`.
4. **Serventia**: a serventia do token precisa ser igual a `id_serventia` do ato → senão `solicitante_fora_da_serventia`.
5. **Classificação** pelo catálogo (documento 3).
6. **IA**: com modelo, calcula os sinais e pede a sugestão (documento 7); `nivel_final = max(piso, sugestão)`.
7. **Vagas** do nível final, `quorum_exigido`, `papeis_permitidos`, `serventia_titular`.
8. **Exceção de quórum**: consulta os aprovadores ativos do papel do solicitante na serventia do ato e decide se ele pode ocupar a vaga do próprio papel (documento 3, seção 3.8). Quando sim, acrescenta uma linha à justificativa do quórum.
9. **Transação**: insere o conteúdo em `solicitacoes` e anexa `operacao_criada` com:
   `hash_solicitacao`, `hash_alvo`, `ref_alvo` (HMAC da matrícula), `tipo_operacao`, `campos`, `solicitante_id`, `solicitante_papel`, `prazo` (agora + 7 dias), `versao_politica`, `codigo_operacao`, `nivel_piso`, `nivel_final`, `vagas`, `quorum_exigido`, `papeis_permitidos`, `regras_acionadas`, `serventia_titular`, `ia` e `excecao` (objeto ou `null`).
10. Responde 201 com a visão operacional.

Um bloqueio na criação é registrado com `id_operacao` nulo, porque a operação ainda não existe.

## 4.3 Alteração (`PUT /operacoes/{id}`, `_alterar_conteudo`)

Serve para o solicitante corrigir o pedido. Regras, em ordem:
1. só o próprio solicitante → `somente_o_solicitante_altera`;
2. ainda da serventia titular → `solicitante_fora_da_serventia`;
3. operação não terminal → `estado_invalido:<estado>`;
4. mesmo tipo de operação → `tipo_de_operacao_imutavel`;
5. mesmos campos da criação, em qualquer ordem → `alteracao_muda_campos`;
6. ensaio do novo conteúdo → `operacao_invalida`;
7. o ato não mudou desde a criação → `alvo_alterado`.

A regra 5 existe porque a classificação, as vagas e os atributos da IA são calculados na criação a partir do tipo e dos campos. A alteração corrige valores (um nome digitado errado, uma hora trocada); mudar a natureza do pedido exige criar outra operação, que será classificada de novo. Sem a regra, uma OP-01 de nível 1 poderia virar uma retificação de nome e ser executada com uma só aprovação (ver documento 3, seção 3.7).

Em transação: atualiza `solicitacoes` e anexa `conteudo_alterado` com `hash_anterior`, `hash_novo`, `campos` e `aprovacoes_invalidadas` (quem tinha aprovado). Na reconstrução, as aprovações são zeradas e o estado volta para `criada`.

Este é o primeiro mecanismo anti-TOCTOU: **qualquer** alteração exige novas aprovações sobre o novo hash.

## 4.4 Decisão (`POST /operacoes/{id}/decisoes`, `registrar_decisao`)

Entrada (`DecisaoEntrada`): `{envelope, assinatura}`. A rota não exige token: a assinatura é a autenticação.

Tudo dentro de uma transação, com `pg_advisory_xact_lock(4004)`, o mesmo lock do ledger, para serializar decisões concorrentes:

| # | Checagem | Motivo do bloqueio |
|---|---|---|
| 0 | operação não terminal e prazo vencido | `operacao_expirada` (vira evento de estado) |
| 1 | aprovador existe e está ativo | `aprovador_desconhecido` |
| 2 | assinatura Ed25519 sobre o JSON canônico do envelope, com a chave cadastrada | `assinatura_invalida` |
| 3 | envelope é desta operação | `envelope_de_outra_operacao` |
| 4 | nonce nunca visto no ledger | `replay` |
| 5 | audiência é este gateway | `audiencia_incorreta` |
| 6 | versão da política é a da operação | `versao_politica_divergente` |
| 7 | `hash_solicitacao` é o hash **atual** | `conteudo_divergente` |
| 8 | `hash_alvo` é o da criação | `alvo_divergente` |
| 9 | janela: não expirado | `envelope_expirado` |
| 10 | janela: emissão no máximo 2 min no futuro | `emitido_no_futuro` |
| 11 | janela: validade de no máximo 24 h | `validade_excessiva` |
| 12 | aprovador não é o solicitante, salvo quando a operação tem a exceção de quórum (documento 3, seção 3.8) | `solicitante_nao_pode_aprovar` |
| 13 | aprovador ainda não aprovou o conteúdo atual | `aprovador_repetido` |
| 14 | cabe numa vaga livre | `papel_inadequado`, `serventia_nao_titular`, `papel_ja_representado` |
| 15 | se é o solicitante, a vaga é a reservada pela exceção | `vaga_fora_da_excecao` |
| 16 | estado é `criada` ou `em_aprovacao` | `estado_invalido:<estado>` |
| 17 | o ato no registro ainda tem o hash da criação | `alvo_alterado` |

Passando tudo, anexa `aprovacao_registrada` ou `recusa_registrada` com o envelope completo, a assinatura e o índice da vaga.

**Recusa é veto.** Uma única recusa válida, de um aprovador que caberia numa vaga livre, leva a operação a `recusada`, que é terminal. A recusa passa pelas mesmas checagens da aprovação. Com a exceção de quórum, o solicitante também pode recusar o próprio pedido: é a forma de desistir dele.

**A aprovação do solicitante, quando a exceção se aplica, é uma aprovação como as outras.** Ela usa o mesmo envelope e as mesmas checagens, é invalidada por uma alteração de conteúdo e é reconferida na execução.

Depois de uma recusa, o serviço emite um checkpoint (término de operação).

## 4.5 Execução (`POST /operacoes/{id}/execucao`, `executar`)

Uma única transação, com o advisory lock e `SELECT ... FOR UPDATE` no conteúdo e no ato:

| # | Checagem | Motivo |
|---|---|---|
| 1 | prazo | `operacao_expirada` |
| 2 | em aprovação e só falta o registrador externo | `registrador_externo_exigido` |
| 3 | estado é `aprovada` | `estado_invalido:<estado>` |
| 4 | hash do conteúdo **armazenado agora** é o hash atual do ledger | `conteudo_adulterado` |
| 5 | aprovações vigentes ≥ quórum | `quorum_insuficiente_na_execucao` |
| 6 | ao menos uma aprovação vigente é de alguém diferente do solicitante | `aprovacao_externa_ausente` |
| 7 | o ato no registro ainda tem o hash da criação | `alvo_alterado` |

A checagem 6 nunca deveria disparar com o catálogo atual: a exceção de quórum só existe nos níveis 2 e 3, que têm duas ou mais vagas, e cada pessoa ocupa no máximo uma. Ela existe para que a regra central ("ninguém executa sozinho") continue valendo mesmo se o catálogo mudar.

Uma aprovação é **vigente** (`_aprovacoes_vigentes`) se, no momento da execução:
- o aprovador ainda existe e está ativo;
- a assinatura confere com a chave cadastrada;
- o envelope assina o hash do conteúdo armazenado;
- o envelope ainda não expirou;
- o aprovador ainda cabe na vaga que ocupou (papel e serventia atuais).

Passando tudo, o executor aplica a mudança (documento 8) e o serviço anexa `operacao_executada` com `hash_solicitacao`, `hash_alvo_antes`, `hash_alvo_depois`, `aprovadores` (ids das aprovações vigentes) e `executado_por`. Aplicação e evento estão na **mesma transação**: ou os dois acontecem, ou nenhum.

Depois do commit, emite o checkpoint de término.

A checagem 4 pega o insider com acesso ao banco que troca o valor aprovado direto em `solicitacoes` (cena 6 da demo). A checagem 5 pega aprovador desativado ou aprovação vencida entre a decisão e a execução. A 6 pega o ato alterado por fora.

Duas execuções simultâneas da mesma operação: o lock e o `FOR UPDATE` serializam; a segunda vê o estado `executada` e é bloqueada. Há teste para esse caso.

## 4.6 Expiração

O prazo é de 7 dias a partir da criação (`PRAZO_OPERACAO`). Não há tarefa de fundo que expire operações: a expiração é **detectada** na próxima tentativa de decidir ou executar. Nesse momento, o serviço grava `operacao_expirada` (em vez de `tentativa_bloqueada`), a operação vira terminal e um checkpoint é emitido.

Uma operação que ninguém mais toca fica `criada` ou `em_aprovacao` no ledger, embora vencida. A visão operacional mostra o `prazo` para que isso fique visível.

## 4.7 Como um bloqueio é registrado

Todas as regras levantam `Bloqueio(motivo, detalhe)`. O tratamento é sempre o mesmo:
1. a transação da tentativa é **desfeita** (nada do que ela fez fica);
2. `_registrar_pos_bloqueio` abre **outra** transação e anexa `tentativa_bloqueada` com `motivo`, `detalhe` e `ator` (ou `operacao_expirada`, se for o caso);
3. a API devolve **409** com `{"bloqueado": motivo, "detalhe": ...}`.

Se a gravação do bloqueio falhar, o erro vai para o log com operação, motivo e ator, e a resposta 409 continua sendo dada.

Assim, tentativas de burlar o processo **deixam rastro**: a visão operacional mostra `tentativas_bloqueadas`, e a auditoria mostra cada uma.

## 4.8 Visões

**Operacional** (`GET /operacoes/{id}`): estado, tipo, conteúdo, hashes, alvo atual, política, código, nível do piso e final, vagas, IA, quórum, aprovações, `faltam`, `vagas_pendentes`, justificativa do quórum, papéis permitidos, prazo e número de tentativas bloqueadas. É o que a CLI do aprovador lê para montar o envelope.

**Auditoria** (`GET /operacoes/{id}/auditoria`): estado reconstruído, a sequência de hashes do conteúdo (`versoes_do_conteudo`) e todos os eventos da operação, com hashes e assinaturas.

Regras de acesso no documento 2.

## 4.9 Concorrência

Todas as escritas no ledger passam por `pg_advisory_xact_lock(4004)`. Decisões, execuções e cadastros também pegam esse lock no início da transação. Isso serializa as operações que dependem do estado do ledger: duas decisões simultâneas não podem ocupar a mesma vaga, e dois appends nunca recebem o mesmo `seq`. Na escala da PoC, o custo é irrelevante; numa implantação real, seria um ponto de contenção.
