# Comandos da demo

## Preparação

```bash
cd ~/ufsc/poc/ref04-governanca
docker compose up -d
source scripts/ao_vivo.sh
reiniciar
```

## Demo automática

```bash
demo_automatica
```

## Cena 1: cadastro dos aprovadores

```bash
cadastrar ana oficial
cadastrar bruno substituto
cadastrar carla escrevente
ls -l chaves_aprovadores
```

## Cena 2: caminho feliz e política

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
aprovar $OP ana
aprovar $OP bruno
executar $OP
auditoria $OP
```

## Cena 4: conteúdo trocado antes da segunda aprovação

```bash
criar registrado.sexo "M"
aprovar $OP ana
insider_conteudo $OP "X"
revisar $OP
aprovar $OP bruno
```

## Cena 5: replay, reutilização e autoaprovação

```bash
OP_ANTERIOR=$OP
criar dados_nascimento.hora_nascimento "08:45:00"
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

## Extra: ato alterado depois do pedido

```bash
criar registrado.naturalidade "Palhoca/SC";  OP_X=$OP
criar dados_nascimento.tipo_parto "cesareo"
aprovar $OP ana
executar $OP
aprovar $OP_X bruno
```

## Cena 7a: verificação e proteções do banco

```bash
curl -s $API/ledger/verificacao | jq -c .
psql_app   "DELETE FROM eventos"
psql_admin "DELETE FROM eventos"
```

## Cena 7b: verificador independente

```bash
exportar
verificar
```

## Cena 7c: adulteração do arquivo exportado

```bash
jq -c 'if .tipo=="operacao_executada" then .payload.executado_por="ana" else . end' exportado/ledger.jsonl > exportado/editado.jsonl
verificar exportado/editado.jsonl
```

```bash
sed '5d' exportado/ledger.jsonl > exportado/sem_evento.jsonl
verificar exportado/sem_evento.jsonl
```

## Cena 7d: truncamento

```bash
head -n -2 exportado/ledger.jsonl > exportado/truncado.jsonl
verificar exportado/truncado.jsonl
```

## Cena 7e: superusuário adultera o banco

```bash
insider_ledger
curl -s $API/ledger/verificacao | jq -c .
```

## Recomeçar

```bash
reiniciar
```
