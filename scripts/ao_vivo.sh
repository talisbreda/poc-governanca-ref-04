# Atalhos para a demonstração ao vivo (zsh ou bash). Ver docs/guia-da-demo.md.
#   cd ref04-governanca && source scripts/ao_vivo.sh
# Requer: docker compose no ar, .venv com o pacote instalado, jq e curl.

RAIZ=$PWD
API=http://localhost:8000
J='content-type: application/json'
NASC=11111101552026100001200000000011      # ato de nascimento do snapshot de exemplo
CHAVES=$RAIZ/chaves_aprovadores             # "máquina do aprovador": fora do container
RESUMO='if .bloqueado then {bloqueado, detalhe}
        else {estado, aprovacoes, quorum_exigido, faltam} end'

source "$RAIZ/.venv/bin/activate"
export REF04_JWT_SECRET=$(grep '^REF04_JWT_SECRET=' "$RAIZ/.env" | cut -d= -f2-)
export REF04_URL=$API

TK_ANA=$(ref04-aprovador token --usuario ana --papel oficial)
TK_CARLA=$(ref04-aprovador token --usuario carla --papel escrevente)

psql_admin() { docker compose -f "$RAIZ/docker-compose.yml" exec -T db psql -U postgres -d ref04 -c "$1"; }
psql_app()   { docker compose -f "$RAIZ/docker-compose.yml" exec -T db psql -U ref04_app -d ref04 -c "$1"; }

# Gera a chave do aprovador localmente e cadastra só a chave pública. Uso: cadastrar ID PAPEL
cadastrar() {
  local pub
  pub=$(ref04-aprovador chaves --id "$1" --dir "$CHAVES" | jq -r .chave_publica)
  curl -s -X POST $API/aprovadores -H "Authorization: Bearer $TK_ANA" -H "$J" \
    -d "{\"id\":\"$1\",\"nome\":\"$1\",\"papel\":\"$2\",\"serventia\":\"s1\",\"chave_publica\":\"$pub\"}"
  echo
}

# carla (escrevente) pede uma retificação. Uso: criar CAMPO VALOR   (define $OP)
criar() {
  local r
  r=$(curl -s -X POST $API/operacoes -H "Authorization: Bearer $TK_CARLA" -H "$J" \
    -d "{\"tipo_operacao\":\"retificacao\",\"matricula\":\"$NASC\",
         \"alteracoes\":[{\"campo\":\"$1\",\"valor_novo\":\"$2\"}],
         \"finalidade\":\"corrigir erro material\",\"justificativa\":\"documento de origem diverge do assento\"}")
  jq '{id_operacao, estado, quorum_exigido, justificativa_quorum}' <<< "$r"
  OP=$(jq -r .id_operacao <<< "$r")
}

# carla troca o valor pedido. Uso: alterar OP CAMPO VALOR
alterar() {
  curl -s -X PUT $API/operacoes/$1 -H "Authorization: Bearer $TK_CARLA" -H "$J" \
    -d "{\"tipo_operacao\":\"retificacao\",\"matricula\":\"$NASC\",
         \"alteracoes\":[{\"campo\":\"$2\",\"valor_novo\":\"$3\"}],
         \"finalidade\":\"corrigir erro material\",\"justificativa\":\"documento de origem diverge do assento\"}" \
    | jq "$RESUMO"
}

ver()      { curl -s $API/operacoes/$1 | jq "$RESUMO"; }
revisar()  { ref04-aprovador revisar "$1"; }
aprovar()  { ref04-aprovador aprovar "$1" --id "$2" --chave "$CHAVES/$2.key" | jq "$RESUMO"; }
recusar()  { ref04-aprovador recusar "$1" --id "$2" --chave "$CHAVES/$2.key" | jq "$RESUMO"; }
executar() { curl -s -X POST $API/operacoes/$1/execucao -H "Authorization: Bearer $TK_CARLA" | jq "$RESUMO"; }

# Linha do tempo da operação, só com o essencial de cada evento. Uso: auditoria OP
auditoria() {
  curl -s $API/operacoes/$1/auditoria | jq -r '.eventos[] | "\(.seq)\t\(.tipo)\t\(
    .payload.motivo // .payload.envelope.aprovador_id // .payload.aprovacoes_invalidadas // .payload.aprovadores // "")"'
}

# Reenvia a primeira aprovação gravada no ledger de OP_ORIGEM. Uso: reenviar OP_ORIGEM [OP_DESTINO]
reenviar() {
  local corpo
  corpo=$(curl -s $API/operacoes/$1/auditoria \
    | jq -c '[.eventos[] | select(.tipo=="aprovacao_registrada")][0].payload')
  curl -s -X POST $API/operacoes/${2:-$1}/decisoes -H "$J" -d "$corpo" | jq "$RESUMO"
}

# Insider com acesso ao banco troca o valor já aprovado. Uso: insider_conteudo OP VALOR
insider_conteudo() {
  psql_admin "UPDATE solicitacoes SET conteudo = jsonb_set(conteudo, '{alteracoes,0,valor_novo}',
              to_jsonb('$2'::text)) WHERE id_operacao = '$1'"
}

# Superusuário desliga o trigger e troca quem executou a primeira operação executada.
insider_ledger() {
  psql_admin "ALTER TABLE eventos DISABLE TRIGGER eventos_sem_alteracao;
              UPDATE eventos SET payload = jsonb_set(payload, '{executado_por}', '\"ana\"')
               WHERE seq = (SELECT min(seq) FROM eventos WHERE tipo = 'operacao_executada');
              ALTER TABLE eventos ENABLE TRIGGER eventos_sem_alteracao;"
}

# Exporta o ledger para exportado/ledger.jsonl e guarda a chave pública do serviço em $CHAVE_SERVICO.
exportar() {
  mkdir -p "$RAIZ/exportado"
  curl -s $API/ledger/exportacao > "$RAIZ/exportado/exportacao.json"
  jq -c '.eventos[]' "$RAIZ/exportado/exportacao.json" > "$RAIZ/exportado/ledger.jsonl"
  CHAVE_SERVICO=$(jq -r .chave_publica_servico "$RAIZ/exportado/exportacao.json")
  echo "$(wc -l < "$RAIZ/exportado/ledger.jsonl") eventos em exportado/ledger.jsonl"
}

verificar() { ref04-verificador "${1:-$RAIZ/exportado/ledger.jsonl}" --chave-servico "$CHAVE_SERVICO"; }

# Apaga o banco e sobe tudo de novo (ledger vazio, 3 atos do snapshot).
reiniciar() {
  docker compose -f "$RAIZ/docker-compose.yml" down -v
  docker compose -f "$RAIZ/docker-compose.yml" up -d
  until curl -sf $API/ledger/verificacao > /dev/null; do sleep 1; done
  rm -rf "$RAIZ/exportado"
  echo "Ambiente zerado."
}

# Roda scripts/demo.py num banco separado (ref04_demo), sem mexer no banco da API.
demo_automatica() {
  docker compose -f "$RAIZ/docker-compose.yml" exec -T db createdb -U postgres ref04_demo 2> /dev/null
  docker compose -f "$RAIZ/docker-compose.yml" exec -T \
    -e REF04_DSN_ADMIN=postgresql://postgres:postgres@db/ref04_demo \
    -e REF04_DSN=postgresql://ref04_app:ref04@db/ref04_demo \
    app python -W ignore scripts/demo.py
}

echo "Atalhos carregados. API em $API."
