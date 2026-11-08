# Handoff: PoC REF-04 (INE5448, UFSC), Talis Breda

> Contexto consolidado para continuar o trabalho em outra conversa.
> Atualizado em 07/11/2026, durante a EP4. Repositório: `~/ufsc/poc/ref04-governanca/`, branch `ep3`.
> A versão anterior deste arquivo (estado da EP2) está no histórico do git.

---

## 0. Como usar este arquivo

- Leia as seções 1 a 3 antes de qualquer coisa: quem é o aluno, como ele trabalha e o que é a PoC.
- As seções 5 a 9 descrevem o código como ele está; as seções 12 e 13 dizem o que falta e o que precisa de cuidado.
- Fontes de verdade no repositório: `specs/CONTEXT.md`, `specs/wip/ep4/*` (discovery, spec funcional, spec técnica, plano), `docs/operacoes-criticas.md`, `relatorio/relatorio.html` (relatório cumulativo) e `evidencias/`. As specs da EP3 ficam em `specs/wip/ep3/` como histórico.
- Especificação da API do REF: `~/ufsc/poc/openapi.json` (fora do repositório, 31 rotas). Ela existe, embora o relatório e o catálogo ainda digam que não estava disponível.

---

## 1. Aluno, disciplina e forma de trabalhar

- **Aluno:** Talis Breda, Ciência da Computação, UFSC. Português, estilo prático e direto, prefere entregas concretas.
- **Disciplina:** INE5448, Tópicos Especiais em Aplicações Tecnológicas I (Inteligência Artificial e Segurança da Informação), 2026-2. Professores Jean Everson Martina e Ricardo Felipe Custódio. Avaliação: 20% estudos dirigidos e seminários, 80% PoC. **A PoC é individual.**
- **Regras de escrita (obrigatórias):**
  - **Nunca usar travessões** (o traço longo e o traço médio) em nenhum texto para ele: chat, relatório, slides, comentários, documentação. Reescrever com vírgula, dois-pontos, parênteses ou frases separadas.
  - **Relatórios e slides apresentam só a versão atual** das definições. Não falar em `piso-v1`/`piso-v2` nem em compatibilidade entre versões ("nada foi feito na v1"). A versão continua gravada no ledger, mas não é assunto do relatório.
  - Relatórios enxutos, com poucas páginas. Entrega no Moodle em **PDF**. O relatório é **cumulativo**: o mesmo documento é revisado a cada entrega.
- **Como trabalhar com ele:**
  - Perguntar antes de mudanças grandes de escopo. Numa ocasião um assistente propôs operar direto na API do REF e foi corrigido.
  - Ser honesto sobre limitações e riscos; ele valoriza a crítica (ver seção 13).
  - Usa o framework BRY (Spec Driven Development): `/bry-start`, `/bry-spec`, `/bry-plan`, `/bry-build`, `/bry-finish`. Features novas passam por spec em `specs/wip/<feature>/`; tarefas pequenas, não.
  - Commits: Conventional Commits em inglês, imperativo, prefixados pela branch de trabalho (`[ep3]feat: ...` na EP3, `[ep4]feat: ...` na EP4), com uma mensagem longa explicando o quê e o porquê. Um commit por seção do plano no `/bry-build`.
- **Segredos:** token da API do REF e segredos só em `.env` (no `.gitignore`). Nunca versionar.

---

## 2. Calendário

Cadência: entrega liberada na aula de terça, a aula seguinte é de dúvidas, e o vencimento é no domingo seguinte. Só a EP1 e o workshop tiveram data confirmada; as demais foram derivadas (**confirmar no Moodle**).

| Etapa | Período | Situação em 08/11 |
|---|---|---|
| EP1: Definição e Planejamento | 15/09 a 27/09 | entregue |
| EP2: Arquitetura e Protótipo Inicial | 28/09 a 11/10 | entregue (`relatorio/EP2_REF04_Talis_Breda.pdf`) |
| Apresentação intermediária | 13/10 | feita; feedback: definir "operações críticas" |
| EP3: Desenvolvimento e Validação | 12/10 a 01/11 | PDF gerado (`relatorio/EP3_REF04_Talis_Breda.pdf`); confirmar se foi entregue e se houve feedback |
| **EP4: Consolidação e Avaliação** | **02/11 a 15/11** | **concluída em 08/11; PDF em `relatorio/EP4_REF04_Talis_Breda.pdf`, falta entregar no Moodle** |
| Apresentação de consolidação | 17/11 | |
| Ajustes finais | 18/11 a 30/11 | |
| Workshop | 01/12 | **confirmado**, auditório da FAPEU |

**O que a EP4 exige no relatório**, além do conteúdo anterior revisado: solução e arquitetura finais; funcionamento completo; metodologia de avaliação; testes e resultados; análise das métricas; **testes de falha e adversariais**; limitações; discussão crítica; **comparação entre planejado e realizado**; pendências.

Existe um template de relatório no Moodle de uso obrigatório que nunca foi obtido. O formato atual segue o da EP1.

---

## 3. A PoC: REF-04, Governança e Evidência de Operações Sensíveis

**Problema.** No Registro Eletrônico Federado (REF), operações de alto impacto (retificação, cancelamento, averbação sensível) podem ser feitas por uma única credencial, e as evidências ficam dispersas. Riscos:
1. credencial comprometida ou insider autorizando um ato indevido;
2. alteração do conteúdo entre a aprovação e a execução (TOCTOU) sem detecção.

**Solução.** Um gateway de governança na frente do registro:
- aprovação proporcional à criticidade (níveis 1, 2 e 3, com vagas por papel);
- aprovações assinadas em Ed25519 **na máquina do aprovador**, vinculadas ao hash canônico do conteúdo exato e do ato-alvo;
- execução atômica que reverifica tudo na mesma transação da escrita;
- ledger de evidências append-only: hash chain assinada, árvore de Merkle, checkpoints assinados fora do banco e provas de inclusão, com verificador independente;
- classificador de risco calibrado que pode **elevar**, nunca reduzir, o nível: `nivel_final = max(piso, sugestão)`.

**Entrega demonstrável pedida pelo catálogo da disciplina:** uma operação que exige duas aprovações, detecta alteração do conteúdo entre elas e produz uma cadeia verificável após a execução. Pronta desde a EP2.

---

## 4. O REF (a partir do `openapi.json`) e onde a REF-04 entra

### 4.1 Mundo real
- Registro civil das pessoas naturais, feito por **serventias** (cartórios). Hierarquia: **oficial** (titular da delegação), **substituto** (escolhido e designado pelo oficial, Lei 8.935/94, art. 20) e **escreventes**. As **Corregedorias** dos tribunais fiscalizam as serventias.
- Famílias de atos: **registro** (assento que constitui o fato: nascimento, casamento, óbito, natimorto; cada um com uma **matrícula** de 32 dígitos), **averbação** (lançamento à margem que altera o assento: divórcio, reconhecimento de paternidade, retificação, cancelamento) e **anotação** (remissão a ato posterior, sem alterar).
- Retificação: judicial (Lei 6.015/73, art. 109) ou administrativa, feita pelo próprio oficial (art. 110, redação da Lei 13.484/2017; conferir o texto vigente).
- Formato da matrícula, que importa para o HMAC: `CNS(6) acervo(2) serviço(2) ano(4) tipo_livro(1) livro(5) folha(3) termo(7) DV(2)`. É estruturada e previsível, por isso um hash simples dela é reversível por força bruta.

### 4.2 O que o REF é
"Núcleo Autoritativo da Rede Federada (REF)": API central de uma rede federada de registro civil.
- Staging: `https://staging-infraref.lab.rec.br`; `openapi.json` na raiz e `servers: [{"url": "/app"}]`. A base da API é `https://staging-infraref.lab.rec.br/app`; `/api/v1/docs` é só a documentação e não serve como base. O token de staging fornecido em 07/11 autentica, mas o tenant não tem atos: `/atos` responde 0.
- Autenticação: Bearer JWT **da serventia** (HS256, `sub` e `tenant_id`, sem `exp`). **O REF autentica a serventia, não a pessoa.**
- Isolamento por Row Level Security por tenant. Identidade federada da pessoa: **CPN** (handle `CPN-1` com dígito verificador). Integridade: `hash_integridade` por ato, "cadeia de custódia via SHA-256", `otc_binding` (assinatura por One-Time Code).
- Atores declarados: serventias, entidades fiscalizadoras, terceiros e cidadãos.
- O próprio REF usa HMAC: `hash_unicidade` é o HMAC da chave natural do ato e não é exposto, para não permitir adivinhar o número da DNV/DO. É o mesmo argumento do nosso `ref_alvo`.

### 4.3 Processos do REF
| Processo | Rotas |
|---|---|
| Lavratura | `POST /nascimentos` (cria a pessoa e o CPN), `/casamentos`, `/obitos`, `/natimortos` |
| Comunicação e aceite entre serventias | `GET /comunicacoes`; `POST /atos/{id_ato}/aprovacao` e `/recusa` (aceite da serventia destinatária quando o ato envolve pessoa do acervo dela) |
| Anotações | `GET /atos/{id}/antecessores`, `POST /anotacoes` |
| Vinculação de acervo em papel | `POST/GET /vinculacoes`, `/vinculacoes/{id}/aprovacao` e `/recusa` |
| Averbações | `POST /atos/{matricula}/averbacoes`: **retificação estruturada** (com `alteracoes: [{campo, valor_novo}]`, exclusiva da serventia dona) ou **averbação textual** (sem `alteracoes`, admitida sobre ato de outra serventia, ex.: divórcio). `AverbacaoTipo`: retificacao, anotacao, cancelamento, anotacao_reciproca, anotacao_obito, gemelaridade, divorcio, separacao_judicial, restabelecimento_sociedade_conjugal, nulidade_anulacao_casamento, ausencia, morte_presumida, reconhecimento_paternidade, adocao |
| Consultas | `/atos`, `/atos/{matricula}`, `/atos/{matricula}/trilha`, `/pessoas/...` (por CPF, CPN, nome, id), `/pessoas/{id}/trilha`, `/estados`, `/genitores`, `/descendentes` |
| Conflitos | `GET /pessoas/{id}/conflitos`: relê a história da pessoa e aponta atos que ela não admitiria (só aponta, não anula). Usado como sinal pelo classificador |

### 4.4 Onde a REF-04 entra
O gateway fica **na frente das escritas sensíveis, dentro da serventia**. Acrescenta o que o REF não tem: identidade individual (oficial, substituto, corregedor), quórum vinculado ao conteúdo e evidência verificável do processo de decisão. O token da serventia continua sendo o único que escreve no REF (dentro do executor), sem nenhuma mudança na API.

| Processo do REF | REF-04 | Na PoC |
|---|---|---|
| Retificação estruturada | OP-01, OP-02, OP-03 | implementada |
| Averbação `cancelamento` | OP-04 | implementada |
| `reconhecimento_paternidade` | OP-06 | só no catálogo |
| Alteração de prenome e gênero | OP-07 (sem tipo próprio no REF) | só no catálogo |
| `divorcio`, `separacao_judicial` | OP-08 | só no catálogo |
| Certidão de inteiro teor restrita | OP-09 (o REF tem schemas `Certidao*`, mas nenhuma rota) | só no catálogo |
| (não existe no REF) | OP-05, cadastro de aprovador: interno ao gateway | implementada |
| Leitura de atos e conflitos | fonte de dados ("opção A") | `FonteApiRef` validada contra o staging em 07/11; `/atos` respondeu 0 atos para o tenant do token. Snapshot vazio registrado em `evidencias/snapshot_ref.txt` |
| Aceite entre serventias | **não é substituído**; só serve de evidência na motivação | fora do escopo |
| Lavratura, anotação, vinculação | fora do escopo | |

Ledger do REF e ledger da REF-04 se complementam: o REF guarda a integridade **dos atos**; a REF-04 prova **que a mudança foi autorizada como devia**.

### 4.5 Achados sobre o REF (para motivação e discussão)
- A retificação exige só o token da serventia, sem quórum.
- O único mecanismo de aprovação do REF (`POST /atos/{id_ato}/aprovacao`) não tem corpo (vincula-se ao `id_ato`, não ao conteúdo) e o `AprovacaoSchema` guarda só a posição atual ("mudar de ideia reescreve, não empilha"). **Atenção:** é o aceite entre serventias, não um gate de aprovação de retificações. O relatório da EP3 o chama de "gate de aprovação existente"; reformular como "o único mecanismo de aprovação que o REF tem não vincula conteúdo nem guarda histórico".
- Pela descrição, a averbação textual é admitida sobre ato de outra serventia, e `cancelamento` é um dos tipos. Se o servidor não restringir esse tipo, uma serventia poderia cancelar ato de outra. É leitura da especificação, **não testado**.
- A descrição promete um "feed de auditoria para verificação independente", mas nenhuma rota corresponde a ele.
- **Escrita no staging não foi autorizada pelo tutor**, nem foi confirmado que os dados são sintéticos.

---

## 5. Requisitos (IDs da EP1) e estado atual

| ID | Requisito | Estado |
|---|---|---|
| RF01 | Classificar a solicitação e aplicar a política, registrando a versão | Pronto (catálogo) |
| RF02 | Aprovadores válidos, distintos e independentes | Pronto (vagas, serventia titular, corregedor) |
| RF03 | Aprovação vinculada ao envelope assinado | Pronto |
| RF04 | Executar só com quórum, reverificando na transação da escrita | Pronto no executor local |
| RF05 | Registrar eventos e emitir checkpoint assinado da raiz de Merkle | Pronto |
| RF06 | Verificador independente: cadeia, provas e checkpoints | Pronto |
| RF07 | Visão operacional e de auditoria, com justificativa do quórum | Pronto na saída: JSON com acesso por papel e página estática em HTML/SVG (`scripts/visualizar.py`); falta a página de exemplo gerada pela demo |
| RS01 | Alteração após a primeira aprovação invalida as anteriores | Pronto |
| RS02 | Sem replay ou reutilização | Pronto |
| RS03 | Edição, remoção, reordenação ou truncamento detectados | Pronto, com a janela após o último checkpoint |
| RS04 | Nível final nunca abaixo do piso | Pronto, 0 violações |
| RS05 | Chave privada do aprovador nunca transita pelo serviço | Pronto (inclusive endossos) |
| RIA01 | Classificador calibrado (F1, Brier, ECE, diagrama) | Pronto |
| RIA02 | Resistência à manipulação de atributos declarados | Implementado em `scripts/ria02.py` com quatro cenários; smoke com 600 solicitações teve 0 violações do piso; evidência oficial pendente do modelo de 10.000 |
| RIA03 | Ganho mensurável sobre o piso | Implementado no treino e na avaliação, com taxa de elevação, precisão, recall, distribuição e custo em aprovações; evidência oficial pendente do modelo de 10.000 |
| RNF01 | Um comando; seed; snapshot versionado | Snapshot real tentado em 07/11; o tenant de staging não tem atos, então o snapshot ficou vazio e a evidência registra isso |
| RNF02 | Sobrecarga por política | Pronto |
| RNF03 | Ledger só com hashes e metadados mínimos | Pronto |
| RNF04 | Testes normais e adversariais | Pronto, 250 testes |

Riscos de projeto declarados na EP1: dependência sequencial (IA depende do núcleo); classificador sem ganho sobre o piso; estouro de escopo; erro de implementação criptográfica; indisponibilidade ou mudança da API do REF; resultados otimistas por dados sintéticos.

---

## 6. Decisões de desenho (não reabrir sem motivo)

**IA**
1. **Piso e rótulo separados.** O piso usa só atributos verificados (tipo de operação e campos). O rótulo de treino vem de uma **função latente diferente**, com sinais de contexto e ruído, e nunca fica abaixo do piso.
2. **Atributos verificados e declarados.** Verificados: tipo, campos, papel e serventia do token, dados do ato. Declarados: finalidade e justificativa. **Nem o piso nem a IA usam os declarados.**
3. `nivel_final = max(piso, sugestão)`. A explicação vem das regras acionadas e dos atributos que mais contribuíram, nunca de texto gerado.

**Aprovação**
4. Assinatura no cliente: a CLI recalcula o hash do conteúdo e do ato-alvo e só assina se conferirem com o que o servidor declara.
5. Envelope assinado (11 campos de conteúdo + `versao_envelope`): `id_operacao`, `decisao`, `hash_solicitacao`, `hash_alvo`, `versao_politica`, `finalidade`, `audiencia`, `aprovador_id`, `nonce`, `emitido_em`, `expira_em`.
6. Canonicalização: JSON com chaves ordenadas, sem espaços, UTF-8, **floats proibidos** (inspirado no RFC 8785). Probabilidades da IA vão ao ledger como texto com 4 casas.
7. **Independência proporcional ao nível** (decidida em 25/10/2026, substitui a regra "serventias distintas" da EP1, que conflitava com a exclusividade da serventia dona no REF): nível 2 = oficial e substituto da titular; nível 3 = os dois mais um **corregedor** externo à serventia.
8. **Cadastro de aprovador governado** (OP-05, nível 3) por endossos assinados; aprovadores iniciais, corregedores e novas serventias só por bootstrap.

**Ledger e execução**
9. Hash chain com cada evento assinado pelo serviço. Privilégios e triggers impedem UPDATE/DELETE/TRUNCATE, mas **não seguram um superusuário**: a garantia real é criptográfica. Truncamento detectado por checkpoints assinados fora do banco.
10. Carimbo de tempo do próprio serviço (TSA RFC 3161 como extensão).
11. Execução atômica no registro local: uma transação reverifica conteúdo, aprovações vigentes e alvo, aplica e grava o evento.

**Dados e escopo**
12. **API do REF só como fonte de dados ("opção A").** Operações executam sobre registro local (Postgres) atrás da interface `Executor`. `ExecutorApiRef` é extensão, testada só com `httpx.MockTransport`. Não transformar a PoC em gateway da API real sem o aluno pedir.
13. Exportação do ledger e dos checkpoints é **pública** (só hashes e metadados); auditoria restrita a oficial e corregedor.
14. Fora do escopo: Temporal, Camunda, Keycloak, OPA, HSM, federação real. Sem validade jurídica, sem conclusão de fraude, supervisão humana obrigatória.

**Ressalva obrigatória em relatório e slides:** o corregedor no nível 3 é um **controle proposto**, mais forte que o mínimo legal (art. 110: o oficial retifica sozinho), e não exige mudança no REF, porque a escrita continua só com a serventia titular. **Ainda não validado com o tutor** (ver 12.1).

---

## 7. Catálogo de operações críticas (`docs/operacoes-criticas.md`)

Feito em resposta ao feedback do professor na apresentação intermediária. Critérios: (a) impacto sobre direitos; (b) reversibilidade; (c) competência (oficial sozinho, art. 110, ou efeito próximo de decisão judicial).

| Código | Operação | Nível | Na PoC |
|---|---|---|---|
| OP-01 | Retificação de atributo não identificador (naturalidade, hora e tipo de parto etc.) | 1 | implementada |
| OP-02 | Retificação de identidade (nome, nome_apos_casamento, sexo, data_nascimento, cpf) | 2 | implementada |
| OP-03 | Retificação de filiação (campo de participante `genitor[...]` ou atributo `filiacao`) | 3 | implementada |
| OP-04 | Cancelamento de ato (exclusão lógica) | 3 | implementada |
| OP-05 | Cadastro de aprovador | 3 | implementada |
| OP-06 | Averbação de reconhecimento de paternidade ou maternidade | 3 | só no catálogo |
| OP-07 | Averbação de alteração de prenome e gênero | 2 | só no catálogo |
| OP-08 | Averbação de divórcio ou separação | 2 | só no catálogo |
| OP-09 | Liberação de certidão de inteiro teor com dados restritos | 2 | só no catálogo |

**Vagas** (`politica.vagas_do_nivel`):
- nível 1: `[{papeis: [oficial, substituto], titular: true}]`
- nível 2: `[{papeis: [oficial], titular: true}, {papeis: [substituto], titular: true}]`
- nível 3: as duas do nível 2 + `{papeis: [corregedor], titular: false}`

Classificação pelo **atributo exato** (último segmento do caminho); campos mistos recebem o maior nível; cancelamento é OP-04. Corregedores usam `serventia = "corregedoria"`.

---

## 8. Código (`src/ref04/`, cerca de 2.350 linhas; 250 testes)

**Stack:** Python 3.12, FastAPI 0.143, Pydantic 2.14, transitions 0.9.3, psycopg 3.3, PostgreSQL 16, cryptography 46 (Ed25519), PyJWT 2.7 (HS256), httpx 0.28, scikit-learn 1.9.1, numpy 2.5.4, joblib 1.6.0, pytest 9.1. Docker Compose.

### 8.1 Módulos
| Módulo | Papel |
|---|---|
| `canonico.py` | JSON canônico + SHA-256 |
| `cripto.py` | Ed25519 (gerar, salvar com chmod 600, assinar, verificar); `carregar_ou_criar_segredo` (chave HMAC) |
| `tempo.py` | UTC ISO; relógio injetável |
| `politica.py` | `CATALOGO`, `classificar()`, `codigo_do_campo()`, `vagas_do_nivel()`, `preencher_vaga()` (função pura usada na decisão e no cadastro; levanta `VagaIndisponivel` com `papel_inadequado`, `serventia_nao_titular` ou `papel_ja_representado`) |
| `modelos.py` | `SolicitacaoEntrada`, `Envelope`, `DecisaoEntrada`, `AprovadorEntrada` (papéis oficial, substituto, escrevente, corregedor), `EnvelopeEndosso`, `Endosso`, `CadastroEntrada` |
| `operacao.py` | máquina de estados reconstruída dos eventos; vagas ocupadas e pendentes |
| `servico.py` | criar, alterar, decidir, executar, cadastrar aprovador; sinais e sugestão da IA; visões; checkpoints após término |
| `ledger.py` | `anexar()` com advisory lock 4004; `nonce_usado` busca em envelopes e em `payload.endossos` |
| `merkle.py` | árvore RFC 6962; prova (PATH) e verificação (RFC 9162 §2.1.3.2) |
| `checkpoints.py` | emissão assinada, prova por seq, repositório JSON Lines fora do banco, agendador periódico |
| `verificador.py` | verificação independente: cadeia, assinaturas, `--checkpoints`, `--prova` |
| `bootstrap.py` | aprovadores iniciais (arquivo ou stdin), idempotente, eventos com `origem: bootstrap` |
| `registro.py` | resolve caminhos (`registrado.X`, `nubente[UUID].X`, `genitor[UUID].X`, `bloco.X`) e aplica a operação |
| `executores.py` | `Executor` (Protocol), `ExecutorLocal` (padrão), `ExecutorApiRef` (extensão) |
| `fontes.py`, `carga.py` | `FonteSnapshot`, `FonteApiRef` (leitura); carga de atos e conflitos |
| `api.py` | FastAPI; JWT com `serventia`; 401/403/404/409 |
| `cli.py` | CLI do aprovador |
| `migracao.py`, `db.py` | papéis e esquema; conexão |
| `ia/atributos.py` | vetor único de atributos (treino e serviço) |
| `ia/gerador.py` | solicitações sintéticas por seed, rótulo latente |
| `ia/treinar.py` | treino calibrado, métricas, avaliação de elevações e custo em aprovações, SVG de confiabilidade |
| `ia/modelo.py` | carregamento com sha256, assinatura dos metadados, sugestão e explicação |

### 8.2 Banco (`sql/000_papeis.sql`, `sql/001_esquema.sql`)
- Tabelas: `aprovadores` (com `ativo`), `registros` (alvo local), `solicitacoes` (conteúdo com dados pessoais, fora do ledger), `eventos` (ledger), `conflitos (id_pessoa, quantidade)`.
- Papel `ref04_app`: só SELECT e INSERT em `eventos`; triggers bloqueiam UPDATE, DELETE e TRUNCATE.

### 8.3 Ledger
- Hash do evento = SHA-256 canônico de `{seq, id_operacao, tipo, payload, registrado_em, hash_anterior}`; gênese de 64 zeros; serviço assina `hash_evento`.
- Tipos: `aprovador_registrado` (`origem` bootstrap ou endossos), `operacao_criada`, `conteudo_alterado`, `aprovacao_registrada` (com `vaga`), `recusa_registrada`, `operacao_executada`, `operacao_expirada`, `tentativa_bloqueada` (com `motivo`; `id_operacao` pode ser nulo em cadastro e criação).
- `operacao_criada` grava: hashes, `ref_alvo`, tipo, campos, solicitante, prazo (7 dias), `versao_politica`, `codigo_operacao`, `nivel_piso`, `nivel_final`, `vagas`, `quorum_exigido`, `regras_acionadas`, `serventia_titular`, `ia`.
- **Privacidade:** sem matrícula nem valores. `ref_alvo = HMAC-SHA256(chave_hmac, matricula)[:32 hex]`, chave de 32 bytes em `chaves/hmac.key` (600).
- Estados: `criada`, `em_aprovacao`, `aprovada`, `executada`, `recusada`, `expirada`. Alterar o conteúdo volta a `criada` e zera as aprovações.

### 8.4 Fluxos
- **Criação:** papel pode solicitar; ensaio da operação sobre cópia do ato; solicitante da serventia dona (`solicitante_fora_da_serventia`); classificação; sinais e IA; vagas pelo nível final; evento.
- **Decisão** (transação com lock, nesta ordem): prazo da operação; aprovador ativo; assinatura; mesma operação; nonce (replay); audiência; versão da política; hash do conteúdo; hash do alvo; janela (expirado, emitido no futuro com tolerância de 2 min, validade máxima 24 h); não ser o solicitante; aprovador repetido; vaga; estado. Depois reconfere o alvo no registro.
- **Execução:** prazo; `corregedor_exigido` se só falta o corregedor; estado `aprovada`; hash do conteúdo armazenado contra o aprovado (pega UPDATE direto no banco); aprovações vigentes (ativo, assinatura, conteúdo, expiração, ainda cabe na vaga); hash do alvo; aplica e grava. Depois do commit, checkpoint.
- **Bloqueios:** a tentativa é desfeita e o bloqueio é gravado depois, em transação própria. Motivos novos da EP3: `serventia_nao_titular`, `papel_ja_representado`, `papel_inadequado`, `corregedor_exigido`, `endossos_insuficientes`, `solicitante_fora_da_serventia`, `corregedor_somente_bootstrap`, `aprovador_existente`, `endosso_de_outro_cadastro`, `endossante_desconhecido`, `endosso_expirado`.
- **Cadastro (OP-05):** corregedor só por bootstrap; id inédito; cada endosso validado (endossante ativo, assinatura, nonce, audiência, `hash_aprovador`, janela); deduplicação por endossante; vagas do nível 3 na serventia do novo aprovador.

### 8.5 API
| Rota | Acesso |
|---|---|
| `POST /aprovadores` | token + endossos |
| `POST /operacoes`, `PUT /operacoes/{id}` | token com serventia |
| `GET /operacoes/{id}` | 401 sem token; 403 fora da serventia (exceto corregedor) |
| `POST /operacoes/{id}/decisoes` | assinatura Ed25519 (sem token) |
| `POST /operacoes/{id}/execucao` | token |
| `GET /operacoes/{id}/auditoria` | oficial da titular ou corregedor |
| `GET /ledger/exportacao`, `/ledger/verificacao`, `/ledger/checkpoints`, `/ledger/provas/{seq}?tamanho=N` | públicas |
| `POST /ledger/checkpoints` | oficial ou corregedor |

### 8.6 CLI (`ref04-aprovador`)
`chaves`, `revisar`, `aprovar`, `recusar`, `endossar` (assina o hash dos dados do novo aprovador), `cadastrar-aprovador`, `token` (JWT de desenvolvimento, com `--serventia`). Token por `--token` ou `REF04_TOKEN`.

### 8.7 Merkle e checkpoints
- Folha = `SHA256(0x00 || hash_evento)`; nó = `SHA256(0x01 || esq || dir)`; vazia = `SHA256("")`. Os prefixos separam folha de nó e evitam forjar folha com um nó interno (segunda pré-imagem). Testado contra os vetores do Certificate Transparency.
- Checkpoint `{versao, tamanho, raiz, hash_ultimo_evento, emitido_em, assinatura}` em `checkpoints/checkpoints.jsonl`, emitido ao fim de cada operação (execução, recusa, expiração) e sob demanda. Falha de escrita gera log de erro e não desfaz a operação.
- Checkpoint periódico em `api.py` (`AgendadorCheckpoints`): tarefa de fundo com intervalo `REF04_INTERVALO_CHECKPOINT` (padrão 300 s; `0` desliga). Emite só se o tamanho ou a raiz mudou. Testado em `tests/test_checkpoints.py`.
- Verificador com checkpoints aponta: assinatura inválida, `truncamento` (checkpoint maior que o ledger), `checkpoint divergente` (raiz ou último evento).
- Para a banca: **quem detecta truncamento é o checkpoint externo**; a Merkle acrescenta provas de inclusão em log₂ n (448 B para 10.000 eventos). Provas de consistência (RFC 6962) estão fora do escopo; o verificador recalcula a árvore inteira.

### 8.8 IA
- **Gerador** (`python -m ref04.ia.gerador --seed 42 --n 5000 --saida dados/solicitacoes_42.jsonl`): sorteia ato do snapshot, tipo (10% cancelamento), campos, hora (18% fora do expediente), volume em 24 h (8% rajadas), recusas em 30 dias, conflitos e papel. Função latente:
  `escore = piso + 0,9·fora_expediente + 0,5·log(1+volume) + 0,6·recusas + 0,7·min(conflitos,3) + 0,8·(fora_expediente e volume≥5) + N(0; 0,35)`; `rótulo = max(piso, faixa(escore))`, limiares 2,2 e 3,4. Seed 42: 25,3% acima do piso. Partições 60/20/20.
- **Atributos:** `nivel_piso, cancelamento, n_campos, tem_identidade, tem_filiacao, fora_expediente, hora_sin, hora_cos, log_volume_24h, rejeicoes_30d, conflitos, papel_*`. Sem finalidade nem justificativa.
- **Treino:** `StandardScaler + LogisticRegression` em `CalibratedClassifierCV(cv=5)`; método escolhido pelo Brier na validação (isotonic 0,1808 contra sigmoid 0,1841). `--modelo gb` (HistGradientBoosting) existe, mas não foi avaliado. Saídas: `modelos/modelo.joblib`, `modelos/metadados.json` (sha256, atributos, coeficientes médios), `evidencias/ia_avaliacao.{json,md}`, `evidencias/ia_confiabilidade.svg` (SVG feito à mão).
- **Serviço:** sinais calculados pelo sistema (volume e recusas por SQL sobre o ledger, conflitos pela tabela, hora em UTC−3). Grava versão do modelo, sugestão, probabilidades, sinais e os 3 atributos que mais puxaram para a classe. Sem modelo, com sha256 errado, metadados sem assinatura ou assinatura inválida: só o piso e `ia: {aplicada: false}`.
- **Metadados assinados (EP4):** `metadados.json` é canônico, com números como texto de 6 casas, e a assinatura Ed25519 cobre todos os campos exceto `assinatura`. Chave privada dedicada em `chaves_modelo/modelo.key`, fora do container; pública em `chaves/modelo.pub`, lida por `REF04_CHAVE_MODELO`. Metadados adulterados ou sem assinatura são recusados.
- **Avaliação (RIA03):** `treinar.avaliar` calcula taxa de elevação, precisão e recall das elevações, distribuição dos níveis finais e custo em aprovações; `relatorio_md` reflete essas métricas.
- **Modelo final:** `scripts/preparar_modelo.py --n 10000 --seed 42` gera as solicitações, treina, assina os metadados e grava em `modelos/`. Ainda não foi executado com 10.000; os smokes usam 600 solicitações em `/tmp/opencode/pm`.

### 8.9 Scripts da EP4
| Script | Papel |
|---|---|
| `scripts/preparar_modelo.py` | gera 10.000 solicitações com seed 42, treina, assina os metadados e grava em `modelos/` |
| `scripts/avaliacao.py` | valida o catálogo de 38 itens, lê o JUnit e grava `evidencias/avaliacao_ep4.{json,md}` |
| `scripts/ria02.py` | quatro cenários de manipulação, métricas, deltas e gráfico SVG |
| `scripts/visualizar.py` | página HTML/SVG estática do RF07 a partir da exportação |
| `scripts/snapshot_ref.py` | snapshot da API do REF com evidência de sucesso, falha ou configuração ausente, sem vazar o token |

---

## 9. Resultados (EP3 e EP4 parcial)

**Testes:** 177 de 177 (`evidencias/testes_ep3.txt`, 26/10/2026).

**Classificador** (holdout de 981, seed 42):
| Métrica | Valor |
|---|---|
| F1 níveis 1, 2, 3 | 0,914 · 0,901 · 0,906 |
| F1 macro | 0,907 |
| Brier | 0,163 |
| ECE (10 faixas) | 0,061 |
| Acurácia do piso | 0,749 |
| Acurácia de max(piso, IA) | 0,905 |
| Elevações: necessárias, corretas, indevidas, omitidas | 246 · 177 · 8 · 69 (precisão 96%, recall 72%) |
| Violações do piso | 0 |

Diagrama de confiabilidade (acurácia > confiança em todas as faixas, ou seja, **subconfiante**): 0,5 a 0,6 (conf 0,56, acc 0,76); 0,6 a 0,7 (0,65 e 0,68); 0,7 a 0,8 (0,76 e 0,80); 0,8 a 0,9 (0,85 e 0,94); 0,9 a 1,0 (0,98 e 1,00).

**Sobrecarga** (em processo, sem rede, 30 operações por nível; inclui checkpoint):
| Nível | p50 | p95 | Eventos/op | Bytes/op |
|---|---|---|---|---|
| 1 | 75 ms | 97 ms | 3 | 2.972 |
| 2 | 119 ms | 144 ms | 4 | 4.032 |
| 3 | 151 ms | 172 ms | 5 | 5.191 |

**Verificação:**
| Eventos | Completa | Raiz | Prova | Verificar prova |
|---|---|---|---|---|
| 100 | 21 ms | 0,16 ms | 7 hashes, 224 B | 0,009 ms |
| 1.000 | 212 ms | 1,5 ms | 10 hashes, 320 B | 0,012 ms |
| 10.000 | 2.119 ms | 15 ms | 14 hashes, 448 B | 0,017 ms |

**Demo automática** (`evidencias/demo_ep3.txt`): 7 cenários (caminho feliz OP-01; alteração entre aprovações OP-02; replay e autoaprovação; filiação com `corregedor_exigido` até o corregedor aprovar; cadastro barrado e depois efetivado; UPDATE direto barrado; truncamento de 3 eventos detectado após checkpoint sob demanda). Ao final: 31 eventos, 8 bloqueios, 4 checkpoints. **Não tem cena de IA.** A demo ao vivo (`scripts/ao_vivo.sh`) tem: sobe sem modelo e `ativar_ia` liga o classificador para uma cena final.

### EP4 parcial (07/11, antes do modelo de 10.000)
| Item | Resultado |
|---|---|
| Suíte completa | 250 testes passando |
| Catálogo de avaliação | 38 itens (A-15 acrescentado em 07/11); na última execução do runner, 36 passaram e 2 riscos aceitos |
| RIA02, smoke com 600 solicitações | 110 no holdout, 4 cenários, 0 violações do piso |
| RIA03, smoke com 600 solicitações | taxa de elevação 18,2%, precisão 95,0%, recall 70,4%, 25 aprovações extras, 0 violações |
| RF07 | 11 testes do visualizador; página íntegra, sem checkpoints, vazia, adulterada e prova fora do checkpoint cobertas |
| Snapshot real | token aceito em 07/11, mas o tenant de staging tem 0 atos; snapshot vazio e evidência registrados |
| Modelo oficial | pendente de `scripts/preparar_modelo.py --n 10000 --seed 42` |
| Evidências oficiais | RIA02, RIA03, demo e PDF pendentes do modelo oficial |

Os números de RIA02 e RIA03 acima são smoke, não evidência oficial. O modelo de 600 solicitações fica em `/tmp/opencode/pm` e não é versionado.

---

## 10. Como rodar

```bash
cp .env.example .env                 # ajustar REF04_JWT_SECRET
docker compose up --build -d         # Postgres + migração + carga + (bootstrap se REF04_BOOTSTRAP) + API :8000
python3 -m venv .venv && .venv/bin/pip install -e ".[teste]"
docker compose exec db createdb -U postgres ref04_test
.venv/bin/python -m pytest -q                       # 250 testes (DSNs: REF04_DSN_ADMIN_TESTE, REF04_DSN_TESTE)
.venv/bin/python scripts/preparar_modelo.py --n 10000 --seed 42   # modelo oficial, uma vez
.venv/bin/python scripts/demo.py                    # demo automática, banco ref04_demo
.venv/bin/python scripts/ria02.py                   # cenários de manipulação
.venv/bin/python scripts/avaliacao.py               # catálogo e evidência de avaliação
.venv/bin/python scripts/visualizar.py --exportacao exportado/ledger.json
.venv/bin/python scripts/snapshot_ref.py            # snapshot real, grava a tentativa em evidencias/
.venv/bin/python -m ref04.ia.gerador --seed 42 --n 5000 --saida dados/solicitacoes_42.jsonl
.venv/bin/python -m ref04.ia.treinar --dados dados/solicitacoes_42.jsonl
.venv/bin/python scripts/metricas.py                # banco ref04_metricas
source scripts/ao_vivo.sh && reiniciar              # demo ao vivo (zsh), ver docs/guia-da-demo.md
```

`REF_API_URL` no staging é `https://staging-infraref.lab.rec.br/app`. A URL `/api/v1/docs` é só a documentação e retorna 404 quando usada como base da API. O `scripts/snapshot_ref.py` lê as variáveis do ambiente e não carrega o `.env` sozinho; exporte antes com `set -a; source .env; set +a`.

Verificação independente:
```bash
curl -s localhost:8000/ledger/exportacao > exportacao.json
jq -c '.eventos[]' exportacao.json > ledger.jsonl
jq -c '.checkpoints[]' exportacao.json > checkpoints.jsonl
ref04-verificador ledger.jsonl --chave-servico "$(jq -r .chave_publica_servico exportacao.json)" --checkpoints checkpoints.jsonl
```

Variáveis (`.env.example`): `REF04_JWT_SECRET`, `REF04_AUDIENCIA`, `REF04_CHAVE_SERVICO`, `REF04_CHAVE_HMAC`, `REF04_DIR_CHECKPOINTS`, `REF04_MODELO` (no Compose, `REF04_MODELO_ATIVO=sem-modelo` desliga a IA), `REF04_CHAVE_MODELO`, `REF04_INTERVALO_CHECKPOINT`, `REF04_SNAPSHOT`, `REF04_BOOTSTRAP`, `REF_API_URL`, `REF_API_TOKEN`.

Fora do git (`.gitignore`): `.env`, `chaves/`, `chaves_aprovadores/`, `chaves_modelo/`, `checkpoints/`, `modelos/`, `exportado/`, `dados/snapshot_ref.json`, `dados/solicitacoes_*.jsonl`. Arquivos criados pelo container (`chaves/`, `checkpoints/`) pertencem ao root no host; o bootstrap da demo ao vivo vai por stdin por isso.

**Relatório:** `relatorio/relatorio.html` (HTML com SVGs feitos à mão) convertido em PDF com Chrome headless. PDFs: `relatorio/EP2_REF04_Talis_Breda.pdf`, `relatorio/EP3_REF04_Talis_Breda.pdf`. Outros documentos: `docs/guia-da-demo.md`, `docs/comandos-da-demo.md`, `docs/fluxo-do-codigo.md`, `docs/operacoes-criticas.md`.

---

## 11. Histórico do git (branch `ep3`, ainda não mesclada em `main`)

```
c687ec6 [ep4]feat: add ledger visualization
ba31260 [ep4]feat: complete ria03
c38d13f [ep4]feat: add ria02
b8f30b9 [ep4]feat: add evaluation catalog and runner
d630a3b [ep4]test: add failure scenarios
6f94da4 [ep4]feat: add periodic checkpoint
9979f98 [ep4]feat: sign model metadata
3db5773 [ep4]refactor: remove compatibility with piso-v1
129a1dc [ep4]docs: add EP4 specs and update handoff
e60669f [ep3]docs: defer real REF API snapshot to EP4
0049c03 [ep3]docs: update demo, guides and report for EP3
c5ac3e2 [ep3]feat: add first EP3 metrics for overhead and verification cost
a29e800 [ep3]feat: add calibrated risk classifier integrated as max(floor, suggestion)
d9bfee1 [ep3]feat: add seeded request generator with latent risk label
90910cd [ep3]feat: add Merkle tree, signed checkpoints and inclusion proofs
2d1f80f [ep3]feat: require authentication on reads and HMAC target pseudonym
5697a99 [ep3]feat: add approver independence slots and quorum 3
b297e00 [ep3]feat: add governed approver registration with endorsements
9ad9068 [ep3]feat: add critical operations catalog and piso-v2 policy
59fa76d [ep3]chore: add machine learning dependencies
13c05c5 [main]chore: add REF-04 PoC state at EP2
```

A spec da EP3 continua em `specs/wip/ep3/` (todas as tarefas feitas, exceto a TASK-25). Mover para `specs/done/ep3/` ao fechar (`/bry-finish`). A EP4 está em `specs/wip/ep4/`: `discovery.md`, `01-spec-functional.md` (aprovada), `02-spec-tech.md` (aprovada) e `03-plan.md` (48 tarefas em 10 seções; S0 a S8 concluídas e S9 parcial). Os commits da EP4 usam o prefixo `[ep4]`.

Em 07/11, a TASK-41 (`scripts/snapshot_ref.py` e `tests/test_snapshot_ref.py`) está implementada e com a evidência real gerada, mas ainda não commitada. O commit da visualização (`c687ec6`) deixou a TASK-38 aberta porque a página de exemplo depende da demo da S9.

---

## 12. Pendências para a EP4

### 12.1 Validar o corregedor com o tutor (decisão pendente)
O aluno quer confirmar a viabilidade com o tutor. Argumentos, por ordem de força:
1. Oficial e substituto não são independentes: o substituto é designado pelo oficial (Lei 8.935/94, art. 20). O nível 2 segura um insider, não um conluio interno.
2. O ator existe: as corregedorias fiscalizam serventias, e o REF lista "Entidades Fiscalizadoras" como ator.
3. Não muda o REF: o corregedor só autoriza no gateway.
4. É escolha declarada, mais forte que o mínimo legal (art. 110).

Perguntas ao tutor: aceita como controle proposto? As entidades fiscalizadoras têm credencial própria no REF? É aceitável o corregedor ver o conteúdo (dados pessoais) para aprovar?

Alternativas, se recusar:
- (B) oficial de outra serventia (expõe dados entre serventias, contra o RLS);
- (C) oficial + substituto + prazo de contestação com notificação e veto da corregedoria (mais fraco: detecta, não impede);
- (D) nível 3 igual ao nível 2 (perde o quórum 3 da EP1).

Trocar custa pouco: a mudança fica em `vagas_do_nivel()`, no bootstrap e nos testes de independência. Ideia de trabalho futuro: a corregedoria como custódia dos checkpoints.

### 12.2 Decisões fechadas para a EP4 (06/11 e 07/11)
- **RIA02:** medir a manipulação dos sinais calculados, com quatro cenários: horário comercial, volume dividido entre colegas, outro escrevente submetendo e a combinação dos três. O rótulo latente do gerador é a referência sintética, além da taxa de elevação e do nível final. O ataque consegue no máximo evitar elevações, nunca furar o piso.
- **RIA03:** fechar com a análise completa do modelo calibrado atual, incluindo precisão e recall das elevações e custo em aprovações. A comparação com gradient boosting fica fora desta rodada.
- **RF07:** página HTML/SVG estática gerada por script a partir da exportação, offline, com cadeia, checkpoints, raiz, prova e auditoria. Sem frontend servido pela API.
- **Checkpoints periódicos:** em escopo, com tarefa de fundo, intervalo padrão de 300 segundos e `REF04_INTERVALO_CHECKPOINT=0` para desligar.
- **Assinatura dos metadados do modelo:** em escopo, com chave dedicada. A privada fica em `chaves_modelo/modelo.key`, fora do serviço; a pública em `chaves/modelo.pub`, lida por `REF04_CHAVE_MODELO`.
- **Remoção da compatibilidade com a política antiga:** em escopo, em `operacao.py`, `servico.py` e no teste de ledger misto.
- **Snapshot real da API do REF:** token e URL fornecidos em 07/11. A base correta é `https://staging-infraref.lab.rec.br/app`; a autenticação funcionou, mas o tenant retornou 0 atos em `/atos`. O snapshot vazio e a evidência foram gerados. Se houver token de outro tenant com atos, repetir a captura.
- **Modelo final:** 10.000 solicitações, seed 42, preparado por `scripts/preparar_modelo.py`, usado no relatório e na demo. O aluno faz o treinamento depois.
- **Relatório e demo:** cobrir os itens obrigatórios da EP4, com cena de IA e cena adversarial.
- **Implementado até 07/11:** remoção da compatibilidade com a política antiga, assinatura dos metadados do modelo, checkpoint periódico, catálogo de falhas, runner de avaliação, RIA02, RIA03 e visualização do RF07. A evidência oficial de RIA02 e RIA03 continua dependendo do modelo de 10.000.

### 12.3 Encontrados em revisão
- **Erro no relatório da EP3 (seção 12.3):** diz que o modelo é "um pouco sobreconfiante na faixa de 0,6 a 0,7". Pelos dados, ele é **subconfiante** em todas as faixas (acurácia acima da confiança), mais na faixa de 0,5 a 0,6. Corrigir na EP4.
- **Relatório, seção 2:** reformular o "gate de aprovação existente" (ver 4.5).
- **`openapi.json` disponível (parcialmente resolvido em 07/11):** o relatório (seção 16) e o catálogo dizem que não estava. O `openapi.json` foi consultado, a base `/app` foi confirmada e os schemas de `/atos`, `/atos/{matricula}` e `/pessoas/{id}/conflitos` foram verificados. Ancorar OP-06 a OP-09 nos tipos reais de `AverbacaoTipo` continua pendente. Há tipos sensíveis fora do catálogo: `adocao`, `morte_presumida`, `ausencia`, `nulidade_anulacao_casamento`. Ampliar o catálogo é escopo: **perguntar**.
- **sha256 do modelo (resolvido na EP4, D7):** `metadados.json` passa a ser assinado por chave dedicada, com a privada fora do serviço. A conferência continua pegando corrupção e passa a detectar troca de metadados sem a chave. Root no host com acesso à chave privada ainda consegue forjar, e isso fica declarado.
- **Verificador independente não confere assinaturas dos endossos** em `aprovador_registrado` com `origem: endossos` (só as de aprovação e recusa). Nenhum AC pede; declarar ou implementar.
- **Checkpoint fora do banco, mas na mesma máquina:** protege contra o superusuário do Postgres, não contra root no host com a chave do serviço. Em produção, publicar em outro domínio de confiança. Já está no relatório como risco residual (d).
- **`corregedor_exigido`** só aparece quando o corregedor é a única vaga pendente; faltando substituto e corregedor, o motivo é `estado_invalido:em_aprovacao`. Conforme a spec, mas pode surgir numa demo.
- **Demo automática sem cena de IA (decidido na EP4, D9; implementação pendente):** a demo deve usar o mesmo modelo completo do relatório e incluir a cena com OP-01 elevada para nível 3 exigindo corregedor, além da cena adversarial. A TASK-39 ainda não foi feita.
- **Eventos antigos com `ref_alvo` sem chave** permanecem reversíveis (não se reescreve o ledger). Na prática a demo recria o banco.
- **URL do staging (resolvido em 07/11):** a URL `/api/v1/docs` é a documentação e retorna 404 como base. A API está em `/app`, conforme o `servers` do `openapi.json`.
- **Tenant de staging sem atos (07/11):** o token autentica, mas `/atos`, `/averbacoes`, `/anotacoes`, `/comunicacoes` e `/vinculacoes` retornam 0. O snapshot real ficou vazio; a evidência registra a observação.
- **Formato dos conflitos (resolvido em 07/11):** o `openapi.json` confirma que `/pessoas/{id_pessoa}/conflitos` devolve uma lista de `ConflitoHistorico`. O docstring de `FonteApiRef.conflitos_de` ainda fala em formato não confirmado e pode ser simplificado.
- **Página de exemplo do RF07 (aberta):** a TASK-38 continua pendente porque a página de exemplo deve ser gerada a partir da demo da S9.

---

## 13. Limitações e riscos para a discussão crítica

- **Circularidade da IA (o ponto mais importante):** o modelo vê as mesmas variáveis que geraram o rótulo, numa forma quase linear. F1 0,91 mostra que **o mecanismo funciona** (treinável, calibrado, explicável, nunca reduz o nível), não que horário ou volume indiquem risco no mundo real. O teto é dado pelo ruído que nós colocamos. Escrever nesses termos.
- **Pouca variedade:** as 10.000 solicitações do modelo final saem de **3 atos** do snapshot de exemplo. Mais linhas reduzem a variância, não aumentam a diversidade.
- **Pior caso da IA:** aprovações a mais (custo e disponibilidade), nunca segurança a menos.
- Conluio entre oficial, substituto e corregedor continua possível (o custo do ataque sobe, mas o ataque não é eliminado).
- Mesma pessoa com dois cadastros não é detectada.
- Janela de truncamento após o último checkpoint.
- Federação simulada; carimbo de tempo próprio; chaves em arquivo sem HSM; JWT local.
- Latência medida em processo, sem rede.
- **Snapshot real vazio:** o token de staging autentica, mas o tenant não tem atos. O snapshot real ficou vazio; treino e demo usam o `snapshot_exemplo.json` sintético.
- Dados sintéticos ou simulados; nenhum dado produtivo.

---

## 14. Outro trabalho da disciplina (fora deste repositório)

Análise crítica do artigo DLBAC, "Toward Deep Learning Based Access Control" (Nobi et al., CODASPY). Regras próprias: ABNT, seção de limitações valendo 25%, análise original do aluno. Não misturar com a PoC.

---

## 15. Estado em 08/11 e próximos passos

### Concluído e commitado
- EP4, seções S0 a S8 (commits `3db5773` a `c687ec6`): remoção da compatibilidade com a política antiga, assinatura dos metadados do modelo, checkpoint periódico, catálogo de falhas, runner de avaliação, RIA02, RIA03 e visualização da cadeia.
- Em 08/11, pendências da EP4 commitadas em grupos (`ffd27fe` a `ba2e7c8`):
  - correção da alteração que mudava a classificação (`alteracao_muda_campos`);
  - demo nova com relógio fixo e cena de IA;
  - `snapshot_ref.py` com evidência da tentativa;
  - correções do `preparar_modelo.py`;
  - documentação completa em `docs/funcionamento/`.
- Modelo oficial `f625f69cf2ea319c` preparado (10.000 solicitações, seed 42) e evidências de IA e RIA02 geradas.
- **Exceção de quórum para vaga sem outro ocupante** (feature `specs/done/serventias-pequenas/`, commits `21b6bca` em diante, prefixo `[serventias-pequenas]`):
  - critério "por vaga impossível", adotado em 08/11 sem esperar o tutor;
  - quando o solicitante (oficial ou substituto, nível final 2 ou 3) é o único aprovador ativo do seu papel na serventia, ele ocupa a vaga desse papel com uma aprovação comum assinada;
  - a decisão é gravada em `operacao_criada.excecao` e não é recalculada;
  - nível 1 nunca tem exceção;
  - a execução exige uma aprovação de outra pessoa (`aprovacao_externa_ausente`);
  - o verificador confere que o serviço respeitou a exceção;
  - a política passou para `piso-v3`;
  - a cena 7 da demo mudou (a aprovação da Ana no próprio pedido de nível 2 é aceita, mas ela não fecha sozinha);
  - riscos documentados em `docs/funcionamento/10-garantias-e-limites.md` e no catálogo (R-03: desativação por SQL abre a exceção).
  - feature finalizada (`/bry-finish`) em 08/11; specs em `specs/done/serventias-pequenas/`.
- **Testemunha de checkpoints** (feature `specs/done/testemunha-checkpoints/`, 08/11, sem commit), em resposta ao feedback da EP3 ("reduzir as limitações dos checkpoints"):
  - cada checkpoint vai também para `REF04_DIR_TESTEMUNHA` (volume `./testemunha` no Compose), que o serviço nunca lê;
  - o verificador aceita `--testemunha`: checkpoint presente na testemunha e ausente no servidor (ou com outra raiz) é problema; ausente só na testemunha é aviso;
  - a demo mostra o superusuário apagando eventos e o arquivo de checkpoints do servidor, e a testemunha ainda detectando o truncamento;
  - limite: na PoC as duas cópias ficam na mesma máquina, e a chave do serviço ainda forja checkpoints.
- Suíte: 313 testes. Catálogo de avaliação: 48 itens (45 passaram, 3 riscos aceitos).

### Próximos passos
1. EP4 concluída em 08/11 (TASK-01 a TASK-48). Commits por feature: `1069058` (fechamento da exceção de quórum), `1368e8e` (demo, TASK-40), `bb5ce2e` (testemunha de checkpoints) e o commit final com evidências, relatório, PDF, plano e handoff. Falta o `/bry-finish` da EP4 e preparar a apresentação de 17/11.
2. Se o template do Moodle chegar, adaptar o relatório a ele antes de entregar.

### Pendências externas
- Template do Moodle: tentar obter até 12/11.
- Snapshot com atos reais: o tenant atual não tem dados; se houver outro token, repetir a captura.
- **Confirmação do tutor sobre a exceção de quórum** (perguntado em 07/11). Implementado o critério "por vaga impossível". Se ele preferir "por tamanho" (só serventias com 2 aprovadores ativos), mudam só `politica.excecao_do_solicitante` e a consulta `_composicao_do_papel` do serviço; se recusar a exceção, reverter os commits `[serventias-pequenas]`. Alternativas descartadas: corregedor como reserva (gargalo nacional) e oficial de outra serventia (contra o isolamento do REF). A desativação governada de aprovadores continua fora do escopo.
- **Validação do corregedor no nível 3** com o tutor (seção 12.1).
