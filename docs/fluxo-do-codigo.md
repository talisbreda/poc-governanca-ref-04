# Fluxo do código: REF-04

Guia de estudo para a apresentação. Explica como uma operação sensível atravessa o gateway, do pedido à execução, e onde cada garantia é implementada.

## A ideia em uma frase

O gateway fica entre quem pede uma mudança num ato e o registro. Nada é aplicado sem M aprovações assinadas sobre o **conteúdo exato**, e cada passo vira um evento num ledger encadeado que qualquer pessoa pode verificar sem confiar no serviço.

## As peças

```
 Solicitante --JWT--> API (api.py) ---> Servico (servico.py) ---> Executor ---> tabela registros (o ato)
                                             |      |
 Aprovador (cli.py) --envelope assinado----->|      +--> Politica (politica.py): quanto quórum?
   (chave privada fica na máquina dele)      |
                                             +--> Ledger (ledger.py) ---> tabela eventos
 Verificador (verificador.py) <--- GET /ledger/exportacao (só eventos + chave pública do serviço)
```

| Tabela | Conteúdo |
|---|---|
| `registros` | os atos, carregados do snapshot |
| `solicitacoes` | o conteúdo dos pedidos, com dados pessoais |
| `aprovadores` | chave pública e papel de cada aprovador |
| `eventos` | o ledger, só hashes e metadados |

## O fluxo em 4 passos

### 1. Criar a operação ([servico.py:108](../src/ref04/servico.py#L108))

1. O solicitante manda `POST /operacoes` com um JWT (id e papel).
2. O serviço monta o **conteúdo**: id, tipo, matrícula, alterações, finalidade, justificativa, solicitante.
3. Faz um **ensaio** da operação numa cópia do ato ([registro.py:50](../src/ref04/registro.py#L50)) para garantir que os campos existem.
4. A **política piso-v1** ([politica.py:16](../src/ref04/politica.py#L16)) define o quórum usando só atributos verificados:
   - R1: cancelamento exige 2 aprovações;
   - R2: retificação de atributo de identidade (nome, CPF, filiação...) exige 2;
   - R3: as demais retificações exigem 1;
   - R4: aprovador precisa ser oficial ou substituto e diferente do solicitante.
5. Numa única transação, grava o conteúdo em `solicitacoes` e anexa `operacao_criada` ao ledger com:
   - `hash_solicitacao`: SHA-256 do conteúdo canônico;
   - `hash_alvo`: SHA-256 do ato como estava naquele momento;
   - quórum, regras acionadas, prazo (7 dias) e `ref_alvo` (pseudônimo da matrícula).

**Os dois hashes são o coração do sistema:** a aprovação é dada sobre eles. O JSON canônico ([canonico.py](../src/ref04/canonico.py)), com chaves ordenadas, sem espaços e sem floats, garante que o mesmo conteúdo gere sempre os mesmos bytes, no servidor e na máquina do aprovador.

### 2. Revisar e assinar, na máquina do aprovador ([cli.py:27](../src/ref04/cli.py#L27))

1. A CLI baixa a operação: conteúdo, ato e os hashes declarados pelo servidor.
2. **Recalcula os dois hashes localmente.** Se não conferirem, recusa assinar. Isso impede que um servidor comprometido mostre uma coisa e colete assinatura para outra.
3. Monta o **envelope**: operação, decisão, os dois hashes, versão da política, finalidade, audiência, aprovador, nonce aleatório, emissão e expiração (60 min por padrão).
4. Assina o JSON canônico do envelope com Ed25519. A chave privada nunca sai da máquina (RS05).
5. Envia `POST /operacoes/{id}/decisoes`. Esse endpoint **não usa JWT**: a autenticação é a própria assinatura.

### 3. O servidor valida a decisão ([servico.py:181](../src/ref04/servico.py#L181))

Numa transação com trava, o serviço reconstrói a operação a partir dos eventos e aplica as 14 checagens de [servico.py:146](../src/ref04/servico.py#L146). Agrupadas, elas respondem:

| Pergunta | Checagens |
|---|---|
| Quem assinou? | aprovador conhecido; assinatura válida |
| É para esta operação, e é nova? | mesmo `id_operacao`; nonce nunca usado (replay); audiência correta |
| É sobre este conteúdo e este ato? | versão da política; `hash_solicitacao` igual ao atual; `hash_alvo` igual ao da criação |
| Está no prazo? | não expirou; não foi emitido no futuro; validade máxima de 24 h |
| Separação de funções | não é o solicitante; papel oficial ou substituto; ainda não aprovou |
| Estado | a operação ainda aceita decisões |

Se tudo passa, o envelope e a assinatura inteiros vão para o ledger: a aprovação vira uma prova portátil, verificável sem o servidor.

Se algo falha, a transação é desfeita e um evento `tentativa_bloqueada` com o motivo é gravado logo depois, em transação própria. A API responde 409. **Até as tentativas barradas ficam registradas.**

**Alteração do conteúdo** (`PUT /operacoes/{id}`, [servico.py:125](../src/ref04/servico.py#L125)): só o solicitante pode alterar, e o tipo da operação é imutável. O evento `conteudo_alterado` registra o hash antigo, o novo e quais aprovações foram invalidadas. A operação volta para `criada` com zero aprovações. Uma aprovação antiga que chegue depois carrega o hash velho e é barrada com `conteudo_divergente`. **Isso é o RS01, a entrega pedida pelo catálogo.**

### 4. Executar ([servico.py:212](../src/ref04/servico.py#L212))

Tudo numa **única transação**, nesta ordem:

1. trava e lê o conteúdo armazenado (`FOR UPDATE`);
2. confere estado `aprovada` e prazo;
3. **recalcula o hash do conteúdo armazenado** e compara com o aprovado, o que pega um UPDATE feito direto no banco;
4. **reconfere cada aprovação agora** (assinatura, hash, expiração); só as vigentes contam;
5. confere se o ato não mudou desde a criação;
6. aplica pelo Executor e grava `operacao_executada`, com o hash do ato antes e depois e a lista de aprovadores.

Se qualquer passo falha, nada é aplicado. É isso que fecha o TOCTOU: não existe intervalo entre "conferi" e "apliquei".

O Executor é plugável ([executores.py](../src/ref04/executores.py)):

- `ExecutorLocal` (padrão): escreve no registro local, atômico com o ledger;
- `ExecutorApiRef` (extensão): escreveria na API real; sem atomicidade, usa `idempotency_key` para evitar execução duplicada.

## O estado vem do ledger ([operacao.py](../src/ref04/operacao.py))

Não existe coluna "estado". A cada requisição, o serviço lê os eventos da operação e os reaplica numa máquina de estados:

```
criada --aprovar--> em_aprovacao --aprovar (quórum atingido)--> aprovada --executar--> executada
  (com quórum 1, criada vai direto para aprovada)

criada / em_aprovacao / aprovada --alterar--> criada   (aprovações zeradas)
criada / em_aprovacao / aprovada --recusar--> recusada (uma recusa basta: funciona como veto)
criada / em_aprovacao / aprovada --prazo vencido--> expirada
```

Argumento para a apresentação: **o que é auditado é literalmente o que decide.** Não há como o estado "real" divergir da trilha.

## Ledger e verificador

**Encadeamento** ([ledger.py:24](../src/ref04/ledger.py#L24)):

- cada evento tem `seq`, `id_operacao`, `tipo`, `payload`, `registrado_em` e `hash_anterior`;
- `hash_evento` = SHA-256 canônico desses campos; o serviço assina esse hash com sua chave Ed25519;
- o primeiro evento aponta para 64 zeros (gênese);
- um advisory lock serializa os appends, então não há dois eventos com o mesmo `seq`.

**Três camadas de proteção** (o cenário 5 da demo mostra as três):

1. privilégio: o papel da aplicação só faz SELECT e INSERT em `eventos`;
2. triggers bloqueiam UPDATE, DELETE e TRUNCATE;
3. criptografia: a única camada que segura um superusuário, que consegue desligar as duas primeiras.

**Verificador** ([verificador.py:29](../src/ref04/verificador.py#L29)): recebe só o ledger exportado e a chave pública do serviço, sem acesso ao banco.

- recalcula cada hash, confere encadeamento e lacunas de `seq`, valida a assinatura do serviço;
- valida a assinatura de cada aprovador com a chave registrada no próprio ledger (evento `aprovador_registrado`);
- detecta edição, remoção no meio e reordenação;
- **ainda não detecta truncamento do final** (EP3: checkpoints assinados da raiz de Merkle).

**Privacidade:** o ledger não guarda matrícula nem valores, só hashes e `ref_alvo`. O conteúdo com dados pessoais fica em `solicitacoes`.

## Como a demo conversa com isso

| Cenário da demo | O que mostra | Requisitos |
|---|---|---|
| 1. Caminho feliz, quórum 1 | criar, assinar, executar | RF01, RF03, RF04 |
| 2. Alteração entre aprovações | aprovação antiga barrada, reaprovação | RS01 |
| 3. Replay, outra operação, autoaprovação | nonce, vínculo à operação, separação de funções | RS02, RF02 |
| 4. Insider faz UPDATE no conteúdo | reverificação na execução | RF04 |
| 5. Ledger | privilégio, trigger, adulteração detectada | RS03 (parcial), RF05 e RF06 (parciais) |

## Pontos fracos conhecidos

1. **Um oficial sozinho consegue fechar quórum 2.** `POST /aprovadores` ([api.py:39](../src/ref04/api.py#L39)) só exige papel `oficial`, e o oficial escolhe livremente papel e chave do novo aprovador. Ele pode cadastrar um "substituto" com uma chave gerada por ele e aprovar duas vezes. O cadastro fica no ledger (auditável), mas não é impedido. Ligado à decisão pendente da EP3 sobre serventias distintas ou papéis distintos.
2. **Leituras sem autenticação.** `GET /operacoes/{id}`, `/auditoria` e `/ledger/exportacao` estão abertos, e a visão operacional devolve o conteúdo com dados pessoais (matrícula, nome novo).
3. **Qualquer usuário com token pode disparar a execução.** Não há checagem de papel. Impacto baixo, porque o quórum continua exigido.
4. **O registro de bloqueios engole erros.** [servico.py:75](../src/ref04/servico.py#L75) tem `except Exception: pass`; se o registro do bloqueio falhar, a falha some sem aviso.
5. **Truncamento** do final do ledger só será detectado com os checkpoints da EP3.
6. **Carimbo de tempo** assinado pelo próprio serviço; uma TSA RFC 3161 fica como extensão.
