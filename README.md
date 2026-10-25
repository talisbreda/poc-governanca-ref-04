# REF-04: Governança e Evidência de Operações Sensíveis

PoC da disciplina INE5448 (UFSC, 2026-2), Trilha REF. Gateway de governança que exige
aprovação múltipla para operações sensíveis sobre atos do registro civil (retificação e
cancelamento), vincula cada aprovação ao conteúdo exato e mantém um ledger de evidências
verificável de forma independente.

**Estado: EP2 (protótipo inicial).** Implementado: aprovação com quórum por política,
assinatura Ed25519 no lado do aprovador, envelope vinculado ao conteúdo e ao ato-alvo,
máquina de estados derivada do ledger, ledger com hash chain assinado, execução atômica
no registro local e verificador independente. Previsto para a EP3: árvore de Merkle com
checkpoints, gerador de solicitações e classificador de risco calibrado.

## Componentes

| Módulo | Papel |
|---|---|
| `canonico.py` | JSON canônico e SHA-256 (sem floats, chaves ordenadas, UTF-8) |
| `politica.py` | Piso de regras versionado: quórum e papéis exigidos |
| `operacao.py` | Máquina de estados (transitions), reconstruída a partir dos eventos |
| `ledger.py` | Eventos append-only, encadeados por hash e assinados pelo serviço |
| `servico.py` | Criação, decisão e execução, com todas as verificações |
| `executores.py` | Destino da operação: registro local (padrão) ou API do REF (extensão) |
| `fontes.py`, `carga.py` | Leitura de atos do snapshot ou da API do REF |
| `cli.py` | Ferramenta do aprovador: confere os hashes localmente e assina |
| `verificador.py` | Verificação independente de um ledger exportado |
| `api.py` | API HTTP (FastAPI) |

## Como rodar

```bash
cp .env.example .env            # ajuste REF04_JWT_SECRET
docker compose up --build       # Postgres + migração + carga do snapshot + API em :8000
```

Documentação interativa em http://localhost:8000/docs.

### Fluxo pela linha de comando

```bash
export REF04_JWT_SECRET=...      # o mesmo do .env
OFICIAL=$(python -m ref04.cli token --usuario ana --papel oficial)
ESC=$(python -m ref04.cli token --usuario carla --papel escrevente)

python -m ref04.cli chaves --id ana            # gera chaves/ana.key e mostra a chave pública
curl -X POST localhost:8000/aprovadores -H "Authorization: Bearer $OFICIAL" \
  -H 'content-type: application/json' \
  -d '{"id":"ana","nome":"Ana","papel":"oficial","serventia":"s1","chave_publica":"<PUB>"}'

curl -X POST localhost:8000/operacoes -H "Authorization: Bearer $ESC" -H 'content-type: application/json' \
  -d '{"tipo_operacao":"retificacao","matricula":"11111101552026100001200000000011",
       "alteracoes":[{"campo":"dados_nascimento.hora_nascimento","valor_novo":"08:45:00"}],
       "finalidade":"corrigir hora","justificativa":"DNV indica 08:45"}'

python -m ref04.cli revisar <ID>                              # confere hashes localmente
python -m ref04.cli aprovar <ID> --id ana --chave chaves/ana.key
curl -X POST localhost:8000/operacoes/<ID>/execucao -H "Authorization: Bearer $ESC"
curl localhost:8000/ledger/verificacao
```

### Testes e demonstração

```bash
docker compose exec db createdb -U postgres ref04_test
pip install -e ".[teste]"
pytest -v                       # cenários normais e adversariais
python scripts/demo.py          # roteiro da demonstração (recria o banco ref04)
```

## Dados

`dados/snapshot_exemplo.json` contém atos fictícios no formato `AtoNoDetalhe` da API do
REF. Para usar dados da API (somente leitura):

```bash
export REF_API_URL=...  REF_API_TOKEN=...
python scripts/snapshot_ref.py --saida dados/snapshot_ref.json
REF04_SNAPSHOT=dados/snapshot_ref.json docker compose up
```

## Limites declarados

A PoC não determina a validade jurídica do ato nem conclui fraude. Triggers e privilégios
não protegem contra um superusuário do banco: a garantia de integridade vem da verificação
criptográfica. O carimbo de tempo é do próprio serviço. Nesta versão, a remoção dos
últimos eventos do ledger (truncamento) ainda não é detectada; isso virá com os checkpoints
assinados da raiz de Merkle (EP3).
