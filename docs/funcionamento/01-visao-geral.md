# 1. Visão geral e arquitetura

## 1.1 A ideia central

O REF autentica a **serventia**, não a pessoa: qualquer pessoa com o token da serventia faz sozinha uma retificação ou um cancelamento. O gateway REF-04 fica **na frente das escritas sensíveis** e acrescenta três coisas que o REF não tem:

1. **Identidade individual e quórum proporcional à criticidade.** Cada operação recebe um nível (1, 2 ou 3) e só é aplicada quando aprovadores com os papéis certos (oficial, substituto, registrador externo) aprovam.
2. **Vínculo criptográfico ao conteúdo exato.** Cada aprovação é uma assinatura Ed25519, feita na máquina do aprovador, sobre o hash do conteúdo da solicitação e o hash do estado do ato. Se qualquer coisa mudar depois, a aprovação deixa de valer.
3. **Evidência verificável por terceiros.** Cada passo vira um evento num ledger encadeado e assinado; a raiz de Merkle desse ledger é assinada e guardada fora do banco, com uma cópia numa testemunha; qualquer pessoa pode baixar o ledger e verificá-lo sem confiar no serviço.

Um classificador de risco calibrado pode **elevar** o nível de uma operação quando o contexto é suspeito, nunca reduzir.

## 1.2 Atores

| Ator | Papel no sistema | Como se identifica |
|---|---|---|
| Escrevente | pede operações (solicitante); não aprova | JWT com `papel=escrevente` e `serventia` |
| Oficial | pede ou aprova; emite checkpoint sob demanda; lê a auditoria | JWT com `papel=oficial`; chave Ed25519 própria para assinar |
| Substituto | pede ou aprova | JWT com `papel=substituto`; chave Ed25519 própria |
| Registrador externo | aprova só as operações mais críticas (nível 3); lê operações de qualquer serventia; lê a auditoria | JWT com `papel=registrador_externo`, **sem** `serventia`; chave Ed25519 própria |
| Auditor externo | verifica o ledger | nenhuma credencial: a exportação é pública |
| Operador da implantação | sobe o serviço, faz o bootstrap, prepara o modelo | acesso ao host |

O registrador externo é um **controle proposto** pela PoC (fora da hierarquia da serventia), mais forte que o mínimo legal. A justificativa está no documento 0, seção 0.5.

## 1.3 Componentes

```
                      ┌───────────────────────── Gateway REF-04 (FastAPI) ─────────────────────────┐
 Solicitante ──JWT──▶ │ api.py ──▶ Servico (servico.py)                                            │
                      │              ├─ politica.py      catálogo, nível do piso, vagas            │
 Aprovador (CLI) ───▶ │              ├─ ia/modelo.py     sugestão de nível (só eleva)              │
  envelope assinado   │              ├─ operacao.py      estado reconstruído dos eventos           │
  (chave local)       │              ├─ ledger.py        eventos encadeados e assinados            │
                      │              ├─ checkpoints.py   raiz de Merkle assinada (merkle.py)       │
                      │              └─ executores.py ──▶ registro local (ou API do REF, extensão)  │
                      └────────────────────────────────────────────────────────────────────────────┘
                               │ PostgreSQL 16                     │ arquivo fora do banco
                               ▼                                   ▼
             aprovadores · registros · solicitacoes          checkpoints/checkpoints.jsonl
             conflitos · eventos (ledger)

 Auditor ◀── GET /ledger/exportacao (eventos + checkpoints + chave pública)
         └─▶ verificador.py (offline)  ·  scripts/visualizar.py (página HTML da cadeia)
```

| Módulo | Responsabilidade |
|---|---|
| `src/ref04/api.py` | rotas HTTP, autenticação por JWT, tradução de exceções em 401/403/404/409 |
| `src/ref04/servico.py` | toda a regra de governança: criar, alterar, decidir, executar, cadastrar, visões, checkpoints |
| `src/ref04/politica.py` | catálogo de operações críticas, classificação, vagas e preenchimento de vaga |
| `src/ref04/operacao.py` | máquina de estados (`transitions`) reconstruída a partir dos eventos |
| `src/ref04/ledger.py` | anexar eventos encadeados e assinados; consultar eventos e nonces |
| `src/ref04/merkle.py` | árvore de Merkle no estilo RFC 6962, provas e verificação |
| `src/ref04/checkpoints.py` | emissão e armazenamento de checkpoints; provas de inclusão |
| `src/ref04/verificador.py` | verificação independente de ledger, checkpoints e provas |
| `src/ref04/cli.py` | ferramenta do aprovador: confere hashes, assina envelopes e endossos |
| `src/ref04/canonico.py` | JSON canônico e SHA-256 |
| `src/ref04/cripto.py` | Ed25519, chaves em arquivo (permissão 600), segredo do HMAC |
| `src/ref04/bootstrap.py` | aprovadores iniciais na implantação |
| `src/ref04/ia/` | gerador de dados, vetor de atributos, treino e uso do modelo |
| `src/ref04/registro.py` | leitura e aplicação de alterações sobre um ato no formato do REF |
| `src/ref04/executores.py`, `fontes.py`, `carga.py` | registro local, leitura do REF e carga de atos |

## 1.4 Onde ficam os dados

| Tabela | Conteúdo | Dados pessoais? | Quem escreve |
|---|---|---|---|
| `aprovadores` | id, nome, papel, serventia, chave pública, `ativo` | nome | bootstrap e cadastro governado |
| `registros` | os atos (JSON no formato `AtoNoDetalhe`) e uma `versao` | sim | carga e executor |
| `solicitacoes` | o conteúdo de cada pedido (matrícula, valores novos, finalidade, justificativa) | sim | criação e alteração |
| `conflitos` | quantidade de conflitos por pessoa (sinal da IA) | não | carga |
| `eventos` | o ledger: só hashes, metadados e assinaturas | não | só `Ledger.anexar` |

Fora do banco ficam: os checkpoints (`checkpoints/checkpoints.jsonl`), as chaves (`chaves/`), a chave privada do modelo (`chaves_modelo/`, fora do container) e o modelo (`modelos/`). Ver o documento 9.

A separação é deliberada: tudo que tem dado pessoal fica em tabelas comuns, com acesso por serventia; o ledger, que é público, guarda só o que permite verificar o processo.

## 1.5 Fronteiras de confiança

| Quem | O que o sistema **não** precisa confiar nele | Por quê |
|---|---|---|
| Servidor do gateway | não precisa ser confiado para não trocar o conteúdo aprovado | o aprovador recalcula os hashes na própria máquina antes de assinar |
| Banco de dados | não precisa ser confiado para manter a trilha íntegra | eventos encadeados e assinados; checkpoints fora do banco |
| Operador do serviço | não precisa ser confiado para auditar | qualquer pessoa verifica a exportação com a chave pública |
| Modelo de IA | não precisa ser confiado para reduzir risco | ele só eleva; sem modelo válido, vale o piso |

O que **continua** exigindo confiança: a chave privada do serviço (assina eventos e checkpoints), o lugar onde os checkpoints ficam guardados e a chave privada de cada aprovador. Ver o documento 10.

## 1.6 O caminho de uma operação, em resumo

1. **Pedido.** A escrevente pede a retificação de um campo de um ato da sua serventia (`POST /operacoes`).
2. **Classificação.** O serviço ensaia a alteração numa cópia do ato, identifica qual operação do catálogo de operações críticas ela é e o nível mínimo que as regras exigem (o piso), consulta a IA (nível final = máximo entre piso e sugestão) e define as vagas de aprovação.
3. **Registro.** O conteúdo vai para `solicitacoes`; o evento `operacao_criada` vai para o ledger com os dois hashes, o código, os níveis, as vagas e a sugestão da IA.
4. **Aprovação.** Cada aprovador roda a CLI, que baixa a operação, recalcula os hashes, mostra o conteúdo e assina um envelope. O servidor valida o envelope em mais de uma dezena de checagens e registra `aprovacao_registrada` com a vaga ocupada.
5. **Execução.** Numa única transação, o serviço reconfere estado, conteúdo armazenado, cada aprovação, as vagas e o ato; aplica a mudança e grava `operacao_executada`.
6. **Evidência.** Depois do commit, o serviço assina um checkpoint da raiz de Merkle e o grava fora do banco.
7. **Verificação.** Qualquer pessoa baixa a exportação e roda o verificador: cadeia, assinaturas, checkpoints e provas de inclusão.

Qualquer violação de regra levanta `Bloqueio(motivo)`: a tentativa é desfeita, a API responde 409 com o motivo e o motivo é gravado no ledger como `tentativa_bloqueada`.

## 1.7 Princípios de desenho

- **O estado é derivado da trilha.** Não existe coluna "estado" em lugar nenhum: o estado de uma operação é recalculado a partir dos eventos a cada requisição (`Operacao.reconstruir`). O que não está no ledger não aconteceu.
- **Verificar de novo no momento de agir.** A execução não confia no que foi checado na decisão: reconfere tudo, inclusive se o aprovador ainda está ativo e ainda cabe na vaga.
- **Falhar fechado na governança, aberto na evidência auxiliar.** Uma dúvida sobre aprovação bloqueia a operação. Uma falha ao gravar o checkpoint, que é posterior ao commit, vai para o log e não desfaz uma operação já registrada.
- **Só atributos verificados decidem o rigor.** Piso e IA usam o que o sistema sabe (campos, papel do token, sinais calculados), nunca o que o solicitante declara (finalidade, justificativa).
- **Nenhuma primitiva criptográfica própria.** Ed25519 e HMAC vêm de `cryptography` e `hmac`; a árvore segue o RFC 6962 e é testada contra os vetores oficiais do Certificate Transparency.
