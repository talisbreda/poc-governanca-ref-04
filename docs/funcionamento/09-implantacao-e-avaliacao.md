# 9. Implantação, operação e avaliação

## 9.1 Subindo o sistema

```bash
cp .env.example .env                  # ajuste REF04_JWT_SECRET
docker compose up --build -d          # Postgres + migração + carga + bootstrap (opcional) + API em :8000
```

O serviço `app` do Compose executa, em ordem:
1. `python -m ref04.migracao`: cria o papel `ref04_app` e o esquema (idempotente);
2. `python -m ref04.carga --snapshot $REF04_SNAPSHOT`: carrega os atos e os conflitos;
3. `python -m ref04.bootstrap $REF04_BOOTSTRAP`, se a variável apontar para um arquivo;
4. `uvicorn ref04.api:criar_app_env --factory`: sobe a API.

A API conecta ao banco como `ref04_app` (sem UPDATE nem DELETE em `eventos`); a migração usa o administrador.

`criar_app_env` monta o serviço:
- carrega (ou cria) a chave do serviço e a chave do HMAC;
- prepara o repositório de checkpoints, com a testemunha quando `REF04_DIR_TESTEMUNHA` está definida (`repositorio_de_checkpoints`);
- tenta carregar o modelo com a chave pública do modelo (sem chave ou sem modelo válido, sobe só com o piso e registra um aviso);
- se `REF04_INTERVALO_CHECKPOINT > 0`, cria um segundo `Servico`, com conexão própria, para o agendador de checkpoints, que é iniciado e parado junto com a aplicação.

Documentação interativa da API: `http://localhost:8000/docs`.

## 9.2 Variáveis de ambiente

| Variável | Padrão | Função |
|---|---|---|
| `REF04_DSN` | (Compose) | conexão da aplicação, como `ref04_app` |
| `REF04_DSN_ADMIN` | (Compose) | conexão administrativa, para migração |
| `REF04_JWT_SECRET` | obrigatória | segredo HS256 dos tokens de desenvolvimento |
| `REF04_AUDIENCIA` | `ref04-gateway` | audiência esperada nos envelopes e endossos |
| `REF04_CHAVE_SERVICO` | `chaves/servico.key` | chave Ed25519 do serviço (eventos e checkpoints) |
| `REF04_CHAVE_HMAC` | `chaves/hmac.key` | segredo do pseudônimo `ref_alvo` |
| `REF04_DIR_CHECKPOINTS` | `checkpoints` | diretório do `checkpoints.jsonl`, fora do banco |
| `REF04_DIR_TESTEMUNHA` | vazio (no Compose, `testemunha`) | diretório da testemunha, que recebe uma cópia de cada checkpoint; vazio desliga |
| `REF04_INTERVALO_CHECKPOINT` | `300` | segundos entre checkpoints periódicos; `0` desliga |
| `REF04_MODELO` | `modelos` | diretório do modelo; no Compose, `REF04_MODELO_ATIVO=sem-modelo` desliga a IA |
| `REF04_CHAVE_MODELO` | `chaves/modelo.pub` | chave pública que valida os metadados do modelo |
| `REF04_SNAPSHOT` | `dados/snapshot_exemplo.json` | atos carregados na subida |
| `REF04_BOOTSTRAP` | vazio | arquivo de aprovadores iniciais |
| `REF_API_URL`, `REF_API_TOKEN` | vazios | API do REF, só para o snapshot real |

## 9.3 Chaves e arquivos: quem guarda o quê

| Arquivo | O que é | Quem tem acesso | No git? |
|---|---|---|---|
| `chaves/servico.key` | chave privada do serviço | o serviço | não |
| `chaves/hmac.key` | segredo do HMAC do pseudônimo | o serviço | não |
| `chaves/modelo.pub` | chave pública do modelo | o serviço (só leitura) | não |
| `chaves_modelo/modelo.key` | chave privada do modelo | quem prepara o modelo; **fora do container** | não |
| `chaves_aprovadores/*.key` ou equivalente | chave privada de cada aprovador | só o aprovador | não |
| `modelos/modelo.joblib`, `metadados.json` | modelo e metadados assinados | o serviço | não |
| `checkpoints/checkpoints.jsonl` | checkpoints assinados | o serviço escreve e lê | não |
| `testemunha/checkpoints.jsonl` | cópia dos checkpoints | o serviço só escreve; o auditor lê; em produção, em outro domínio de confiança | não |
| `dados/solicitacoes_*.jsonl` | dataset sintético | reproduzível pela seed | não |
| `.env` | segredos e configuração | operador | não |

Todas as chaves privadas e segredos são gravados com permissão 600.

Pastas criadas pelo container (`chaves/`, `checkpoints/`, `testemunha/`) pertencem ao root no host. Os arquivos podem ser lidos do host, mas, para gravar neles: `sudo chown -R $(id -u):$(id -g) chaves checkpoints testemunha`.

## 9.4 Preparando o modelo

```bash
python scripts/preparar_modelo.py --n 10000 --seed 42
```

Detalhes no documento 7, seção 7.5. O preparo é uma etapa explícita: nem a demo nem a API treinam modelo sozinhas.

## 9.5 Demonstrações

**Automática** (`scripts/demo.py`): recria o banco `ref04_demo` (separado do da API), carrega o snapshot e roda 9 cenas em processo, com relógio fixo para ser reproduzível:

| Cena | O que mostra |
|---|---|
| 1 | caminho feliz: OP-01, uma aprovação, execução |
| 2 | conteúdo alterado entre aprovações: aprovação antiga barrada (`conteudo_divergente`) |
| 3 | replay, reutilização em outra operação e autoaprovação |
| 4 | filiação (OP-03, nível 3): `registrador_externo_exigido` até o registrador externo aprovar |
| 5 | cadastro governado: oficial sozinho barrado; com três endossos, efetivado |
| 6 | insider com acesso ao banco troca o valor aprovado: `conteudo_adulterado` |
| 7 | cena adversarial: oficial tenta fechar sozinha uma operação de nível 2 |
| 8 | cena de IA: às 22h, com volume e conflitos, uma OP-01 sobe para o nível 3 e exige registrador externo |
| 9 | integridade: checkpoint, exportação, DELETE bloqueado, truncamento por superusuário detectado; com o arquivo de checkpoints do servidor apagado, a testemunha ainda detecta |

O modelo é ligado só na cena 8, para que as outras mostrem o piso de forma previsível. Sem modelo válido, a demo encerra com código 2 e a instrução de preparo; `--sem-modelo` pula a cena explicitamente e `--preparar` treina antes. A cena 9 grava `exportado/ledger_demo.json`, usado para gerar a página de visualização da cadeia.

```bash
python scripts/demo.py | tee evidencias/demo_ep4.txt
```

**Ao vivo** (`scripts/ao_vivo.sh`, para zsh ou bash): atalhos sobre a API real em container (`reiniciar`, `criar`, `aprovar`, `executar`, `auditoria`, `endossar`, `insider_conteudo`, `insider_trunca`, `insider_apaga_checkpoints`, `checkpoint`, `exportar`, `verificar`, `verificar_sem_testemunha`, `prova`, `ativar_ia`...). Roteiro em `docs/guia-da-demo.md` e colinha em `docs/comandos-da-demo.md`.

**Painel web** (`python -m ref04.painel`, em http://127.0.0.1:8080): interface gráfica num banco próprio (`ref04_painel`). Dá para agir como cada pessoa da serventia (pedir, revisar, aprovar, recusar, alterar, executar), cadastrar aprovadores por endossos, fazer os ataques de insider, auditar o ledger e rodar o roteiro da demo automática passo a passo ou inteiro. As ações passam pelas rotas da API em processo, com o token de quem age, e as assinaturas são feitas pelo painel depois de conferir os hashes, como a CLI do aprovador. O relógio é simulado: começa em 06/11/2026 10:00 (Brasília), anda com o tempo real e pode ser adiantado. O painel escuta só em 127.0.0.1, porque guarda as chaves de todas as pessoas e a credencial de administrador do banco. Detalhes no [README](../../README.md#painel-web).

## 9.6 Testes

```bash
docker compose exec db createdb -U postgres ref04_test
.venv/bin/python -m pytest -q
```

330 testes contra **Postgres real** (papéis, privilégios e triggers iguais aos da aplicação). O `conftest.py` monta um `Ambiente` com o serviço real, relógio controlável e aprovadores via bootstrap; os mocks ficam restritos à API externa (`httpx.MockTransport`).

| Arquivo | Cobre |
|---|---|
| `test_canonico.py` | canonicalização e hash |
| `test_politica.py` | catálogo, classificação e vagas |
| `test_fluxo.py` | fluxo completo, estados, visões |
| `test_independencia.py` | vagas, serventia titular, registrador externo, aprovador desativado |
| `test_cadastro.py`, `test_identidade.py` | bootstrap, endossos, tokens |
| `test_consultas.py`, `test_privacidade.py` | 401/403, exportação sem dados pessoais, HMAC |
| `test_adversarial.py` | ataques ao processo e ao banco |
| `test_falhas.py` | falhas e robustez (catálogo F e R) |
| `test_merkle.py` | árvore, provas, truncamento |
| `test_checkpoints.py` | emissão, checkpoint periódico, repositório |
| `test_testemunha.py` | cópia na testemunha, falhas de gravação, configuração, comparação das fontes no verificador |
| `test_avaliacao.py` | runner da avaliação e leitura do catálogo |
| `test_excecao.py` | exceção de quórum: regra, fluxos, defesas e checagens do verificador |
| `test_ia.py` | gerador, treino, assinatura do modelo, integração, nível nunca abaixo do piso |
| `test_ria02.py` | cenários de manipulação |
| `test_visualizar.py` | página da cadeia e lista de permissão |
| `test_cli.py`, `test_carga.py`, `test_executor_api.py` | CLI, carga, executor da API com mock |
| `test_demo.py`, `test_preparar_modelo.py`, `test_snapshot_ref.py`, `test_metricas.py` | scripts |
| `test_painel.py` | painel web: roteiro inteiro, equivalente manual de cada passo, modo automático, papéis, insider, auditoria, relógio e rotas |

## 9.7 Avaliação reproduzível

`docs/metodologia-avaliacao.md` define o modelo de ameaça e um catálogo de **48 itens**:
- 22 falhas (F-01 a F-22): adulteração do ledger, checkpoints, provas, concorrência, aprovador desativado, aprovação expirada, modelo ausente ou adulterado, testemunha indisponível;
- 23 ataques (A-01 a A-23): TOCTOU, alteração que muda os campos, replay, reutilização, autoaprovação, papel fora da vaga, assinatura forjada, servidor enganoso, privilégios, triggers, superusuário (inclusive apagando os checkpoints do servidor) e abusos da exceção de quórum;
- 3 riscos aceitos (R-01 conluio com quórum completo, R-02 mesma pessoa com dois cadastros, R-03 desativação direto no banco para ganhar a exceção de quórum).

Cada item aponta o nodeid exato de um teste. O runner cruza o catálogo com o resultado real do pytest:

```bash
python scripts/avaliacao.py                       # roda a suíte
python scripts/avaliacao.py --junit junit.xml     # ou lê um JUnit já gerado
```

Ele grava `evidencias/avaliacao_ep4.{json,md}` e sai com 0 só se todo item estiver `passou` ou `risco_aceito`. Item com teste falho, pulado, não executado ou inexistente torna a avaliação incompleta. Resultado atual: 48 itens, 45 passaram, 3 riscos aceitos, `completo: true`.

## 9.8 Métricas de custo (`scripts/metricas.py`)

Medidas em processo, sem rede, no banco `ref04_metricas`:

| Nível | Aprovações | p50 | p95 | Eventos por operação | Bytes por operação |
|---|---|---|---|---|---|
| 1 | 1 | 75 ms | 97 ms | 3 | 2.972 |
| 2 | 2 | 119 ms | 144 ms | 4 | 4.032 |
| 3 | 3 | 151 ms | 172 ms | 5 | 5.191 |

| Eventos no ledger | Verificação completa | Raiz de Merkle | Prova | Verificar a prova |
|---|---|---|---|---|
| 100 | 21 ms | 0,16 ms | 7 hashes (224 B) | 0,009 ms |
| 1.000 | 212 ms | 1,5 ms | 10 hashes (320 B) | 0,012 ms |
| 10.000 | 2.119 ms | 15 ms | 14 hashes (448 B) | 0,017 ms |

Cada aprovação acrescenta cerca de 40 ms, um evento e 1 KB. A verificação completa cresce linearmente, dominada pelas assinaturas Ed25519; a prova de inclusão cresce com log₂ n.

## 9.9 Verificação independente, passo a passo

```bash
curl -s localhost:8000/ledger/exportacao > exportacao.json
jq -c '.eventos[]'     exportacao.json > ledger.jsonl
jq -c '.checkpoints[]' exportacao.json > checkpoints.jsonl
ref04-verificador ledger.jsonl --chave-servico "$(jq -r .chave_publica_servico exportacao.json)" \
  --checkpoints checkpoints.jsonl --testemunha testemunha/checkpoints.jsonl
```

Para uma prova de inclusão: `curl -s localhost:8000/ledger/provas/12 > prova.json` e acrescentar `--prova prova.json`.

A cópia da testemunha é lida direto do volume dela, nunca pela API: é o que permite detectar um truncamento mesmo quando o arquivo de checkpoints do servidor foi apagado. Num cenário real, o auditor também guarda a chave pública do serviço por conta própria, em vez de recebê-la na mesma exportação que está verificando.
