# 6. Ledger, Merkle, checkpoints e verificação independente

## 6.1 O evento

Cada linha da tabela `eventos` tem:

| Coluna | Conteúdo |
|---|---|
| `seq` | número sequencial a partir de 1, sem lacunas |
| `id_operacao` | a operação (nulo em eventos de cadastro e em bloqueios de criação) |
| `tipo` | um dos tipos da seção 6.3 |
| `payload` | JSON com os dados do evento (só hashes e metadados) |
| `registrado_em` | instante UTC em ISO 8601, do relógio do serviço |
| `hash_anterior` | `hash_evento` do evento anterior; no primeiro, 64 zeros (`GENESE`) |
| `hash_evento` | `SHA-256(canonico({seq, id_operacao, tipo, payload, registrado_em, hash_anterior}))` |
| `assinatura_servico` | Ed25519 do serviço sobre `hash_evento` |

## 6.2 Como um evento é anexado (`Ledger.anexar`)

Sempre dentro da transação de quem chama:
1. `pg_advisory_xact_lock(4004)`: um append por vez;
2. lê o último evento (`seq` e `hash_evento`);
3. monta o novo evento com `seq + 1` e `hash_anterior = último hash`;
4. calcula o hash e a assinatura;
5. insere.

Como o lock dura até o commit, quem lê o ledger sempre vê um **prefixo sem lacunas**. Se a transação for desfeita, o evento some junto com o resto, e o próximo append reutiliza o mesmo `seq`.

## 6.3 Tipos de evento e o que cada payload guarda

| Tipo | Payload |
|---|---|
| `aprovador_registrado` | `aprovador_id`, `papel`, `serventia`, `chave_publica`, `origem` (`bootstrap` ou `endossos`); com endossos: os endossos completos e `submetido_por` |
| `operacao_criada` | `hash_solicitacao`, `hash_alvo`, `ref_alvo`, `tipo_operacao`, `campos`, `solicitante_id`, `solicitante_papel`, `prazo`, `versao_politica`, `codigo_operacao`, `nivel_piso`, `nivel_final`, `vagas`, `quorum_exigido`, `papeis_permitidos`, `regras_acionadas`, `serventia_titular`, `ia`, `excecao` |
| `conteudo_alterado` | `hash_anterior`, `hash_novo`, `campos`, `aprovacoes_invalidadas` |
| `aprovacao_registrada`, `recusa_registrada` | `envelope`, `assinatura`, `vaga` |
| `operacao_executada` | `hash_solicitacao`, `hash_alvo_antes`, `hash_alvo_depois`, `aprovadores`, `executado_por` |
| `operacao_expirada` | vazio |
| `tentativa_bloqueada` | `motivo`, `detalhe`, `ator` |

## 6.4 Privacidade no ledger

O ledger é **público** (exportação sem token), então não guarda:
- a matrícula do ato: no lugar dela vai `ref_alvo`;
- valores antigos ou novos dos campos: só os **caminhos** dos campos (`registrado.nome`) e os hashes;
- a justificativa: fica só em `solicitacoes`.

Dois pontos que **chegam** ao ledger e merecem atenção:
- **Caminhos indexados** carregam o identificador da pessoa no REF, como `genitor[b1000000-...-000000000002].nome`. É um UUID, não um nome. No REF, a pessoa é nacional e o id dela não é segredo de serventia, mas o UUID permite ligar eventos de operações diferentes à mesma pessoa.
- **A finalidade** vai dentro do envelope assinado, e o envelope vai inteiro para o ledger. A finalidade é texto livre escrito pelo solicitante: se ele escrever um nome nela, o nome fica público e imutável. A PoC não filtra esse texto; a mitigação seria uma finalidade codificada (lista fechada) em vez de texto livre.

### `ref_alvo` com HMAC

```
ref_alvo = HMAC-SHA256(chave_hmac, matricula)[:32 caracteres hexadecimais]
```

A chave tem 32 bytes aleatórios, criada uma vez em `chaves/hmac.key` (permissão 600, `REF04_CHAVE_HMAC`). O resultado é **estável** (a mesma matrícula gera sempre o mesmo `ref_alvo`, então o auditor agrupa os eventos de um mesmo ato) e **não recalculável sem a chave**.

Um hash simples não bastaria: a matrícula tem estrutura previsível (código da serventia, ano, livro, folha, termo e dígito verificador), então um atacante enumeraria as candidatas, calcularia o hash de cada uma e descobriria quais atos foram retificados.

## 6.5 Três camadas de proteção do ledger

| Camada | Mecanismo | Segura quem |
|---|---|---|
| Privilégios | o papel `ref04_app` só tem SELECT e INSERT em `eventos` | a aplicação comprometida (`InsufficientPrivilege`) |
| Triggers | `eventos_sem_alteracao` (UPDATE e DELETE) e `eventos_sem_truncate` levantam exceção | o administrador descuidado |
| Criptografia | hash chain, assinatura do serviço, checkpoints fora do banco | o superusuário, que pode desligar triggers |

As duas primeiras são de conveniência: o superusuário do Postgres desliga triggers. **A garantia real é a terceira.**

## 6.6 O que a hash chain detecta, e o que não detecta

Recalculando cada `hash_evento` e conferindo o encadeamento:
- **edição** de um evento: o hash recalculado não confere;
- **remoção** de um evento do meio: lacuna em `seq` e encadeamento quebrado;
- **reordenação**: encadeamento quebrado;
- **edição com recálculo dos hashes** (quem não tem a chave do serviço): assinatura do serviço inválida.

Não detecta **truncamento**: apagar os últimos N eventos deixa uma cadeia menor e perfeitamente válida. Para isso existem os checkpoints.

## 6.7 Árvore de Merkle (`merkle.py`)

Construção do RFC 6962 (Certificate Transparency):

```
folha(evento) = SHA-256(0x00 || bytes(hash_evento))
nó(esq, dir)  = SHA-256(0x01 || esq || dir)
árvore vazia  = SHA-256("")
```

A divisão é feita na maior potência de 2 menor que o número de folhas. Exemplo com 5 eventos:

```
                  raiz
                /      \
           N(1..4)      F5
           /     \
      N(1,2)    N(3,4)
      /   \     /    \
     F1   F2   F3    F4
```

Os prefixos `0x00` e `0x01` separam o domínio das folhas do domínio dos nós internos. Sem eles, um nó interno poderia ser apresentado como folha de um "evento" inventado (ataque de segunda pré-imagem).

**Prova de inclusão** (`prova_inclusao`): para provar que o evento 3 está na árvore, basta entregar os irmãos do caminho até a raiz, `[F4, N(1,2), F5]`. O verificador recalcula `N(3,4)`, depois `N(1..4)`, depois a raiz, e compara com a raiz assinada. A verificação (`verificar_inclusao`) segue o algoritmo do RFC 9162, §2.1.3.2.

O tamanho da prova cresce com log₂ n: 14 hashes (448 bytes) para 10.000 eventos. A implementação é testada contra os vetores oficiais do Certificate Transparency e com todas as provas possíveis em árvores de até 33 folhas.

## 6.8 Checkpoints (`checkpoints.py`)

Um checkpoint é o compromisso assinado do serviço com os N primeiros eventos:

```json
{"versao": 1, "tamanho": 47, "raiz": "8036...", "hash_ultimo_evento": "...",
 "emitido_em": "2026-11-07T01:25:00Z", "assinatura": "..."}
```

A assinatura é Ed25519 sobre o JSON canônico dos cinco primeiros campos. O checkpoint é gravado em `<REF04_DIR_CHECKPOINTS>/checkpoints.jsonl`, uma linha por checkpoint, **fora do banco** (um volume próprio no Compose).

### Quando é emitido

| Gatilho | Onde |
|---|---|
| Fim de operação: execução, recusa ou expiração | `_checkpoint_ao_terminar`, chamado **depois** do commit |
| Sob demanda | `POST /ledger/checkpoints` (oficial ou registrador externo) |
| Periódico | `AgendadorCheckpoints`, uma thread de fundo com conexão própria ao banco |

O agendador acorda a cada `REF04_INTERVALO_CHECKPOINT` segundos (padrão 300; 0 desliga) e chama `emitir_checkpoint_se_necessario`. Ele só emite se há eventos, se o ledger cresceu desde o último checkpoint e se o intervalo desde o último já passou. `Repositorio.gravar_se_novo` ainda descarta um checkpoint idêntico ao último (mesmo tamanho e raiz). Uma trava (`RLock`) serializa a escrita entre o agendador e os checkpoints de término.

Uma falha ao gravar o checkpoint (diretório indisponível, por exemplo) **não desfaz** a operação, que já foi confirmada: o erro vai para o log com a operação e o diretório. Há teste para esse caso.

### Por que detectam truncamento

Se o checkpoint diz "47 eventos, raiz R" e a exportação tem 44, o verificador acusa truncamento. Se alguém apagou e regravou eventos, mesmo reencadeados e reassinados, a raiz recalculada dos 47 primeiros não é R.

Para a banca: **quem detecta o truncamento é o checkpoint externo**. A árvore de Merkle acrescenta as provas de inclusão pequenas e baratas.

### Janela

Eventos gravados depois do último checkpoint ainda podem ser truncados sem detecção. O checkpoint de término e o periódico reduzem essa janela: ao fim de cada operação ela se fecha, e no máximo a cada intervalo os eventos de operações em andamento entram num checkpoint.

### Testemunha

O arquivo de checkpoints do servidor fica na mesma máquina que o banco. Quem controla o servidor pode apagar os últimos eventos **e** esse arquivo, e aí o truncamento passa sem ser notado. Por isso cada checkpoint também é gravado numa **testemunha**: um segundo diretório (`REF04_DIR_TESTEMUNHA`), que representa outro domínio de confiança. No Compose, é o volume `./testemunha`; em produção, seria outro servidor ou outra organização.

`checkpoints.RepositorioComTestemunha` envolve os dois repositórios com a mesma interface do repositório simples:
- grava cada checkpoint nos dois, com os mesmos bytes;
- uma falha na testemunha vai para o log e não interrompe a operação;
- uma falha no servidor é relançada, mas só depois de a testemunha receber a cópia;
- a deduplicação e as leituras (`listar`, `ultimo`) usam só o servidor. **O serviço nunca lê a testemunha**, e a API não a expõe: o auditor obtém essa cópia direto da testemunha. Se o serviço servisse as duas cópias, um servidor comprometido poderia mentir nas duas.

Sem `REF04_DIR_TESTEMUNHA` (ou com valor vazio), o serviço usa só o repositório do servidor. Se a testemunha apontar para o mesmo diretório do servidor, o serviço registra um aviso no log e sobe sem testemunha.

**Limites.** Na PoC, as duas pastas ficam na mesma máquina, e o root do host apaga as duas. A testemunha só guarda cópias: quem tem a chave privada do serviço ainda pode assinar checkpoints falsos e gravá-los nos dois lugares. Uma testemunha com chave própria, que confere e coassina cada checkpoint, é o próximo passo.

## 6.9 Rotas públicas do ledger

| Rota | Devolve |
|---|---|
| `GET /ledger/exportacao` | `{chave_publica_servico, eventos, checkpoints}` |
| `GET /ledger/checkpoints` | a lista de checkpoints |
| `GET /ledger/provas/{seq}?tamanho=N` | `{seq, tamanho, hash_evento, caminho}`; sem `tamanho`, usa o último checkpoint; 404 se não houver checkpoint ou se `seq` estiver fora |
| `GET /ledger/verificacao` | o próprio serviço roda o verificador e devolve `{integro, eventos, problemas}` |

A verificação pelo próprio serviço é uma conveniência. A verificação que importa é a feita **fora** dele.

## 6.10 O verificador independente (`verificador.py`)

Não depende do serviço nem do banco. Entra a exportação (eventos em JSON Lines), a chave pública do serviço e, opcionalmente, os checkpoints do servidor, a cópia da testemunha e uma prova.

```bash
ref04-verificador ledger.jsonl --chave-servico <base64> --checkpoints checkpoints.jsonl \
  --testemunha testemunha/checkpoints.jsonl --prova prova.json
```

`verificar_cadeia` confere, para cada evento em ordem de `seq`:
1. `seq` sem lacuna (`lacuna: esperado seq X, encontrado seq Y`);
2. encadeamento (`encadeamento quebrado em seq X`);
3. hash recalculado (`conteúdo de seq X não confere com o hash registrado`);
4. assinatura do serviço (`assinatura do serviço inválida em seq X`);
5. em `aprovacao_registrada` e `recusa_registrada`, a assinatura do aprovador sobre o envelope, com a chave pública registrada **no próprio ledger** por `aprovador_registrado` (`assinatura do aprovador inválida em seq X`);
6. em decisões assinadas pelo solicitante da operação (lido de `operacao_criada`), que a criação registrou a exceção de quórum (`decisão do solicitante sem exceção registrada em seq X`) e que a decisão ocupou a vaga reservada (`decisão do solicitante fora da vaga da exceção em seq X`);
7. em `operacao_executada`, que algum aprovador é diferente do solicitante (`execução sem aprovador diferente do solicitante em seq X`).

As checagens 6 e 7 conferem que o serviço respeitou a exceção que ele mesmo registrou. O verificador não refaz a elegibilidade (se havia ou não outro aprovador do papel), porque a desativação de aprovadores não deixa evento no ledger.

`verificar_checkpoints` confere, para cada checkpoint:
1. assinatura do serviço;
2. `tamanho` maior que o ledger → `truncamento`;
3. raiz recalculada dos N primeiros eventos → `checkpoint divergente: a raiz recalculada não confere`;
4. hash do N-ésimo evento → `checkpoint divergente: o último evento não confere`.

Com `--testemunha`, essas checagens rodam sobre os checkpoints das duas fontes juntos, e `comparar_testemunha` compara as cópias pelos pares (tamanho, raiz):

| Situação | Tipo | Mensagem |
|---|---|---|
| checkpoint na testemunha e ausente no servidor | problema | `checkpoint de N eventos presente na testemunha e ausente no servidor` |
| mesmo tamanho com raízes diferentes | problema | `checkpoint de N eventos com raiz diferente no servidor e na testemunha` |
| checkpoint no servidor e ausente na testemunha | aviso | `checkpoint de N eventos ausente na testemunha` |

O primeiro caso é o rastro de quem apagou ou reescreveu o arquivo do servidor. O último é só **aviso**, que não torna a verificação não íntegra: a testemunha pode ter ficado indisponível por um tempo sem que o ledger tenha sido adulterado, e a cópia do servidor continua válida. Os avisos aparecem na saída com o prefixo `aviso:`.

`verificar_prova` aceita a prova se existir um checkpoint autêntico do mesmo tamanho cuja raiz a prova reconstrói, vindo de qualquer das duas fontes.

O código de saída é 0 se tudo está íntegro e a prova (quando dada) é válida; 1 caso contrário.

**Não verificado:** as assinaturas dos endossos de cadastro (fora do escopo declarado).

## 6.11 Visualização da cadeia (`scripts/visualizar.py`)

Gera uma página HTML estática, autocontida e sem chamadas de rede, a partir de uma exportação:

```bash
python scripts/visualizar.py --exportacao exportado/ledger_demo.json \
  --checkpoints exportado/testemunha_demo/checkpoints.jsonl --saida evidencias/cadeia.html --seq 48 --operacao <id>
```

A página de exemplo em `evidencias/cadeia.html` foi gerada assim a partir da demo: o evento 48 é a execução da operação da cena de IA, e `<id>` é o id dessa operação. Os checkpoints vêm da cópia da testemunha, porque a última cena da demo apaga o arquivo do servidor; as duas cópias são idênticas.

A página mostra:
- resumo (eventos, checkpoints, resultado da verificação com os problemas encontrados);
- a cadeia em SVG (acima de 200 eventos, os primeiros, os últimos e um bloco de omissão);
- os checkpoints e a raiz;
- a prova de inclusão de um evento;
- a auditoria de uma operação.

Antes de mostrar qualquer payload, a página aplica uma **lista de permissão**: só código, tipo, níveis, política, quórum, campos, a exceção de quórum e um resumo da IA em `operacao_criada`; só a vaga nas decisões; só o número de aprovadores na execução; só o motivo nos bloqueios. Nome, matrícula, CPF, conteúdo e identificadores de aprovador não aparecem, mesmo que viessem na exportação.

Uma página de exemplo, gerada a partir da demonstração automática, está em `evidencias/cadeia.html`.
