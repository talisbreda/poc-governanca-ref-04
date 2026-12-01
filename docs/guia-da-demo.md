# Guia da demonstração: REF-04

Como preparar o ambiente e demonstrar cada parte da PoC. Para entender o que acontece por dentro, ver [fluxo-do-codigo.md](fluxo-do-codigo.md); para o catálogo de operações, [operacoes-criticas.md](operacoes-criticas.md). A versão só com comandos está em [comandos-da-demo.md](comandos-da-demo.md).

| Forma | Duração | Quando usar |
|---|---|---|
| **Demo automática** (`scripts/demo.py`) | cerca de 2 min | apresentação curta, ou plano B se algo falhar ao vivo |
| **Demo ao vivo** (atalhos de `scripts/ao_vivo.sh`) | 12 a 18 min | mostrar servidor, CLI dos aprovadores e verificador como peças separadas |
| **Painel web** (`painel`, ou `python -m ref04.painel`) | livre | mostrar cada papel numa tela, passo a passo ou em modo automático, sem terminal |

A ordem é sempre a mesma: **preparar** o modelo de risco (uma vez), **subir** o ambiente, **demonstrar**, **visualizar** a cadeia numa página estática e **verificar** com o verificador independente.

---

## 1. Preparação (uma vez, antes da apresentação)

```bash
cd ~/ufsc/poc/ref04-governanca
cp -n .env.example .env                       # se ainda não existir; troque REF04_JWT_SECRET
docker compose up --build -d                  # Postgres + migração + carga + API em :8000
python3 -m venv .venv && .venv/bin/pip install -e ".[teste]"   # CLI e verificador no host
source scripts/ao_vivo.sh
preparar_modelo                               # modelo de risco assinado: 10.000 solicitações, seed 42
```

`preparar_modelo` roda `scripts/preparar_modelo.py --n 10000 --seed 42`. É o mesmo modelo do relatório e da demo automática; não existe modelo menor só para a demo. O script gera as solicitações sintéticas, treina, assina os metadados com a chave privada de `chaves_modelo/` e grava a pública em `chaves/modelo.pub`. Na segunda vez, só confere a assinatura e reaproveita o modelo. Um modelo treinado direto com `ref04.ia.treinar` fica sem assinatura, e o serviço o recusa de propósito.

A CLI dos aprovadores e o verificador rodam **no host**, fora do container do servidor: as chaves dos aprovadores ficam em `chaves_aprovadores/` e a verificação usa só o que é público.

Em todo terminal novo:

```bash
source scripts/ao_vivo.sh     # atalhos, .venv e tokens
reiniciar                     # zera o banco, sobe a API sem IA e faz o bootstrap dos aprovadores
```

**Checklist do dia:**

- [ ] `docker compose ps` mostra `app` e `db` no ar
- [ ] `preparar_modelo` responde "já está assinado e válido" (para a cena da IA e a demo automática)
- [ ] roteiro ensaiado uma vez; `reiniciar` antes de apresentar
- [ ] terminal com fonte grande; navegador em http://localhost:8000/docs
- [ ] `demo_automatica` testada (plano B)

### Personagens

| Pessoa | Papel | Serventia | Na demo |
|---|---|---|---|
| carla | escrevente | titular | pede as operações |
| ana | oficial | titular | aprova; emite checkpoints |
| bruno | substituto | titular | segundo aprovador |
| rui | `registrador_externo` | `externa` | terceiro aprovador no nível 3 |
| davi | oficial | outra serventia | mostra que outra serventia não aprova |
| eva | substituto | titular | cadastrada durante a demo |
| zeca | escrevente | titular | solicitante da cena da IA |

Todas as operações são sobre o ato de nascimento `11111101552026100001200000000011` (dados fictícios).

### Atalhos

| Atalho | O que faz |
|---|---|
| `preparar_modelo` | prepara ou reaproveita o modelo de risco assinado (uma vez, antes de tudo) |
| `reiniciar` | zera o banco e os checkpoints, reconstrói e sobe a API **sem IA** e faz o bootstrap (chaves geradas no host) |
| `ativar_ia` | reinicia só a API com o classificador de risco, sem apagar o banco |
| `criar CAMPO VALOR` / `criar_como USUARIO CAMPO VALOR` | pede uma retificação; mostra código, nível (piso → final), vagas, regras e IA; guarda o id em `$OP` |
| `alterar OP CAMPO VALOR` | carla troca o valor pedido |
| `revisar OP`, `aprovar OP ID`, `recusar OP ID` | CLI do aprovador: confere os hashes localmente e assina |
| `executar OP`, `ver OP`, `auditoria OP` | execução, visão operacional e linha do tempo do ledger |
| `reenviar OP [OUTRA_OP]` | reapresenta uma aprovação já gravada (replay) |
| `novo_aprovador ID PAPEL`, `endossar ID ENDOSSANTE`, `cadastrar_aprovador ID E1 E2 E3` | cadastro governado |
| `insider_conteudo OP VALOR`, `insider_trunca N` | adulterações feitas direto no banco, como superusuário |
| `insider_apaga_checkpoints` | quem controla o servidor apaga o arquivo de checkpoints do servidor (a testemunha fica) |
| `checkpoint`, `exportar`, `verificar [ARQ]`, `prova SEQ` | checkpoint sob demanda, exportação pública, verificador independente (com a cópia da testemunha, lida direto de `testemunha/`) e prova de inclusão |
| `verificar_sem_testemunha [ARQ]` | o mesmo verificador só com os checkpoints do servidor, para comparar |
| `visualizar [SEQ [OP]]` | página estática da cadeia (`exportado/cadeia.html`) a partir da última exportação, com a prova do evento SEQ e o destaque da operação OP |
| `demo_automatica [--sem-modelo]` | roda `scripts/demo.py` no host, num banco separado |
| `visualizar_demo [SEQ [OP]]` | a mesma página, a partir da exportação da demo automática (`exportado/cadeia_demo.html`) |

---

## 2. Demo automática

```bash
demo_automatica
OP_IA=$(jq -r '.eventos[] | select(.seq==48) | .id_operacao' exportado/ledger_demo.json)
visualizar_demo 48 $OP_IA
```

Nove cenários em sequência, num banco próprio (`ref04_demo`); a saída é a de [evidencias/demo_ep4.txt](../evidencias/demo_ep4.txt). A demo usa o modelo de `preparar_modelo` e encerra com a instrução de preparo se ele faltar; `demo_automatica --sem-modelo` pula só a cena da IA. Ela grava a exportação do ledger em `exportado/ledger_demo.json`, e `visualizar_demo` gera a página da cadeia com a prova do evento 48, a execução da operação da cena da IA (é assim que foi gerada [evidencias/cadeia.html](../evidencias/cadeia.html)). A serventia da demo tem só uma oficial (Ana) e um substituto (Bruno), além da escrevente (Carla), que pede mas não aprova:

1. **Caminho feliz (OP-01):** "Retificação simples, nível 1: uma assinatura basta."
2. **Alteração entre aprovações (OP-02):** "Ana aprovou, a carla troca o nome, a aprovação antiga do Bruno é barrada. Só executa com as duas aprovações da versão nova." **Entrega pedida pelo catálogo.**
3. **Replay, reutilização, autoaprovação e papel fora da vaga:** todos barrados; a escrevente não aprova o próprio pedido (`solicitante_nao_pode_aprovar`).
4. **Filiação exige registrador externo (OP-03):** oficial e substituto não bastam; `registrador_externo_exigido` até o Rui aprovar.
5. **Cadastro governado (OP-05):** o oficial sozinho não cadastra; com os três endossos, sim.
6. **Insider no banco:** valor aprovado trocado direto no banco; a execução detecta.
7. **Insider tenta fechar sozinho um nível 2:** a Ana pede a retificação do nome. Como ela é a única oficial, a exceção de quórum reserva para ela a vaga de oficial, e a aprovação dela é aceita ali. A segunda aprovação dela é barrada (`aprovador_repetido`), e a execução fica bloqueada enquanto falta o substituto. "Mesmo na serventia de duas pessoas, ninguém executa sozinho."
8. **IA:** o classificador eleva uma OP-01 para o nível 3, com a explicação dos fatores.
9. **Ledger:** checkpoint sob demanda; um superusuário apaga os últimos eventos e a verificação aponta o truncamento. Em seguida ele apaga também o arquivo de checkpoints do servidor: a verificação só com o servidor passa como íntegra, e a cópia da testemunha ainda revela o truncamento.

---

## 2.1 Painel web

```bash
docker compose up -d db
painel                                         # atalho; ou .venv/bin/python -m ref04.painel
```

Abra http://127.0.0.1:8080. O painel usa um banco próprio (`ref04_painel`), então não interfere na API do Compose nem na demo automática.

- **Roteiro da demo:** "Rodar a demo completa" reinicia o ambiente e executa os 66 passos das 9 cenas com o intervalo escolhido (6 s para apresentar). "Pausar" libera as outras telas para uma ação à mão no meio; "Continuar" retoma. Cada passo também tem o botão "Executar", e a linha "À mão" diz onde fazer o mesmo nas outras telas.
- **Pessoas:** escolha Carla para pedir; Ana, Bruno ou Rui para aprovar. Clique numa operação para ver as vagas, os hashes que o aprovador assina, a sugestão da IA e a linha do tempo. Os botões não filtram nada de propósito: tente aprovar como a Carla o próprio pedido e veja o bloqueio.
- **Insider** e **Auditoria pública:** os ataques da cena 9 e as verificações, com e sem a testemunha, e o botão que abre a página da cadeia.
- **Barra superior:** relógio simulado (+5 min, +1 h, +1 dia, 22:00), IA ligada ou desligada, estado da cadeia e "Reiniciar ambiente".

O registro de atividades, à direita, mostra cada requisição, a resposta e os eventos novos no ledger.

---

## 3. Demo ao vivo, cena a cena

> **Regras importantes**
> - Executar uma operação muda o ato; uma operação sobre o mesmo ato **criada antes** fica com o `hash_alvo` antigo e não pode mais ser aprovada. Siga a ordem.
> - As cenas 1 a 8 rodam **sem IA**, para serem previsíveis: o ato de exemplo tem um participante com conflitos registrados e, com a IA ligada, quase tudo nele sobe de nível. A IA entra só na cena 9.

### Cena 1: cadastro governado (OP-05, RS05)

```bash
ls -l chaves_aprovadores
novo_aprovador eva substituto
endossar eva ana
cadastrar_aprovador eva ana
endossar eva bruno; endossar eva rui
cadastrar_aprovador eva ana bruno rui
```

**O que aparece:** as chaves com `-rw-------` no host; ao endossar, o resumo dos dados e o hash que está sendo assinado; `endossos_insuficientes` ("faltam: substituto, registrador externo"); depois `{"registrado": "eva"}`.

**O que falar:** "A chave privada nasce na máquina de cada aprovador; o servidor só recebe a pública. Na EP2, um oficial sozinho podia cadastrar um aprovador fictício e fechar o quórum. Agora cadastrar aprovador é uma operação crítica: precisa dos endossos assinados do oficial, do substituto e do registrador externo, cada um vinculado aos dados exatos da nova aprovadora."

### Cena 2: caminho feliz e catálogo (OP-01)

```bash
criar registrado.naturalidade "Florianopolis/SC"
revisar $OP
aprovar $OP ana
executar $OP
```

**O que aparece:** `OP-01`, nível `1 -> 1`, vaga "oficial ou substituto", a regra do catálogo; `Hashes conferidos localmente: OK`; `aprovada`, depois `executada`.

**O que falar:** "Esta é a resposta à pergunta da apresentação intermediária: cada pedido é classificado num catálogo de operações críticas. Naturalidade não mexe na identidade: nível 1, uma aprovação."

### Cena 3: alteração entre as aprovações (OP-02, RS01, entrega do catálogo)

```bash
criar registrado.nome "Helena Ficticia Sorensen Silva"
aprovar $OP ana
alterar $OP registrado.nome "Nome Totalmente Diferente"
auditoria $OP
aprovar $OP ana; aprovar $OP bruno; executar $OP
```

**O que aparece:** `OP-02`, vagas "oficial" e "substituto"; depois da alteração, estado `criada` com vagas de novo pendentes; na auditoria, `conteudo_alterado ["ana"]`; no fim, `executada` com `["ana","bruno"]`.

**O que falar:** "Nome é identidade: nível 2, oficial **e** substituto. A alteração depois da primeira aprovação é detectada, registrada e zera o quórum."

### Cena 4: o servidor mostra ao aprovador um conteúdo diferente do aprovado

```bash
criar registrado.sexo "M"
aprovar $OP ana
insider_conteudo $OP "X"
revisar $OP
aprovar $OP bruno
```

**O que aparece:** `NÃO ASSINADO: o hash declarado pelo servidor não confere com o conteúdo exibido`.

**O que falar:** "A CLI do Bruno recalcula o hash do que está vendo. Mesmo um servidor comprometido não consegue fazê-lo assinar algo diferente."

### Cena 5: outra serventia, replay, reutilização e autoaprovação (RF02, RS02)

```bash
OP_ANTERIOR=$OP
criar dados_nascimento.hora_nascimento "08:45:00"
aprovar $OP davi
aprovar $OP ana
reenviar $OP
reenviar $OP $OP_ANTERIOR
aprovar $OP carla
```

**O que aparece:** `serventia_nao_titular`; `aprovada`; `replay`; `envelope_de_outra_operacao`; `solicitante_nao_pode_aprovar`.

### Cena 6: insider altera o conteúdo já aprovado (RF04, TOCTOU)

```bash
insider_conteudo $OP "23:59:00"
executar $OP
auditoria $OP
```

**O que aparece:** `conteudo_adulterado`; a auditoria lista todas as tentativas bloqueadas da operação.

### Cena 7: filiação exige o registrador externo (OP-03, quórum 3)

```bash
criar "$GENITOR" "Marta Ficticia Sorensen Lima"
aprovar $OP ana; aprovar $OP bruno
executar $OP
aprovar $OP rui; executar $OP
```

**O que aparece:** `OP-03`, nível 3, vagas oficial, substituto e registrador externo; depois de ana e bruno, pendente só "registrador_externo"; `registrador_externo_exigido`; com o Rui, `executada`.

**O que falar:** "Filiação mexe em parentesco e sucessão. O oficial e o substituto são da mesma serventia, e o substituto é subordinado ao oficial; no nível 3 entra alguém de fora da hierarquia. É um controle **proposto**, mais forte que o mínimo legal, e não exige mudança no REF: a escrita continua só com a serventia titular."

### Cena 8: ledger, checkpoints e verificador independente (RS03, RF05, RF06)

```bash
curl -s $API/ledger/verificacao | jq -c .
psql_app "DELETE FROM eventos"; psql_admin "DELETE FROM eventos"
checkpoint
exportar
visualizar 5
verificar
prova 5
jq -c 'if .tipo=="operacao_executada" then .payload.executado_por="ana" else . end' \
  exportado/ledger.jsonl > exportado/editado.jsonl
verificar exportado/editado.jsonl
head -n -2 exportado/ledger.jsonl > exportado/truncado.jsonl
verificar exportado/truncado.jsonl
ref04-verificador exportado/truncado.jsonl --chave-servico "$CHAVE_SERVICO"
insider_trunca 2
curl -s $API/ledger/verificacao | jq -c .
insider_apaga_checkpoints
exportar
verificar_sem_testemunha
verificar
```

**O que aparece, na ordem:** íntegro; `permission denied` e o bloqueio do trigger; checkpoint com tamanho e raiz; exportação; a página da cadeia no navegador, com os eventos, os checkpoints, a raiz de Merkle e a prova do evento 5, tudo verificado só com o arquivo exportado; `ÍNTEGRO`; prova com poucos hashes e `VÁLIDA`; edição apontada; **truncamento detectado com os checkpoints**; o mesmo arquivo truncado **passa como íntegro sem os checkpoints**; superusuário apaga eventos no banco e a própria API aponta o truncamento; depois de apagar também o arquivo de checkpoints do servidor, a verificação sem a testemunha passa como `ÍNTEGRO`, e com a testemunha aparecem o truncamento e os checkpoints `presente na testemunha e ausente no servidor`.

**O que falar:** "Privilégio e trigger não seguram um superusuário; a garantia é criptográfica. O checkpoint é a raiz de Merkle assinada e guardada fora do banco: com ele, apagar o final do ledger deixa de passar despercebido. A prova de inclusão confirma um evento com poucas centenas de bytes, sem baixar o ledger. E se quem ataca controla o servidor inteiro e apaga também os checkpoints? Por isso cada checkpoint tem uma cópia na testemunha, que fica em outro domínio de confiança e o serviço nem lê. **Limites honestos:** eventos posteriores ao último checkpoint ficam descobertos por até 300 segundos; na PoC a testemunha está na mesma máquina; e quem tem a chave do serviço ainda forja checkpoints."

### Cena 9: classificador de risco

```bash
reiniciar
ativar_ia
criar_como zeca registrado.naturalidade "Palhoca/SC"
recusar $OP ana
criar_como zeca dados_nascimento.tipo_parto "cesareo"
recusar $OP ana
criar_como zeca registrado.naturalidade "Biguacu/SC"
```

**O que aparece:** retificações de piso 1 com nível final 2 ou 3; a regra "IA ...: risco eleva para nível N (principais fatores: ...)"; probabilidades, fatores a favor e os sinais (hora, volume, rejeições, conflitos). Com as recusas, as rejeições sobem e o nível vai a 3, passando a exigir o registrador externo.

**O que falar:** "O piso só olha o que é verificável. A IA olha o contexto calculado pelo sistema: o ato envolve uma pessoa com conflitos registrados, o solicitante acumula recusas, a hora pode estar fora do expediente. Ela **só eleva**: nível final é o máximo entre piso e sugestão. Finalidade e justificativa, que o solicitante escreve, nunca entram." O resultado exato depende da hora (fora do expediente pesa), mas a elevação aparece mesmo de dia, por causa dos conflitos.

### Cena extra: o ato mudou depois do pedido

Antes da cena 8, se sobrar tempo:

```bash
criar registrado.naturalidade "Palhoca/SC";  OP_X=$OP
criar dados_nascimento.tipo_parto "cesareo"
aprovar $OP ana; executar $OP
aprovar $OP_X bruno
```

**O que aparece:** `NÃO ASSINADO: o hash do ato-alvo não confere com o estado exibido`.

---

## 4. Mapa cena e requisito

| Requisito | Onde aparece |
|---|---|
| RF01 catálogo e regras | cenas 2, 3, 7 |
| RF02 independência | cenas 1, 5, 7 |
| RF03 envelope vinculado | cenas 2, 4, extra |
| RF04 reverificação na execução | cenas 3, 6 |
| RF05 e RF06 ledger, checkpoints, verificador | cena 8 |
| RF07 visualização da cadeia | cena 8 (`visualizar`) e demo automática (`visualizar_demo`) |
| RS01 alteração invalida aprovações | cena 3 |
| RS02 sem replay | cena 5 |
| RS03 adulteração e truncamento | cena 8 |
| RS04 IA só eleva | cena 9 |
| RS05 chave não transita | cenas 1, 4 |

## 5. Se algo der errado

| Sintoma | Causa e solução |
|---|---|
| `NÃO ASSINADO: o hash do ato-alvo...` fora da cena extra | operação criada antes de outra execução no mesmo ato; crie outra |
| `command not found: criar` ou `$OP` vazio | terminal novo: `source scripts/ao_vivo.sh` |
| `ERRO HTTP 401` na CLI | `REF04_TOKEN` vazio: rode de novo `source scripts/ao_vivo.sh` |
| `aprovador_desconhecido` | sem bootstrap: rode `reiniciar` |
| `integro: false` logo no começo | sobrou adulteração de um ensaio: `reiniciar` |
| níveis maiores que o esperado nas cenas 1 a 8 | a IA está ligada: `reiniciar` sobe sem IA |
| cena 9 sem campo `ia`, ou `ativar_ia` diz "Modelo de risco ausente" | rode `preparar_modelo` e depois `ativar_ia` |
| `demo_automatica` encerra com "Modelo de risco ausente ou inválido" | rode `preparar_modelo`, ou `demo_automatica --sem-modelo` para pular só a cena da IA |
| `preparar_modelo` diz que `chaves/` pertence a outro usuário | a pasta foi criada pelo container: `sudo chown -R $USER chaves` |
| `verificar` acusa truncamento logo depois de `reiniciar` | checkpoints de um ensaio antigo; a versão atual de `reiniciar` os apaga. Recarregue os atalhos (`source scripts/ao_vivo.sh`) e rode `reiniciar` |
| `verificar` mostra `aviso: checkpoint de N eventos ausente na testemunha` | a testemunha estava indisponível ou foi ligada depois desses checkpoints; não é adulteração, e a verificação continua íntegra |
| testes falham com "connection refused" ou erros em massa | `reiniciar` apaga o banco de testes: `docker compose exec db createdb -U postgres ref04_test` |
| qualquer falha ao vivo | plano B: `demo_automatica` |
