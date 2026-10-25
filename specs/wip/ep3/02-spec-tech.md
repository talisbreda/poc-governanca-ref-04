# Spec Técnica: EP3, Desenvolvimento e Validação
**Versão:** 1.0
**Status:** in progress
**Spec funcional:** specs/wip/ep3/01-spec-functional.md

## Decisões de Arquitetura

### D1. Política como catálogo e "vagas" de aprovação (AC-01 a AC-07)
- `politica.py` passa a `VERSAO = "piso-v2"` com um dicionário `CATALOGO` (OP-01 a OP-09: descrição, nível, implementada) e a função `classificar(conteudo) -> {codigo_operacao, nivel_piso, regras_acionadas}`.
- Classificação por campo usa o **atributo exato** (último segmento do caminho), e não substring como na v1:
  - filiação (nível 3, OP-03): caminho com papel `genitor` (`genitor[<id>].<attr>`) ou atributo `filiacao`;
  - identidade (nível 2, OP-02): atributo em `{nome, nome_apos_casamento, sexo, data_nascimento, cpf}`;
  - demais (nível 1, OP-01); cancelamento → OP-04 (nível 3); campos mistos → maior nível.
- A composição exigida vira uma lista de **vagas**, gravada em `operacao_criada`:
  - nível 1: `[{papeis: [oficial, substituto], titular: true}]`
  - nível 2: `[{papeis: [oficial], titular: true}, {papeis: [substituto], titular: true}]`
  - nível 3: as duas do nível 2 + `{papeis: [corregedor], titular: false}`
  - `quorum_exigido = len(vagas)`.
- Na decisão, a aprovação ocupa a primeira vaga compatível. Motivos de bloqueio: papel fora de todas as vagas → `papel_inadequado` (inclui corregedor em nível 1 ou 2); vaga titular e serventia do aprovador diferente da do ato → `serventia_nao_titular`; vaga do papel já ocupada → `papel_ja_representado`. O índice da vaga ocupada vai no payload de `aprovacao_registrada`.
- Execução em `em_aprovacao` cuja vaga pendente é a do corregedor → `corregedor_exigido`; demais casos continuam `estado_invalido:<estado>`.
- **Compatibilidade v1 (AC-04):** eventos `piso-v1` não têm `vagas`. `Operacao` trata `vagas` como opcional e, sem elas, usa a regra antiga (papéis permitidos e contagem). A verificação do ledger não depende da política.

### D2. Serventia no token (AC-08, AC-14)
- `emitir_token(usuario, papel, segredo, serventia=None)` inclui a claim `serventia`. Corregedor não tem serventia.
- Criar e alterar: `token.serventia` deve ser igual a `ato.id_serventia`; senão, `Bloqueio("solicitante_fora_da_serventia")`.
- `operacao_criada` passa a gravar `serventia_titular` (id da serventia, que não é dado pessoal).

### D3. Cadastro governado por endossos (AC-09 a AC-13)
- **Bootstrap:** novo módulo `bootstrap.py` (`python -m ref04.bootstrap <arquivo|->`, aceita stdin). Numa transação com advisory lock: se `aprovadores` estiver vazia, insere todos e anexa `aprovador_registrado {origem: "bootstrap"}`; se não, não faz nada e informa. O Compose roda o bootstrap depois da migração quando `REF04_BOOTSTRAP` aponta para um arquivo.
- **Endosso:** novo modelo `EnvelopeEndosso {versao_envelope, tipo: "endosso_cadastro", hash_aprovador, audiencia, endossante_id, nonce, emitido_em, expira_em}`, em que `hash_aprovador = hash_canonico(dados do novo aprovador)`.
- **`POST /aprovadores`** recebe `{aprovador, endossos[]}`, exige token válido (registra `submetido_por`) e valida, numa transação:
  1. papel `corregedor` → `corregedor_somente_bootstrap`;
  2. id já existente → `aprovador_existente`;
  3. cada endosso: endossante ativo, assinatura, tipo, `hash_aprovador`, audiência, nonce inédito, validade (expiração, emissão no futuro, máximo de 24 h); um endosso inválido → bloqueio com o motivo dele;
  4. deduplicação por endossante;
  5. preenchimento das vagas de OP-05 (oficial e substituto da serventia do novo aprovador, mais corregedor); vaga faltando → `endossos_insuficientes` com a lista no detalhe.
- Sucesso grava `aprovador_registrado {origem: "endossos", endossos: [...]}`. Bloqueio grava `tentativa_bloqueada` com `id_operacao` nulo.
- `Ledger.nonce_usado` passa a buscar o nonce também dentro de `payload.endossos` (containment jsonb).

### D4. Consultas autenticadas (AC-14 a AC-16)
- A dependência `usuario` passa a usar `Header(None)` e devolve **401** quando o token falta ou é inválido (hoje a falta do header gera 422).
- Visão operacional: corregedor ou `usuario.serventia == serventia_titular`; senão, **403**. Para eventos v1 sem `serventia_titular`, só oficial ou corregedor.
- Visão de auditoria: papel `oficial` (da titular) ou `corregedor`; senão, 403.
- Públicos, sem token: `GET /ledger/exportacao`, `GET /ledger/verificacao`, `GET /ledger/checkpoints`, `GET /ledger/provas/{seq}`.
- CLI: `--token` ou variável `REF04_TOKEN`; `decidir()` recebe `headers`.

### D5. `ref_alvo` com HMAC (AC-17)
- `cripto.carregar_ou_criar_segredo(caminho)`: 32 bytes aleatórios, arquivo com permissão 600 (`REF04_CHAVE_HMAC`, padrão `chaves/hmac.key`).
- `ref_alvo = HMAC-SHA256(chave, matricula)[:32 hex]`. `Servico` recebe `chave_hmac`. Eventos antigos mantêm o valor antigo.

### D6. Merkle e checkpoints (AC-18 a AC-21)
- Novo `merkle.py`, no estilo do RFC 6962:
  - folha = `SHA256(0x00 || bytes(hash_evento))`; nó = `SHA256(0x01 || esq || dir)`; árvore vazia = `SHA256("")`;
  - `raiz(folhas)`, `prova_inclusao(m, folhas)` (PATH do RFC 6962, §2.1.1) e `verificar_inclusao(folha, m, n, caminho, raiz)` (algoritmo do RFC 9162, §2.1.3.2).
- Novo `checkpoints.py`:
  - checkpoint = `{versao: 1, tamanho, raiz, hash_ultimo_evento, emitido_em}`, mais `assinatura` do serviço sobre o JSON canônico;
  - append em `<REF04_DIR_CHECKPOINTS>/checkpoints.jsonl` (padrão `checkpoints/`, volume do Compose, fora do banco).
- Emissão depois do commit de `operacao_executada`, de recusa e de `operacao_expirada`, e sob demanda (`POST /ledger/checkpoints`, token de oficial ou corregedor). Falha de escrita gera log `error` e não desfaz a operação.
- Leitura consistente: os appends são serializados pelo advisory lock até o commit, então quem lê vê um prefixo sem lacunas.
- API: `GET /ledger/checkpoints` (lista); `GET /ledger/provas/{seq}?tamanho=N` devolve `{seq, tamanho, hash_evento, caminho}`, com o último checkpoint como padrão.
- Verificador:
  - `--checkpoints arquivo.jsonl`: confere a assinatura de cada checkpoint; `tamanho > eventos` → `truncamento`; raiz ou `hash_ultimo_evento` recalculados diferentes → `checkpoint divergente`;
  - `--prova prova.json`: valida a prova contra o checkpoint de mesmo tamanho.

### D7. Gerador, classificador e integração (AC-22 a AC-28)
- **Novo pacote `ref04/ia/`.**
- **`gerador.py`** (`python -m ref04.ia.gerador --seed S --n N --saida dados/solicitacoes_S.jsonl`): `random.Random(seed)`, sem estado global.
  - Cada linha: atributos verificados (tipo, campos, código e nível do piso, papel do solicitante), sinais calculados (hora local, volume do solicitante em 24 h, rejeições em 30 dias, conflitos da pessoa), `particao` (treino 60%, validação 20%, holdout 20%) e `nivel_rotulo`.
  - Função latente documentada no módulo:
    `escore = nivel_piso + 0,9·fora_expediente + 0,5·log1p(volume) + 0,6·rejeicoes + 0,7·min(conflitos, 3) + 0,8·(fora_expediente·volume≥5) + ruído N(0; 0,35)`;
    `nivel_rotulo = max(nivel_piso, faixa(escore))`, com faixas `<2,2` → 1, `<3,4` → 2, senão 3. Pesos e limiares são constantes nomeadas, calibradas para que entre 15% e 30% dos casos tenham rótulo acima do piso (AC-23).
- **`atributos.py`:** vetor de atributos compartilhado pelo treino e pelo serviço (evita diferença entre treino e produção):
  `nivel_piso, cancelamento, n_campos, tem_identidade, tem_filiacao, fora_expediente, hora_sin, hora_cos, log_volume_24h, rejeicoes_30d, conflitos, papel_*`.
  Não inclui finalidade nem justificativa (AC-28).
- **`treinar.py`** (`python -m ref04.ia.treinar --dados ... --saida modelos/`):
  - baseline: `StandardScaler + LogisticRegression` dentro de `CalibratedClassifierCV(cv=5)`; o método (`sigmoid` ou `isotonic`) é escolhido pelo menor Brier na validação;
  - `--modelo gb` opcional (`HistGradientBoostingClassifier`), se houver tempo;
  - saídas: `modelos/modelo.joblib`, `modelos/metadados.json` (sha256 do modelo, atributos, classes, coeficientes médios para a explicação, seed) e `evidencias/ia_avaliacao.{json,md}` com F1 por classe e macro, Brier multiclasse, ECE top-label com 10 faixas, proporção de elevações e matriz de confusão, além do diagrama de confiabilidade em SVG gerado à mão (sem matplotlib).
- **`modelo.py`:** `ModeloRisco.carregar(dir)` confere o sha256 do arquivo contra `metadados.json` antes do `joblib.load`. Se falhar, ou se o arquivo não existir, o serviço usa só o piso e grava log `warning`.
  - `sugerir(atributos)` → `{versao_modelo, sugestao, probabilidades, explicacao}`;
  - a explicação são as 3 maiores contribuições `coef·x_escalado` da classe sugerida, junto com as regras do piso.
- **Integração em `criar_operacao`:**
  - os sinais são calculados por SQL sobre o ledger: volume = `operacao_criada` do solicitante em 24 h; rejeições = `recusa_registrada` de operações do solicitante em 30 dias;
  - conflitos vêm da nova tabela `conflitos`;
  - hora local em UTC−3 fixo (o Brasil não tem horário de verão desde 2019);
  - `nivel_final = max(nivel_piso, sugestao)`, e as vagas seguem o nível final;
  - o evento grava `ia` (ou `{"aplicada": false}`).
- **Conflitos:** tabela `conflitos(id_pessoa, quantidade)`. A carga lê um mapa opcional `conflitos` do snapshot (o de exemplo passa a ter um) ou, com `--api`, chama `GET /pessoas/{id}/conflitos`.

### D8. Métricas (AC-29, AC-30)
- **`scripts/metricas.py`**, em processo (TestClient), sobre o banco `ref04_metricas`:
  - 30 operações por nível, executadas em sequência (criar, aprovar via funções da CLI, executar);
  - p50 e p95 com `time.perf_counter`; eventos e bytes canônicos por operação;
  - ledgers sintéticos de 100, 1.000 e 10.000 eventos para medir o tempo de `verificar_cadeia`, da raiz de Merkle e da prova (tamanho = `len(caminho)·32` bytes);
  - saída em `evidencias/metricas_ep3.{json,md}`;
  - limitação declarada: a latência não inclui rede.

### D9. Snapshot real (AC-31)
- Executar `scripts/snapshot_ref.py` com o `.env` do aluno e documentar o resultado em `evidencias/snapshot_ref.txt`. Nenhuma mudança de código prevista, salvo correção da URL base.

## Stack e Dependências
- `scikit-learn==1.9.1`: classificador e calibração (previsto desde a EP1)
- `numpy==2.5.4`: dependência do scikit-learn, também usada nas métricas
- `joblib==1.6.0`: persistência do modelo (carregado só depois da conferência do sha256)
- Sem novas dependências para Merkle, HMAC ou checkpoints: `hashlib`, `hmac` e `cryptography` já atendem
- Sem matplotlib: o diagrama de confiabilidade é gerado em SVG, no mesmo estilo dos diagramas do relatório

## Estrutura de Arquivos
**Novos**
- `src/ref04/merkle.py`, `src/ref04/checkpoints.py`, `src/ref04/bootstrap.py`
- `src/ref04/ia/__init__.py`, `gerador.py`, `atributos.py`, `treinar.py`, `modelo.py`
- `scripts/metricas.py`
- `docs/operacoes-criticas.md` (catálogo, AC-01)
- `dados/aprovadores_exemplo.json` (formato do bootstrap; chaves geradas na hora pela demo e pelos testes)
- `tests/test_politica.py`, `test_independencia.py`, `test_cadastro.py`, `test_consultas.py`, `test_merkle.py`, `test_ia.py`

**Modificados**
- `politica.py`, `modelos.py`, `operacao.py`, `servico.py`, `api.py`, `cli.py`, `cripto.py`, `ledger.py`, `verificador.py`, `carga.py`, `fontes.py`
- `sql/001_esquema.sql` (tabela `conflitos` e privilégios)
- `dados/snapshot_exemplo.json` (mapa `conflitos`)
- `tests/conftest.py` (bootstrap no lugar do `POST /aprovadores`, tokens com serventia, corregedor `rui`) e os testes existentes onde o comportamento muda de propósito (quórum de genitor, tokens nas consultas)
- `pyproject.toml`, `docker-compose.yml` (volumes `checkpoints/` e `modelos/`, bootstrap, variáveis), `.env.example`, `.gitignore`
- `scripts/demo.py`, `scripts/ao_vivo.sh`, `docs/guia-da-demo.md`, `docs/comandos-da-demo.md`, `docs/fluxo-do-codigo.md`, `README.md`
- `relatorio/relatorio.html` (EP3)

## Modelos e Schemas
- **`operacao_criada` (v2), campos novos:** `codigo_operacao`, `nivel_piso`, `nivel_final`, `vagas`, `serventia_titular`, `ia`; `quorum_exigido = len(vagas)`; `ref_alvo` com HMAC.
- **`aprovacao_registrada`:** campo novo `vaga: int`.
- **`aprovador_registrado`:** campo novo `origem: "bootstrap" | "endossos"` e `endossos` (quando houver).
- **`tentativa_bloqueada`:** pode ter `id_operacao` nulo (cadastro).
- **Checkpoint:** `{versao, tamanho, raiz, hash_ultimo_evento, emitido_em, assinatura}`.
- **Prova:** `{seq, tamanho, hash_evento, caminho: [hex]}`.
- **Tabela nova:** `conflitos (id_pessoa TEXT PRIMARY KEY, quantidade INTEGER NOT NULL)`, com SELECT, INSERT e UPDATE para `ref04_app`.
- **Papel novo** `corregedor` em `AprovadorEntrada` e em `PAPEIS_APROVADORES`. Corregedores usam `serventia = "corregedoria"`.

## Contrato de API
| Método e rota | Autenticação | Mudança |
|---|---|---|
| `POST /aprovadores` | token válido + endossos | corpo `{aprovador, endossos}`; 201, 409 (bloqueios do D3), 401 |
| `POST /operacoes`, `PUT /operacoes/{id}` | token com serventia | 409 `solicitante_fora_da_serventia` |
| `GET /operacoes/{id}` | token | 401 sem token; 403 fora da serventia (exceto corregedor); resposta ganha `codigo_operacao`, `nivel_piso`, `nivel_final`, `vagas`, `vagas_pendentes`, `ia` |
| `POST /operacoes/{id}/decisoes` | assinatura | novos 409: `serventia_nao_titular`, `papel_ja_representado` |
| `POST /operacoes/{id}/execucao` | token | novo 409: `corregedor_exigido` |
| `GET /operacoes/{id}/auditoria` | oficial ou corregedor | 401 e 403 |
| `GET /ledger/exportacao`, `/ledger/verificacao` | pública | exportação passa a incluir os checkpoints |
| `GET /ledger/checkpoints` | pública | nova |
| `POST /ledger/checkpoints` | oficial ou corregedor | nova; 201 com o checkpoint |
| `GET /ledger/provas/{seq}?tamanho=N` | pública | nova; 404 se `seq > tamanho` ou não houver checkpoint |

## Riscos Técnicos
- **Prazo de uma semana:** a implementação segue a ordem P1 → P4, com um commit por seção do plano; P3 e P4 caem primeiro.
- **Carregar modelo com joblib (pickle) permite execução de código:** sha256 conferido contra `metadados.json` antes do load; o modelo é produzido pela própria PoC; risco declarado.
- **Imagem Docker maior** com scikit-learn e numpy: aceitável para a PoC.
- **Regressões no comportamento existente:** os 27 testes atuais rodam em cada seção; os testes que mudam de propósito são ajustados com o motivo no commit.
- **Diferença entre treino e produção nos atributos:** `atributos.py` é o único lugar que monta o vetor; teste dedicado compara a saída do gerador e a do serviço para o mesmo caso.
- **Classificador sem ganho ou rótulo trivial:** a proporção de elevações é verificada em teste (15% a 30%); um ganho nulo é reportado.
- **Testes lentos com treino:** os testes treinam com N pequeno (cerca de 600); o modelo do relatório usa N maior, fora da suíte.
- **Permissões de arquivos criados pelo container** (`checkpoints/`, `modelos/`): o dono é root, mas são legíveis pelo host; leitura pelo verificador no host testada na demo.

## Decisões Técnicas (resolvidas na aprovação, em 2026-10-25)
1. scikit-learn é dependência do serviço; o modelo só é carregado depois da conferência do sha256.
2. Corregedores usam `serventia = "corregedoria"`.
3. Latência medida em processo, sem rede (limitação declarada no relatório).
4. Nível 1 aceita oficial ou substituto da serventia titular.
