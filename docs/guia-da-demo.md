# Guia da demonstração: REF-04

Como preparar o ambiente e demonstrar cada parte da PoC. Para entender o que acontece por dentro em cada passo, ver [fluxo-do-codigo.md](fluxo-do-codigo.md).

Há duas formas de demonstrar:

| Forma | Duração | Quando usar |
|---|---|---|
| **Demo automática** (`scripts/demo.py`) | cerca de 2 min | apresentação curta, ou plano B se algo falhar ao vivo |
| **Demo ao vivo** (atalhos de `scripts/ao_vivo.sh`) | 8 a 12 min | mostrar servidor, CLI do aprovador e verificador como peças separadas |

---

## 1. Preparação (uma vez, antes da apresentação)

```bash
cd ~/ufsc/poc/ref04-governanca
cp -n .env.example .env                       # se ainda não existir; troque REF04_JWT_SECRET
docker compose up --build -d                  # Postgres + migração + carga dos 3 atos + API em :8000
python3 -m venv .venv && .venv/bin/pip install -e .   # CLI do aprovador e verificador no host
```

A CLI do aprovador e o verificador rodam **no host**, fora do container do servidor. Isso materializa o argumento de que a chave do aprovador e a verificação não dependem do servidor.

Depois, em todo terminal novo:

```bash
source scripts/ao_vivo.sh     # carrega os atalhos, ativa o .venv e emite os tokens de ana e carla
reiniciar                     # zera o banco: ledger vazio, 3 atos do snapshot
```

**Checklist do dia:**

- [ ] `docker compose ps` mostra `app` e `db` no ar
- [ ] ensaiar o roteiro inteiro uma vez e rodar `reiniciar` antes de apresentar
- [ ] terminal com fonte grande; navegador aberto em http://localhost:8000/docs
- [ ] `demo_automatica` testada (é o plano B)

### Personagens

| Pessoa | Papel | O que faz na demo |
|---|---|---|
| carla | escrevente | pede as retificações e dispara a execução |
| ana | oficial | cadastra aprovadores e aprova |
| bruno | substituto | segundo aprovador |

Todas as operações são sobre o ato de nascimento `11111101552026100001200000000011` do snapshot de exemplo (dados fictícios).

### Atalhos

| Atalho | O que faz |
|---|---|
| `cadastrar ID PAPEL` | gera a chave em `chaves_aprovadores/` (host) e envia só a chave pública ao servidor |
| `criar CAMPO VALOR` | carla pede uma retificação; mostra quórum e regras; guarda o id em `$OP` |
| `alterar OP CAMPO VALOR` | carla troca o valor pedido (`PUT /operacoes/{id}`) |
| `revisar OP` | CLI do aprovador baixa a operação e confere os hashes localmente |
| `aprovar OP ID` / `recusar OP ID` | CLI monta o envelope, assina com a chave local e envia |
| `executar OP` | carla pede a execução |
| `ver OP` | estado e aprovações atuais |
| `auditoria OP` | linha do tempo da operação, reconstruída do ledger |
| `reenviar OP [OUTRA_OP]` | pega uma aprovação já gravada no ledger e reenvia (ataque de replay) |
| `insider_conteudo OP VALOR` | UPDATE direto no banco, como administrador, trocando o valor pedido |
| `insider_ledger` | superusuário desliga o trigger e adultera um evento do ledger |
| `exportar` / `verificar [ARQ]` | exporta o ledger em JSON Lines e roda o verificador independente |
| `reiniciar` | zera o ambiente |
| `demo_automatica` | roda `scripts/demo.py` num banco separado |

Cada atalho é uma linha de `curl`, de `ref04-aprovador` ou de `psql`. Se perguntarem, dá para abrir `scripts/ao_vivo.sh` e mostrar.

---

## 2. Demo automática

```bash
demo_automatica
```

Ela roda os 5 cenários em sequência, num banco próprio (`ref04_demo`), sem mexer no banco da API. A saída é a mesma de [evidencias/demo_ep2.txt](../evidencias/demo_ep2.txt). Como narrar cada bloco:

1. **Caminho feliz (quórum 1):** "Uma retificação simples exige uma aprovação. Ana assina com a chave dela e a carla executa."
2. **Alteração entre aprovações:** "Ana aprovou; a carla troca o nome. O Bruno tenta aprovar a versão que ele tinha visto: bloqueado por `conteudo_divergente`. A execução também é negada. Só com as duas aprovações sobre a versão nova a operação executa." **Esta é a entrega pedida pelo catálogo.**
3. **Replay, outra operação, autoaprovação:** "A mesma aprovação reenviada, usada em outra operação, ou a solicitante aprovando o próprio pedido: os três são barrados."
4. **Insider no banco:** "Alguém com acesso ao banco troca o valor já aprovado. Na execução, o hash não confere e nada é aplicado."
5. **Ledger:** "A aplicação não consegue apagar eventos (privilégio); o administrador também não (trigger). Um superusuário desliga o trigger e adultera um evento, e a verificação aponta exatamente qual."

O resumo no final lista as 6 tentativas bloqueadas, todas registradas no ledger.

---

## 3. Demo ao vivo, cena a cena

Rode `source scripts/ao_vivo.sh` e `reiniciar` antes de começar.

> **Regra importante:** executar uma operação muda o ato. Uma operação sobre o mesmo ato **criada antes** dessa execução fica com o `hash_alvo` antigo e não pode mais ser aprovada. Por isso, cada cena cria a sua operação logo antes de usar. Siga a ordem abaixo.

### Cena 1: cadastro dos aprovadores (RS05)

```bash
cadastrar ana oficial
cadastrar bruno substituto
cadastrar carla escrevente
ls -l chaves_aprovadores
```

**O que aparece:** `{"registrado":"ana"}` etc., e os três arquivos `.key` com permissão `-rw-------`, no host.

**O que falar:** "A chave privada é gerada na máquina do aprovador e nunca sai de lá; o servidor só recebe a chave pública. Cadastrar um aprovador também vira evento no ledger. A carla é cadastrada só para mostrar depois que ela não consegue aprovar o próprio pedido."

### Cena 2: caminho feliz e política (RF01, RF03, RF04)

```bash
criar registrado.naturalidade "Florianopolis/SC"
revisar $OP
aprovar $OP ana
executar $OP
```

**O que aparece:**

- `criar`: `quorum_exigido: 1` e a regra `R3: retificação de atributo não identificador exige 1 aprovação`;
- `revisar`: o pedido, o hash e `Hashes conferidos localmente: OK`;
- `aprovar`: `estado: aprovada`; `executar`: `estado: executada`.

**O que falar:** "A política só olha atributos verificados: o tipo da operação e o campo afetado, nunca o que a solicitante declara. Antes de assinar, a CLI recalcula os hashes por conta própria. O que a Ana assina é um envelope com o hash do conteúdo, o hash do ato, a versão da política, um nonce e um prazo."

### Cena 3: alteração entre as aprovações (RS01, a entrega do catálogo)

```bash
criar registrado.nome "Helena Ficticia Sorensen Silva"
aprovar $OP ana
alterar $OP registrado.nome "Nome Totalmente Diferente"
auditoria $OP
```

**O que aparece:**

- `criar`: `quorum_exigido: 2` com a regra `R2: retificação de atributo de identidade (registrado.nome)`;
- depois da aprovação da Ana: `em_aprovacao`, falta 1;
- depois da alteração: `estado: criada`, `aprovacoes: []`, faltam 2;
- `auditoria`:
  ```
  7   operacao_criada
  8   aprovacao_registrada   ana
  9   conteudo_alterado      ["ana"]
  ```

**O que falar:** "O nome mudou depois da primeira aprovação. O sistema detecta, registra no ledger quais aprovações foram invalidadas e zera o quórum. A aprovação da Ana era sobre o hash antigo e não vale para o conteúdo novo." (Na demo automática, cenário 2, aparece a aprovação antiga sendo barrada com `conteudo_divergente`.)

Em seguida, completar o fluxo:

```bash
aprovar $OP ana
aprovar $OP bruno
executar $OP
auditoria $OP
```

**O que aparece:** `aprovada` com `["ana","bruno"]`, depois `executada`. A auditoria termina com `operacao_executada ["ana","bruno"]`. **Isso fecha a entrega:** duas aprovações, alteração detectada entre elas e uma cadeia verificável depois da execução (verificada na cena 7).

### Cena 4: servidor ou insider mostra ao aprovador um conteúdo diferente do aprovado

```bash
criar registrado.sexo "M"
aprovar $OP ana
insider_conteudo $OP "X"
revisar $OP
aprovar $OP bruno
```

**O que aparece:** `UPDATE 1`, depois `NÃO ASSINADO: o hash declarado pelo servidor não confere com o conteúdo exibido`, tanto no `revisar` quanto no `aprovar`.

**O que falar:** "Alguém com acesso ao banco trocou o valor pedido depois da primeira aprovação. Quando o Bruno vai revisar, a CLI recalcula o hash do que está vendo, compara com o hash registrado e se recusa a assinar. Mesmo um servidor comprometido não consegue fazer o aprovador assinar algo diferente do que ele vê."

### Cena 5: replay, reutilização e autoaprovação (RS02, RF02)

```bash
OP_ANTERIOR=$OP
criar dados_nascimento.hora_nascimento "08:45:00"
aprovar $OP ana
reenviar $OP
reenviar $OP $OP_ANTERIOR
aprovar $OP carla
```

**O que aparece:**

| Comando | Resultado |
|---|---|
| `aprovar $OP ana` | `aprovada` |
| `reenviar $OP` | `bloqueado: replay` (nonce já utilizado) |
| `reenviar $OP $OP_ANTERIOR` | `bloqueado: envelope_de_outra_operacao` |
| `aprovar $OP carla` | `bloqueado: solicitante_nao_pode_aprovar` |

**O que falar:** "O `reenviar` pega a aprovação da Ana gravada no próprio ledger, com assinatura válida, e manda de novo. O nonce já foi usado: replay. Mandar para outra operação também não funciona, porque o envelope traz o id da operação. E a carla, que pediu, não pode aprovar."

### Cena 6: insider altera o conteúdo já aprovado (RF04, TOCTOU)

Continuando com a operação da cena 5, que está `aprovada`:

```bash
insider_conteudo $OP "23:59:00"
executar $OP
auditoria $OP
```

**O que aparece:** `bloqueado: conteudo_adulterado`. A auditoria mostra:

```
15  operacao_criada
16  aprovacao_registrada   ana
17  tentativa_bloqueada    replay
19  tentativa_bloqueada    solicitante_nao_pode_aprovar
20  tentativa_bloqueada    conteudo_adulterado
```

**O que falar:** "A operação estava aprovada e o insider trocou o valor no banco, no intervalo entre a aprovação e a execução. A execução recalcula o hash do conteúdo armazenado na mesma transação que aplicaria a mudança, e nada é aplicado. Todas as tentativas barradas ficam registradas no ledger." (O seq 18 é o reenvio para a outra operação, registrado na trilha dela.)

### Cena 7: integridade do ledger e verificador independente (RS03, RF05, RF06)

**7a. Verificação e proteções do banco**

```bash
curl -s $API/ledger/verificacao | jq -c .
psql_app   "DELETE FROM eventos"
psql_admin "DELETE FROM eventos"
```

**O que aparece:** `{"integro":true,...}`; depois `permission denied for table eventos` (papel da aplicação) e `ledger append-only: DELETE bloqueado em eventos` (trigger, até para o administrador).

**7b. Verificador independente sobre o ledger exportado**

```bash
exportar
verificar
```

**O que aparece:** `N eventos verificados: ÍNTEGRO`.

**O que falar:** "O verificador é outro programa, rodando fora do servidor. Ele recebe só o arquivo exportado e a chave pública do serviço, recalcula cada hash, confere o encadeamento e valida as assinaturas do serviço e de cada aprovador." (Numa auditoria real, a chave pública do serviço viria por um canal separado, e não da própria API.)

**7c. Adulterar o arquivo exportado**

```bash
# trocar quem executou uma operação
jq -c 'if .tipo=="operacao_executada" then .payload.executado_por="ana" else . end' \
  exportado/ledger.jsonl > exportado/editado.jsonl
verificar exportado/editado.jsonl

# remover um evento do meio
sed '5d' exportado/ledger.jsonl > exportado/sem_evento.jsonl
verificar exportado/sem_evento.jsonl
```

**O que aparece:** `conteúdo de seq N não confere com o hash registrado`; depois `lacuna: esperado seq 5, encontrado seq 6` e `encadeamento quebrado em seq 6`.

**7d. Limitação honesta: truncamento**

```bash
head -n -2 exportado/ledger.jsonl > exportado/truncado.jsonl
verificar exportado/truncado.jsonl
```

**O que aparece:** `ÍNTEGRO`, apesar de faltarem os dois últimos eventos.

**O que falar:** "Remover o final do ledger ainda passa, porque a cadeia que sobra continua consistente. É uma limitação declarada desde a EP1, e a EP3 resolve com checkpoints assinados da raiz de Merkle, exportados para fora do banco."

**7e. Superusuário adultera o banco**

```bash
insider_ledger
curl -s $API/ledger/verificacao | jq -c .
```

**O que aparece:** `ALTER TABLE / UPDATE 1 / ALTER TABLE`, depois `{"integro":false,...,"problemas":["conteúdo de seq N não confere com o hash registrado"]}`.

**O que falar:** "Privilégio e trigger não seguram um superusuário: ele desligou o trigger e alterou o evento. A garantia real é criptográfica, e a verificação aponta o evento adulterado." Depois desta cena, o ledger fica permanentemente não íntegro: rode `reiniciar` antes de outra rodada.

### Cena extra: o ato mudou depois do pedido

Se sobrar tempo (fazer antes da cena 7e):

```bash
criar registrado.naturalidade "Palhoca/SC";  OP_X=$OP
criar dados_nascimento.tipo_parto "cesareo"
aprovar $OP ana
executar $OP
aprovar $OP_X bruno
```

**O que aparece:** `NÃO ASSINADO: o hash do ato-alvo não confere com o estado exibido`.

**O que falar:** "A aprovação também é vinculada ao estado do ato no momento do pedido. Se outra operação mudou o ato, a aprovação dada sobre o estado antigo não serve."

### Visual: Swagger

Em http://localhost:8000/docs aparecem todos os endpoints. Serve para mostrar a API, mas as aprovações precisam da CLI, porque exigem assinatura com a chave local.

---

## 4. Mapa cena e requisito

| Requisito | Onde aparece |
|---|---|
| RF01 política com versão e justificativa | cenas 2 e 3 (`criar`) |
| RF02 separação de funções | cena 5 (autoaprovação) |
| RF03 envelope vinculado ao conteúdo | cenas 2, 4 e extra |
| RF04 execução reverifica tudo | cenas 3 e 6 |
| RF05 eventos registrados (checkpoint: EP3) | `auditoria` em todas as cenas |
| RF06 verificador independente | cena 7b e 7c |
| RF07 visões operacional e de auditoria | `ver`, `auditoria` |
| RS01 alteração invalida aprovações | cena 3 |
| RS02 sem replay ou reutilização | cena 5 |
| RS03 adulteração detectada (truncamento: EP3) | cena 7 |
| RS05 chave privada não transita | cenas 1 e 4 |

## 5. Se algo der errado

| Sintoma | Causa e solução |
|---|---|
| `NÃO ASSINADO: o hash do ato-alvo...` fora da cena extra | operação criada antes de outra execução no mesmo ato; crie uma nova com `criar` |
| `bloqueado: aprovador_desconhecido` | aprovadores não cadastrados (o `reiniciar` apaga o cadastro): rode a cena 1 |
| `command not found: criar` ou `$OP` vazio | terminal novo: rode `source scripts/ao_vivo.sh` de novo |
| `integro: false` logo no começo | sobrou adulteração de um ensaio: `reiniciar` |
| `curl: (7) Failed to connect` | API fora do ar: `docker compose up -d` e aguarde alguns segundos |
| porta 5432 ou 8000 ocupada | outro Postgres ou serviço local: pare-o ou mude as portas em `docker-compose.yml` |
| qualquer falha ao vivo | plano B: `demo_automatica` |
