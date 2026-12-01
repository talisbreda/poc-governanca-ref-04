# Fluxo do código: REF-04

Guia de estudo para as apresentações. Explica como uma operação sensível atravessa o gateway e onde cada garantia é implementada. O catálogo de operações está em [operacoes-criticas.md](operacoes-criticas.md).

## A ideia em uma frase

O gateway fica entre quem pede uma mudança num ato e o registro. Nada é aplicado sem as aprovações exigidas pelo **nível de criticidade** da operação, assinadas sobre o **conteúdo exato**; cada passo vira um evento num ledger encadeado, cuja raiz de Merkle é assinada e guardada fora do banco, e qualquer pessoa pode verificá-lo sem confiar no serviço.

## As peças

```
 Solicitante --JWT--> API (api.py) ---> Servico (servico.py) ---> Executor ---> registros (o ato)
                                             |   |   |
 Aprovadores (cli.py) --envelope/endosso---->|   |   +--> Politica (politica.py) + IA (ia/): nível e vagas
   (chaves privadas nas máquinas deles)      |   |
                                             |   +--> Ledger (ledger.py) ---> tabela eventos
                                             +--> Checkpoints (checkpoints.py, merkle.py) ---> checkpoints.jsonl
 Verificador (verificador.py) <--- GET /ledger/exportacao (eventos + checkpoints + chave pública)
```

| Tabela | Conteúdo |
|---|---|
| `registros` | os atos, carregados do snapshot |
| `solicitacoes` | o conteúdo dos pedidos, com dados pessoais |
| `aprovadores` | chave pública, papel e serventia de cada aprovador |
| `conflitos` | conflitos registrados por pessoa (sinal da IA) |
| `eventos` | o ledger, só hashes e metadados |

## 0. Implantação: bootstrap ([bootstrap.py](../src/ref04/bootstrap.py))

Os aprovadores iniciais (e os registradores externos) entram uma única vez, por um arquivo. Se a tabela já tiver aprovadores, nada acontece. Cada um gera um evento `aprovador_registrado` com origem `bootstrap`.

## 1. Criar a operação ([servico.py](../src/ref04/servico.py), `_criar_operacao`)

1. O token traz usuário, papel e **serventia**. Só a serventia dona do ato (`id_serventia`) pode pedir: senão, `solicitante_fora_da_serventia`.
2. O serviço monta o conteúdo e **ensaia** a operação numa cópia do ato ([registro.py](../src/ref04/registro.py)).
3. **Catálogo** ([politica.py](../src/ref04/politica.py), `classificar`): cada campo é classificado pelo atributo exato (`registrado.nome` → identidade, `genitor[...]` → filiação). Resultado: código (OP-01 a OP-04), nível do piso e regras.
4. **IA** ([ia/modelo.py](../src/ref04/ia/modelo.py)), se houver modelo: `sinais()` calcula hora local, volume do solicitante em 24 h, rejeições em 30 dias e conflitos das pessoas do ato; o modelo sugere um nível; **nível final = max(piso, sugestão)**.
5. **Vagas** (`vagas_do_nivel`): nível 1 = oficial ou substituto; nível 2 = oficial e substituto; nível 3 = os dois mais o registrador externo.
6. **Exceção de quórum** (`excecao_do_solicitante`): se a operação é de nível 2 ou 3, quem pede é o oficial ou o substituto e ninguém mais da serventia está ativo com esse papel, o próprio solicitante ocupa a vaga do seu papel. As outras vagas continuam exigindo outras pessoas. No nível 1 não há exceção.
7. Numa transação: conteúdo em `solicitacoes`; evento `operacao_criada` com `hash_solicitacao`, `hash_alvo`, `ref_alvo` (HMAC da matrícula), código, níveis, vagas, exceção (ou `null`), regras e a sugestão da IA (probabilidades como texto, porque o JSON canônico proíbe ponto flutuante).

**Os dois hashes são o coração do sistema:** a aprovação é dada sobre eles. O JSON canônico ([canonico.py](../src/ref04/canonico.py)) garante os mesmos bytes no servidor e na máquina do aprovador.

## 2. Revisar e assinar ([cli.py](../src/ref04/cli.py))

1. A CLI lê a operação com o token (`--token` ou `REF04_TOKEN`).
2. **Recalcula os dois hashes**; se não conferirem, `NÃO ASSINADO`.
3. Monta o envelope (operação, decisão, hashes, política, finalidade, audiência, aprovador, nonce, janela de validade) e assina com Ed25519. A chave nunca sai da máquina.
4. Envia `POST /operacoes/{id}/decisoes`, autenticado pela própria assinatura.

## 3. O servidor valida a decisão (`registrar_decisao`, `_validar_envelope`)

| Pergunta | Checagens |
|---|---|
| Quem assinou? | aprovador ativo; assinatura |
| É para esta operação, e é nova? | `id_operacao`; nonce inédito; audiência |
| É sobre este conteúdo e este ato? | política; `hash_solicitacao`; `hash_alvo` |
| Está no prazo? | expiração; emissão no futuro; validade de até 24 h |
| Separação de funções | não é o solicitante, salvo a exceção registrada na criação, e então só na vaga dela (`vaga_fora_da_excecao`); não aprovou ainda |
| **Cabe numa vaga?** (`preencher_vaga`) | `papel_inadequado`, `serventia_nao_titular`, `papel_ja_representado` |
| Estado | ainda aceita decisões |

Aceita: o envelope, a assinatura e o índice da vaga vão para o ledger. Recusada: rollback e `tentativa_bloqueada` com o motivo. Uma recusa válida encerra a operação (veto). **Alterar o conteúdo** grava `conteudo_alterado` e zera as aprovações.

## 4. Executar (`executar`)

Numa única transação: trava e lê o conteúdo; confere estado e prazo (se só falta o registrador externo, `registrador_externo_exigido`); **recalcula o hash do conteúdo armazenado**; reconfere cada aprovação agora (assinatura, prazo, aprovador ativo e ainda na vaga); exige ao menos uma aprovação de alguém diferente do solicitante (`aprovacao_externa_ausente`); confere o ato; aplica e grava `operacao_executada`. Depois do commit, **emite o checkpoint**.

## 5. Cadastro governado de aprovador (`cadastrar_aprovador`)

`POST /aprovadores` recebe os dados do novo aprovador e **endossos** gerados com `ref04-aprovador endossar`: cada endossante assina o hash dos dados exatos. O serviço valida cada endosso (endossante, assinatura, nonce, audiência, hash, janela) e exige que eles ocupem as vagas da OP-05: oficial e substituto da serventia do novo aprovador mais um registrador externo. Registradores externos só entram por bootstrap.

## 6. O estado vem do ledger ([operacao.py](../src/ref04/operacao.py))

Não existe coluna "estado": a cada requisição, os eventos são reaplicados numa máquina de estados (criada → em aprovação → aprovada → executada; alteração volta a criada; recusa e prazo encerram). O quórum é atingido quando todas as vagas estão ocupadas. **O que é auditado é literalmente o que decide.**

## 7. Ledger, Merkle e verificador

- **Encadeamento** ([ledger.py](../src/ref04/ledger.py)): cada evento tem o hash do anterior; o serviço assina o hash do evento.
- **Merkle** ([merkle.py](../src/ref04/merkle.py)): folhas são os eventos; raiz e provas no estilo do RFC 6962, conferidas contra os vetores de teste do Certificate Transparency.
- **Checkpoints** ([checkpoints.py](../src/ref04/checkpoints.py)): tamanho, raiz, último evento e instante, assinados e gravados em `checkpoints.jsonl`, fora do banco, ao fim de cada operação e sob demanda.
- **Três camadas:** privilégio (a aplicação só faz SELECT e INSERT), triggers e criptografia, a única que segura um superusuário.
- **Verificador** ([verificador.py](../src/ref04/verificador.py)): com o ledger exportado, a chave pública e os checkpoints, detecta edição, remoção, reordenação e **truncamento**, e valida provas de inclusão. Também confere que o solicitante só decidiu quando havia exceção registrada, e só na vaga dela, e que nenhuma execução teve o solicitante como único aprovador.
- **Acesso:** visão operacional para a serventia titular e o registrador externo; auditoria para o oficial e o registrador externo; exportação e verificação públicas (sem dados pessoais).

## 8. O componente de IA ([ia/](../src/ref04/ia/))

- **Gerador** ([gerador.py](../src/ref04/ia/gerador.py)): solicitações sintéticas por seed; piso pela política; rótulo por uma função latente diferente (contexto + ruído), nunca abaixo do piso.
- **Vetor** ([atributos.py](../src/ref04/ia/atributos.py)): único para treino e serviço; só atributos verificados e sinais do sistema; finalidade e justificativa nunca entram.
- **Treino** ([treinar.py](../src/ref04/ia/treinar.py)): regressão logística calibrada; métricas no holdout (F1, Brier, ECE, confiabilidade, ganho sobre o piso).
- **Em uso** ([modelo.py](../src/ref04/ia/modelo.py)): só carrega se o sha256 conferir; a explicação lista os fatores que puxaram para o nível sugerido.

## Riscos residuais (para responder perguntas)

1. **Janela de truncamento:** eventos após o último checkpoint não são cobertos; mitigação: checkpoint sob demanda antes de auditar, checkpoints periódicos (próximo passo).
2. **Conluio** entre oficial, substituto e registrador externo continua possível; o controle eleva o custo, não elimina.
3. **Mesma pessoa com dois cadastros** não é detectada.
4. **Checkpoints no mesmo servidor** que o banco: em produção, publicar em outro domínio de confiança.
5. **Carimbo de tempo** do próprio serviço (TSA RFC 3161 como extensão).
6. **Dados sintéticos:** os números da IA não se transferem automaticamente para operações reais.
7. **Exceção de quórum:** numa serventia de duas pessoas, o nível 2 fica com uma única aprovação além da de quem pede. Quem tem acesso ao banco pode desativar o colega do mesmo papel antes de pedir e ganhar a exceção; mesmo assim, a operação ainda exige outra pessoa. A regra é provisória e depende de confirmação.
