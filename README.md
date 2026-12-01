# REF-04: Governança e Evidência de Operações Sensíveis

PoC da disciplina INE5448 (UFSC, 2026-2), Trilha REF. Gateway de governança que exige aprovação
proporcional à criticidade para operações sensíveis sobre atos do registro civil, vincula cada
aprovação ao conteúdo exato e mantém um ledger de evidências verificável de forma independente.

**Estado: EP3 (desenvolvimento e validação).**

- Catálogo de operações críticas em três níveis ([docs/operacoes-criticas.md](docs/operacoes-criticas.md)), com aprovação por vagas: oficial ou substituto; oficial e substituto; mais um registrador externo. Quando ninguém mais na serventia tem o papel de quem pede (níveis 2 e 3), ele ocupa a vaga do próprio papel, e a execução sempre exige outra pessoa.
- Aprovação assinada em Ed25519 no lado do aprovador; envelope vinculado ao conteúdo e ao ato-alvo.
- Cadastro governado de aprovadores por endossos assinados; bootstrap na implantação.
- Execução atômica no registro local, reverificando conteúdo, aprovações e ato.
- Ledger com hash chain, árvore de Merkle (RFC 6962), checkpoints assinados fora do banco, com cópia numa testemunha (outro domínio de confiança), e provas de inclusão; verificador independente que detecta truncamento mesmo com o arquivo de checkpoints do servidor apagado.
- Consultas autenticadas por serventia e papel; pseudônimo do ato com HMAC.
- Classificador de risco calibrado integrado como nível final = max(piso, sugestão).
- Página estática de auditoria da cadeia (`scripts/visualizar.py`), gerada só com a exportação pública.
- Painel web local (`python -m ref04.painel`): age como escrevente, oficial, substituto ou registrador externo, ataca como insider, audita e roda a demo passo a passo ou inteira.
- 330 testes automatizados contra PostgreSQL real e catálogo de avaliação que liga cada ameaça a um teste.

## Componentes

| Módulo | Papel |
|---|---|
| `politica.py` | Catálogo de operações críticas, níveis e vagas de aprovação |
| `servico.py` | Criação, decisão, execução e cadastro, com todas as verificações |
| `operacao.py` | Máquina de estados reconstruída a partir dos eventos |
| `ledger.py`, `merkle.py`, `checkpoints.py` | Eventos encadeados e assinados; raiz de Merkle; checkpoints e provas |
| `verificador.py` | Verificação independente de ledger, checkpoints e provas |
| `cli.py` | Ferramenta do aprovador: confere hashes, assina envelopes e endossos |
| `bootstrap.py` | Aprovadores iniciais na implantação |
| `ia/` | Gerador de solicitações, vetor de atributos, treino e uso do classificador |
| `executores.py`, `fontes.py`, `carga.py` | Registro local ou API do REF (extensão); leitura de atos e conflitos |
| `api.py`, `canonico.py`, `cripto.py` | API HTTP; JSON canônico; Ed25519 e segredos |
| `painel/` | Interface web local: papéis da serventia, insider, auditoria e roteiro da demo |

## Como rodar

```bash
cp .env.example .env                 # ajuste REF04_JWT_SECRET
docker compose up --build -d         # Postgres + migração + carga do snapshot + API em :8000
python3 -m venv .venv && .venv/bin/pip install -e ".[teste]"
```

Documentação interativa em http://localhost:8000/docs. Para o roteiro completo, com bootstrap,
aprovações, cadastro governado, checkpoints e IA, ver [docs/guia-da-demo.md](docs/guia-da-demo.md).

O serviço emite checkpoints periódicos a cada 300 segundos por padrão. Defina
`REF04_INTERVALO_CHECKPOINT=0` para desligar a emissão por tempo. Cada checkpoint também vai para a testemunha
(`REF04_DIR_TESTEMUNHA`, volume `./testemunha` no Compose); vazio desliga.

### Testes, demonstração, IA e métricas

```bash
docker compose exec db createdb -U postgres ref04_test
.venv/bin/python -m pytest -q                       # 330 testes
.venv/bin/python scripts/avaliacao.py               # catálogo de avaliação: evidencias/avaliacao_ep4.*
.venv/bin/python scripts/preparar_modelo.py --n 10000 --seed 42   # modelo assinado, chaves e evidências da IA
.venv/bin/python scripts/ria02.py --seed 42 --n 10000             # manipulação dos sinais: evidencias/ria02.*
.venv/bin/python scripts/demo.py                    # demo automática (banco ref04_demo); --sem-modelo pula a IA
.venv/bin/python scripts/metricas.py                # sobrecarga e custo da verificação: evidencias/metricas_ep3.*
```

A ordem da demonstração é preparar o modelo, subir, demonstrar, visualizar e verificar. Os atalhos
de `scripts/ao_vivo.sh` (`preparar_modelo`, `reiniciar`, `demo_automatica`, `visualizar`,
`verificar`) seguem essa ordem; ver [docs/guia-da-demo.md](docs/guia-da-demo.md).

O modelo preparado por `scripts/preparar_modelo.py` é o mesmo usado pela demo e pelo relatório. A
chave privada fica em `chaves_modelo/` e a pública em `chaves/modelo.pub`. Treinar direto com
`ref04.ia.treinar` grava metadados sem assinatura, que o serviço recusa de propósito.

### Painel web

```bash
docker compose up -d db                 # o painel só precisa do Postgres
.venv/bin/python -m ref04.painel        # http://127.0.0.1:8080 (--porta muda a porta)
```

O painel sobe o gateway em processo, num banco próprio (`ref04_painel`, recriado ao iniciar e em
"Reiniciar ambiente"), com as pessoas da demo e as chaves delas na memória. Cada botão chama as mesmas
rotas da API, com o token de quem age; as aprovações são assinadas depois da conferência local dos
hashes, como faz a CLI. As telas:

- **Pessoas** (Carla, Ana, Bruno, Rui e quem for cadastrado): nova solicitação com a prévia do piso e
  da IA, pendências, operações visíveis e o detalhe de cada uma (vagas, hashes, IA, linha do tempo),
  com aprovar, recusar, alterar, executar e guardar uma versão para assinar depois.
- **Cadastro de aprovador:** proposta, endossos e envio.
- **Insider:** troca de valor no banco, replay e reutilização de aprovação, DELETE, truncamento e
  remoção do arquivo de checkpoints do servidor.
- **Auditoria pública:** verificação pela API e pelo verificador independente (com e sem a
  testemunha), provas de inclusão, checkpoints, exportação e a página da cadeia.
- **Roteiro da demo:** as 9 cenas de `scripts/demo.py` em 66 passos, executáveis um a um, ou a demo
  inteira em modo automático, com pausa. Cada passo indica o botão que faz o mesmo à mão e compara o
  resultado com o esperado.

O registro de atividades mostra, para cada ação, a requisição, a resposta e os eventos que entraram
no ledger. O painel guarda as chaves privadas de todas as pessoas simuladas e usa a credencial de
administrador do banco nas ações de insider: é uma ferramenta de demonstração e escuta só em
127.0.0.1.

### Verificação independente

```bash
curl -s localhost:8000/ledger/exportacao > exportacao.json
jq -c '.eventos[]' exportacao.json > ledger.jsonl
jq -c '.checkpoints[]' exportacao.json > checkpoints.jsonl
ref04-verificador ledger.jsonl --chave-servico "$(jq -r .chave_publica_servico exportacao.json)" \
  --checkpoints checkpoints.jsonl --testemunha testemunha/checkpoints.jsonl   # cópia lida da testemunha
python scripts/visualizar.py --exportacao exportacao.json --checkpoints checkpoints.jsonl \
  --saida cadeia.html --seq 5                        # página estática com a cadeia e a prova do evento 5
```

## Dados

`dados/snapshot_exemplo.json` contém atos fictícios no formato `AtoNoDetalhe` da API do REF e um
mapa fictício de conflitos por pessoa. Para capturar atos da API (somente leitura):

```bash
export REF_API_URL=...  REF_API_TOKEN=...
python scripts/snapshot_ref.py --saida dados/snapshot_ref.json
REF04_SNAPSHOT=dados/snapshot_ref.json docker compose up
```

## Limites declarados

A PoC não determina a validade jurídica do ato nem conclui fraude. O registrador externo no nível 3 é um
controle proposto, mais forte que o mínimo legal, e não exige mudança no REF. Triggers e
privilégios não protegem contra um superusuário: a garantia vem da verificação criptográfica e dos
checkpoints externos, que não cobrem eventos posteriores ao último checkpoint. O carimbo de tempo
é do próprio serviço. Os resultados da IA vêm de dados sintéticos.
