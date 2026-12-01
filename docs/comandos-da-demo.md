# Comandos da demo

Ordem: preparar, subir, demonstrar, visualizar e verificar.

## Preparação

```bash
cd ~/ufsc/poc/ref04-governanca
source scripts/ao_vivo.sh
preparar_modelo
reiniciar
```

## Demo automática

```bash
demo_automatica
OP_IA=$(jq -r '.eventos[] | select(.seq==48) | .id_operacao' exportado/ledger_demo.json)
visualizar_demo 48 $OP_IA
```

## Painel web

```bash
docker compose up -d db
painel            # http://127.0.0.1:8080; Roteiro da demo › Rodar a demo completa
```

## Cena 1: cadastro governado

```bash
ls -l chaves_aprovadores
novo_aprovador eva substituto
endossar eva ana
cadastrar_aprovador eva ana
endossar eva bruno; endossar eva rui
cadastrar_aprovador eva ana bruno rui
```

## Cena 2: caminho feliz e catálogo

```bash
criar registrado.naturalidade "Florianopolis/SC"
revisar $OP
aprovar $OP ana
executar $OP
```

## Cena 3: alteração entre as aprovações

```bash
criar registrado.nome "Helena Ficticia Sorensen Silva"
aprovar $OP ana
alterar $OP registrado.nome "Nome Totalmente Diferente"
auditoria $OP
```

```bash
aprovar $OP ana; aprovar $OP bruno; executar $OP
```

## Cena 4: conteúdo trocado antes da segunda aprovação

```bash
criar registrado.sexo "M"
aprovar $OP ana
insider_conteudo $OP "X"
revisar $OP
aprovar $OP bruno
```

## Cena 5: outra serventia, replay, reutilização e autoaprovação

```bash
OP_ANTERIOR=$OP
criar dados_nascimento.hora_nascimento "08:45:00"
aprovar $OP davi
aprovar $OP ana
reenviar $OP
reenviar $OP $OP_ANTERIOR
aprovar $OP carla
```

## Cena 6: conteúdo trocado depois de aprovado

```bash
insider_conteudo $OP "23:59:00"
executar $OP
auditoria $OP
```

## Cena 7: filiação exige o registrador externo

```bash
criar "$GENITOR" "Marta Ficticia Sorensen Lima"
aprovar $OP ana; aprovar $OP bruno
executar $OP
aprovar $OP rui; executar $OP
```

## Extra: ato alterado depois do pedido

```bash
criar registrado.naturalidade "Palhoca/SC";  OP_X=$OP
criar dados_nascimento.tipo_parto "cesareo"
aprovar $OP ana; executar $OP
aprovar $OP_X bruno
```

## Cena 8: ledger, checkpoints e verificador

```bash
curl -s $API/ledger/verificacao | jq -c .
psql_app "DELETE FROM eventos"; psql_admin "DELETE FROM eventos"
checkpoint
exportar
visualizar 5
verificar
prova 5
```

```bash
jq -c 'if .tipo=="operacao_executada" then .payload.executado_por="ana" else . end' exportado/ledger.jsonl > exportado/editado.jsonl
verificar exportado/editado.jsonl
```

```bash
head -n -2 exportado/ledger.jsonl > exportado/truncado.jsonl
verificar exportado/truncado.jsonl
ref04-verificador exportado/truncado.jsonl --chave-servico "$CHAVE_SERVICO"
```

```bash
insider_trunca 2
curl -s $API/ledger/verificacao | jq -c .
```

```bash
insider_apaga_checkpoints
exportar
verificar_sem_testemunha
verificar
```

## Cena 9: classificador de risco

```bash
reiniciar
ativar_ia
criar_como zeca registrado.naturalidade "Palhoca/SC"
recusar $OP ana
criar_como zeca dados_nascimento.tipo_parto "cesareo"
recusar $OP ana
criar_como zeca registrado.naturalidade "Biguacu/SC"
```

## Recomeçar

```bash
reiniciar
```
