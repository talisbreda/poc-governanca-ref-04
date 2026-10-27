# Atalhos para a demonstração ao vivo (zsh ou bash). Ver docs/guia-da-demo.md.
#   cd ref04-governanca && source scripts/ao_vivo.sh && reiniciar
# Requer: docker compose, .venv com o pacote instalado, jq e curl.

RAIZ=$PWD
API=http://localhost:8000
J='content-type: application/json'
NASC=11111101552026100001200000000011                    # ato de nascimento do snapshot de exemplo
SERV=6ebd7bfa-0bbf-43a8-831e-7d8eb37915e1                # serventia dona dos atos do snapshot
GENITOR='genitor[b1000000-0000-4000-8000-000000000002].nome'
CHAVES=$RAIZ/chaves_aprovadores                          # "máquina dos aprovadores": fora do container
EXP=$RAIZ/exportado
RESUMO='if .bloqueado then {bloqueado, detalhe}
        else {estado, nivel: "\(.nivel_piso) -> \(.nivel_final)", aprovacoes, vagas_pendentes} end'

source "$RAIZ/.venv/bin/activate"
export REF04_JWT_SECRET=$(grep '^REF04_JWT_SECRET=' "$RAIZ/.env" | cut -d= -f2-)
export REF04_URL=$API

_tk() {   # zsh não separa palavras em ${...}: os dois casos ficam explícitos
  if [ -n "$3" ]; then ref04-aprovador token --usuario "$1" --papel "$2" --serventia "$3"
  else ref04-aprovador token --usuario "$1" --papel "$2"; fi
}
TK_ANA=$(_tk ana oficial $SERV)
TK_CARLA=$(_tk carla escrevente $SERV)
export REF04_TOKEN=$TK_ANA       # a CLI lê as operações com o token da oficial

_dc() { docker compose -f "$RAIZ/docker-compose.yml" "$@"; }
psql_admin() { _dc exec -T db psql -U postgres -d ref04 -c "$1"; }
psql_app()   { _dc exec -T db psql -U ref04_app -d ref04 -c "$1"; }
_esperar_api() { until curl -sf $API/ledger/verificacao > /dev/null; do sleep 1; done; }
_pub() { ref04-aprovador chaves --id "$1" --dir "$CHAVES" | jq -r .chave_publica; }

# Gera as chaves dos aprovadores iniciais no host e faz o bootstrap pela entrada padrão do container.
preparar() {
  mkdir -p "$EXP"
  jq -n --arg serv $SERV --arg ana "$(_pub ana)" --arg bruno "$(_pub bruno)" --arg carla "$(_pub carla)" \
        --arg davi "$(_pub davi)" --arg rui "$(_pub rui)" '{aprovadores: [
    {id: "ana",   nome: "Ana",   papel: "oficial",    serventia: $serv,             chave_publica: $ana},
    {id: "bruno", nome: "Bruno", papel: "substituto", serventia: $serv,             chave_publica: $bruno},
    {id: "carla", nome: "Carla", papel: "escrevente", serventia: $serv,             chave_publica: $carla},
    {id: "davi",  nome: "Davi",  papel: "oficial",    serventia: "serventia-outra", chave_publica: $davi},
    {id: "rui",   nome: "Rui",   papel: "corregedor", serventia: "corregedoria",    chave_publica: $rui}]}' \
    | _dc exec -T app python -m ref04.bootstrap -
}

# Apaga o banco e sobe tudo de novo, sem o modelo de risco (cenas previsíveis), com o bootstrap feito.
reiniciar() {
  _dc down -v
  REF04_MODELO_ATIVO=sem-modelo _dc up -d
  _esperar_api
  rm -rf "$EXP"
  preparar
  echo "Ambiente zerado (IA desligada)."
}

# Liga o classificador de risco sem apagar o banco (reinicia só a API).
ativar_ia() {
  REF04_MODELO_ATIVO=modelos _dc up -d --force-recreate app
  _esperar_api
  echo "IA ligada: nível final = max(piso, sugestão)."
}

# Solicitação de retificação. Uso: criar CAMPO VALOR (como carla)   |   criar_como USUARIO CAMPO VALOR
criar_como() {
  local r
  r=$(curl -s -X POST $API/operacoes -H "Authorization: Bearer $(_tk "$1" escrevente $SERV)" -H "$J" \
    -d "{\"tipo_operacao\":\"retificacao\",\"matricula\":\"$NASC\",
         \"alteracoes\":[{\"campo\":\"$2\",\"valor_novo\":\"$3\"}],
         \"finalidade\":\"corrigir erro material\",\"justificativa\":\"documento de origem diverge do assento\"}")
  jq '{id_operacao, codigo_operacao, nivel: "\(.nivel_piso) -> \(.nivel_final)", vagas_pendentes, justificativa_quorum,
       ia: (if .ia.aplicada then {sugestao: .ia.sugestao, probabilidades: .ia.probabilidades,
                                  explicacao: .ia.explicacao, sinais: .ia.sinais} else null end)}' <<< "$r"
  OP=$(jq -r .id_operacao <<< "$r")
}
criar() { criar_como carla "$@"; }

# carla troca o valor pedido. Uso: alterar OP CAMPO VALOR
alterar() {
  curl -s -X PUT $API/operacoes/$1 -H "Authorization: Bearer $TK_CARLA" -H "$J" \
    -d "{\"tipo_operacao\":\"retificacao\",\"matricula\":\"$NASC\",
         \"alteracoes\":[{\"campo\":\"$2\",\"valor_novo\":\"$3\"}],
         \"finalidade\":\"corrigir erro material\",\"justificativa\":\"documento de origem diverge do assento\"}" \
    | jq "$RESUMO"
}

ver()      { curl -s $API/operacoes/$1 -H "Authorization: Bearer $TK_ANA" | jq "$RESUMO"; }
revisar()  { ref04-aprovador revisar "$1"; }
aprovar()  { ref04-aprovador aprovar "$1" --id "$2" --chave "$CHAVES/$2.key" | jq "$RESUMO"; }
recusar()  { ref04-aprovador recusar "$1" --id "$2" --chave "$CHAVES/$2.key" | jq "$RESUMO"; }
executar() { curl -s -X POST $API/operacoes/$1/execucao -H "Authorization: Bearer $TK_CARLA" | jq "$RESUMO"; }

# Linha do tempo da operação, reconstruída do ledger (visão de auditoria: oficial ou corregedor).
auditoria() {
  curl -s $API/operacoes/$1/auditoria -H "Authorization: Bearer $TK_ANA" | jq -r '.eventos[] | "\(.seq)\t\(.tipo)\t\(
    .payload.motivo // .payload.envelope.aprovador_id // .payload.aprovacoes_invalidadas // .payload.aprovadores // "")"'
}

# Reenvia a primeira aprovação gravada no ledger de OP_ORIGEM. Uso: reenviar OP_ORIGEM [OP_DESTINO]
reenviar() {
  local corpo
  corpo=$(curl -s $API/operacoes/$1/auditoria -H "Authorization: Bearer $TK_ANA" \
    | jq -c '[.eventos[] | select(.tipo=="aprovacao_registrada")][0].payload | {envelope, assinatura}')
  curl -s -X POST $API/operacoes/${2:-$1}/decisoes -H "$J" -d "$corpo" | jq "$RESUMO"
}

# Cadastro governado. Uso: novo_aprovador ID PAPEL; endossar ID ENDOSSANTE; cadastrar_aprovador ID E1 [E2 ...]
novo_aprovador() {
  mkdir -p "$EXP"
  jq -n --arg id "$1" --arg papel "$2" --arg serv $SERV --arg pub "$(_pub "$1")" \
    '{id: $id, nome: $id, papel: $papel, serventia: $serv, chave_publica: $pub}' > "$EXP/$1.json"
  echo "dados de $1 em exportado/$1.json (chave privada em chaves_aprovadores/$1.key)"
}
endossar() {
  ref04-aprovador endossar --id "$2" --chave "$CHAVES/$2.key" --dados "$EXP/$1.json" --saida "$EXP/endosso_$1_$2.json"
}
cadastrar_aprovador() {
  local id=$1 e
  local arquivos=()
  shift
  for e in "$@"; do arquivos+=("$EXP/endosso_${id}_$e.json"); done
  ref04-aprovador cadastrar-aprovador --dados "$EXP/$id.json" --endossos "${arquivos[@]}"
}

# Insider com acesso ao banco troca o valor já aprovado. Uso: insider_conteudo OP VALOR
insider_conteudo() {
  psql_admin "UPDATE solicitacoes SET conteudo = jsonb_set(conteudo, '{alteracoes,0,valor_novo}',
              to_jsonb('$2'::text)) WHERE id_operacao = '$1'"
}

# Superusuário desliga o trigger e apaga os N últimos eventos do ledger. Uso: insider_trunca N
insider_trunca() {
  psql_admin "ALTER TABLE eventos DISABLE TRIGGER eventos_sem_alteracao;
              DELETE FROM eventos WHERE seq > (SELECT max(seq) - $1 FROM eventos);
              ALTER TABLE eventos ENABLE TRIGGER eventos_sem_alteracao;"
}

# Checkpoint sob demanda (oficial). Uso: checkpoint
checkpoint() {
  curl -s -X POST $API/ledger/checkpoints -H "Authorization: Bearer $TK_ANA" | jq '{tamanho, raiz, emitido_em}'
}

# Exporta ledger e checkpoints (rotas públicas) para exportado/ e guarda a chave pública em $CHAVE_SERVICO.
exportar() {
  mkdir -p "$EXP"
  curl -s $API/ledger/exportacao > "$EXP/exportacao.json"
  jq -c '.eventos[]' "$EXP/exportacao.json" > "$EXP/ledger.jsonl"
  jq -c '.checkpoints[]' "$EXP/exportacao.json" > "$EXP/checkpoints.jsonl"
  CHAVE_SERVICO=$(jq -r .chave_publica_servico "$EXP/exportacao.json")
  echo "$(wc -l < "$EXP/ledger.jsonl") eventos e $(wc -l < "$EXP/checkpoints.jsonl") checkpoints em exportado/"
}

# Verificador independente. Uso: verificar [ARQUIVO_LEDGER] [--prova arquivo]
verificar() {
  local ledger=${1:-$EXP/ledger.jsonl}
  [ $# -gt 0 ] && shift
  ref04-verificador "$ledger" --chave-servico "$CHAVE_SERVICO" --checkpoints "$EXP/checkpoints.jsonl" "$@"
}

# Prova de inclusão do evento SEQ, verificada offline contra os checkpoints. Uso: prova SEQ
prova() {
  curl -s $API/ledger/provas/$1 > "$EXP/prova_$1.json"
  jq -c '{seq, tamanho, hashes_no_caminho: (.caminho | length)}' "$EXP/prova_$1.json"
  verificar "$EXP/ledger.jsonl" --prova "$EXP/prova_$1.json"
}

# Roda scripts/demo.py num banco separado (ref04_demo), sem mexer no banco da API.
demo_automatica() {
  _dc exec -T -e REF04_DSN_ADMIN=postgresql://postgres:postgres@db/ref04_demo \
    -e REF04_DSN=postgresql://ref04_app:ref04@db/ref04_demo app python -W ignore scripts/demo.py
}

echo "Atalhos carregados. API em $API. Para começar do zero: reiniciar"
