# Handoff: PoC REF-04 (INE5448, UFSC), Talis Breda

> Contexto consolidado de uma conversa no Claude.ai para continuar o trabalho no Claude Code.
> Data de referência: outubro de 2026. O repositório correspondente é `ref04-governanca/`.

---

## 1. Contexto

- **Aluno:** Talis Breda, Ciência da Computação, UFSC. Trabalha em português, estilo prático e direto, prefere entregas concretas.
- **Disciplina:** INE5448, Tópicos Especiais em Aplicações Tecnológicas I (Inteligência Artificial e Segurança da Informação), 2026-2. Professores Jean Everson Martina e Ricardo Felipe Custódio. Avaliação: 20% estudos dirigidos e seminários, 80% PoC.
- **A PoC é individual.**
- **Preferências de escrita:**
  - Nunca usar travessões (— ou –) em textos para o aluno (relatórios, mensagens, comentários de documentação). Ele pediu explicitamente.
  - Documentos formais saíram em .docx, gerados com a biblioteca `docx` do Node. A entrega no Moodle é em **PDF**.
  - Relatórios enxutos: ele pediu para manter o número de páginas baixo.
- **Como trabalhar com ele:** perguntar antes de mudanças grandes de escopo. Numa ocasião o assistente extrapolou (propôs executar operações direto na API do REF) e ele corrigiu. Ser honesto sobre limitações e riscos.

## 2. A PoC: REF-04, Governança e Evidência de Operações Sensíveis

**Problema.** No Registro Eletrônico Federado (REF), operações de alto impacto (retificação, cancelamento, averbação sensível) podem ser autorizadas por uma única credencial, e as evidências ficam dispersas. Riscos:
1. credencial comprometida ou insider autorizando ato indevido;
2. alteração do conteúdo entre a aprovação e a execução (TOCTOU), sem detecção.

**Solução.** Gateway de governança com:
- quórum M-de-N definido por política;
- aprovações assinadas (Ed25519) e vinculadas ao hash canônico do conteúdo exato;
- ledger de evidências append-only, encadeado e verificável de forma independente;
- na EP3, um classificador de risco calibrado que pode **elevar**, nunca reduzir, o quórum.

**Entrega demonstrável pedida pelo catálogo:** uma operação que exige duas aprovações, detecta alteração do conteúdo entre elas e produz uma cadeia verificável após a execução. **Já implementada e testada.**

## 3. Calendário e entregas

**Cadência da disciplina** (aulas às terças): cada entrega é liberada em aula, a aula seguinte é de desenvolvimento e dúvidas, e o vencimento é no domingo depois dela.

**O relatório é cumulativo:** o mesmo documento é atualizado a cada entrega. Existe um **template de relatório no Moodle**, de uso obrigatório, que ainda não foi obtido. O aluno precisa anexá-lo; até lá, o formato é o da EP1.

| Etapa | Período previsto | Observação |
|---|---|---|
| EP1: Definição e Planejamento | 15/09 a 27/09 | Entregue (confirmar se houve feedback) |
| EP2: Arquitetura e Protótipo Inicial | 28/09 a 11/10 | Protótipo pronto; relatório da EP2 pendente |
| Apresentação Intermediária | 13/10 | Aula própria |
| EP3: Desenvolvimento e Validação | 12/10 a 01/11 | |
| EP4: Consolidação e Avaliação | 02/11 a 15/11 | |
| Apresentação de Consolidação | 17/11 | |
| Ajustes finais | 18/11 a 30/11 | |
| Workshop | 01/12 | **Data confirmada**, auditório da FAPEU |

Só o vencimento da EP1 e a data do workshop são confirmados. As demais datas foram derivadas da cadência: **confirmar no Moodle**.

### O que cada etapa exige no relatório, além do conteúdo anterior revisado

- **EP2:** arquitetura proposta; fluxo de funcionamento; componentes e tecnologias selecionados; definição ou preparação dos dados; metodologia de desenvolvimento; estratégia de avaliação e métricas; controles de segurança e privacidade previstos; protótipo inicial ou evidências; dificuldades encontradas e ajustes no escopo.
- **Apresentação intermediária:** problema e objetivo; solução; arquitetura e fluxo; o que já foi desenvolvido; demonstração; decisões técnicas; dificuldades; próximos passos.
- **EP3:** evolução da implementação; alterações de arquitetura ou escopo; funcionalidades concluídas; integração; experimentos e testes; resultados preliminares; aplicação das métricas; análise de segurança e privacidade; problemas e soluções; pendências. Espera-se a PoC funcional nos componentes principais.
- **EP4:** solução e arquitetura finais; funcionamento completo; metodologia de avaliação; testes e resultados; análise das métricas; testes de falha e adversariais; limitações; discussão crítica; comparação entre planejado e realizado; pendências.

## 4. Relatório da EP1 (já entregue)

O relatório tem 4 páginas, gerado com Node `docx` (script `build.js`, fora do repositório). Seções: Problema; Motivação e contexto; Objetivos; Escopo e limites; Requisitos; Dados; Tecnologias; Riscos, segurança e privacidade; Planejamento.

### Requisitos numerados (usar estes IDs para rastreabilidade)

| Grupo | ID | Requisito |
|---|---|---|
| Funcionais | RF01 | Classificar a solicitação e aplicar a política, registrando a versão |
| | RF02 | Aprovadores com papel, escopo e prazo válidos, distintos do solicitante e entre si |
| | RF03 | Vincular a aprovação ao envelope: hash canônico, versão da política, finalidade, audiência, nonce e prazo |
| | RF04 | Executar só com quórum, reverificando hash e assinaturas na mesma transação |
| | RF05 | Registrar todos os eventos e emitir checkpoint assinado da raiz de Merkle |
| | RF06 | Verificador independente que valida cadeia, provas de inclusão e checkpoints |
| | RF07 | Visão operacional e visão de auditoria, com justificativa do quórum |
| Segurança | RS01 | Alteração após a primeira aprovação invalida as anteriores (meta 100%) |
| | RS02 | Sem replay ou reutilização (meta 100%) |
| | RS03 | Edição, remoção, reordenação ou truncamento detectados (meta 100%) |
| | RS04 | Quórum final nunca abaixo do piso (meta 100%) |
| | RS05 | Chave privada do aprovador nunca transita pelo serviço |
| IA | RIA01 | Classificador calibrado (F1 por classe, Brier, ECE, diagrama de confiabilidade) |
| | RIA02 | Resistência à manipulação de atributos declarados (sucesso próximo de 0%) |
| | RIA03 | Ganho mensurável sobre o piso (elevações corretas vs. indevidas) |
| Não funcionais | RNF01 | Sobe com um comando; solicitações reproduzíveis por seed; snapshot da API versionado |
| | RNF02 | Sobrecarga medida por política (1 vs. 2 vs. 3 aprovadores) |
| | RNF03 | Ledger só com hashes e metadados mínimos |
| | RNF04 | Testes automatizados normais e adversariais |

**Riscos do projeto declarados:**
- dependência sequencial (IA e avaliação dependem do núcleo);
- classificador sem ganho sobre o piso;
- estouro de escopo;
- erro de implementação criptográfica;
- indisponibilidade ou mudança da API do REF;
- resultados otimistas por usar dados sintéticos.

## 5. Decisões de desenho (já tomadas, não reabrir sem motivo)

**Componente de IA**

1. **Piso e rótulo separados.** O piso de regras usa só atributos **verificados** (tipo de operação e campos afetados). O rótulo "verdadeiro" de risco, usado para treinar o classificador, vem de uma **função latente diferente**, com sinais contextuais (horário, volume recente do solicitante, histórico de rejeições, conflitos da pessoa) e ruído controlado, e nunca fica abaixo do piso. Sem essa separação, o classificador não teria o que acrescentar.
2. **Atributos verificados e declarados.** Verificados: tipo de operação, campos, papel e serventia vindos do JWT, dados do ato. Declarados: finalidade e justificativa. O piso só usa os verificados.
3. **Regra final:** quórum final = max(piso, sugestão da IA). A explicação do quórum vem das regras acionadas e da contribuição dos atributos, nunca de texto gerado livremente.

**Aprovação**

4. **Assinatura no cliente.** A CLI do aprovador guarda a chave, recalcula localmente o hash do conteúdo e do ato-alvo e só assina se conferirem com o que o servidor declara.
5. **Envelope assinado** com estes campos: `id_operacao`, `decisao` (aprova ou recusa), `hash_solicitacao`, `hash_alvo`, `versao_politica`, `finalidade`, `audiencia`, `aprovador_id`, `nonce`, `emitido_em`, `expira_em`.
6. **Canonicalização:** JSON com chaves ordenadas, sem espaços, UTF-8, **floats proibidos** (inspirado no RFC 8785).
7. **Separação de funções:** aprovador distinto do solicitante e dos demais aprovadores; papéis `oficial` e `substituto` aprovam; `escrevente` só solicita. A regra "serventias distintas para quórum de 2 ou mais" estava no plano da EP1, mas ainda **não foi implementada**. Discutiu-se usar "papéis distintos dentro da serventia titular", porque a retificação na API real é exclusiva da serventia dona do ato. Decidir com o aluno na EP3.

**Ledger e execução**

8. **Garantia do ledger.** Hash chain com cada evento assinado pelo serviço. Privilégios e triggers impedem UPDATE/DELETE, mas **não seguram um superusuário**: a garantia real é criptográfica. **Truncamento** do final só será detectado com checkpoints assinados da raiz de Merkle (EP3). A hash chain garante ordem e ausência de lacunas; a árvore de Merkle fornece provas de inclusão e checkpoints.
9. **Carimbo de tempo** assinado pelo próprio serviço. Limitação declarada; uma TSA RFC 3161 fica como extensão.
10. **Execução atômica.** No registro local, uma única transação reverifica conteúdo, aprovações vigentes e estado do alvo, aplica a mudança e grava o evento.

**Dados e escopo**

11. **API do REF só como fonte de dados (decisão "opção A").** A API serve para ler atos e gerar um snapshot. As operações executam sobre um **registro local** (Postgres), atrás de uma interface `Executor`. Existe um `ExecutorApiRef` como extensão, para integrar depois, se sobrar tempo e o tutor liberar a escrita. **Não** transformar a PoC em gateway da API real sem o aluno pedir.
12. **Fora do escopo:** Temporal, Camunda, Keycloak e OPA completos (ficam como extensões). Sem validade jurídica, sem conclusão de fraude, supervisão humana obrigatória.

## 6. API do REF (staging)

- **Documentação:** `https://staging-infraref.lab.rec.br/api/v1/docs`. O aluno exportou o `openapi.json`, cujo título é "Núcleo Autoritativo da Rede Federada (REF)".
- **URL base incerta:** a especificação declara `servers: [{"url": "/app"}]`. Confirmar com `GET /vocabulario/tipos-ato`.
- **Autenticação:** Bearer JWT da serventia (HS256), com `sub=talis-breda` e um `tenant_id`, **sem `exp`**. O token **não** está neste arquivo. Pedir ao aluno e manter só em `.env` (`REF_API_TOKEN`), que está no `.gitignore`. Nunca versionar.
- **Isolamento:** Row Level Security por tenant; o tenant do aluno pode estar vazio.
- **Endpoints relevantes:**
  - `GET /atos`, `GET /atos/{matricula}` (formato `AtoNoDetalhe`, com `hash_integridade`, `idempotency_key`, `otc_binding`, `participantes` e `lancamentos`);
  - `GET /atos/{matricula}/trilha`, `GET /pessoas/{id}/conflitos` e `GET /vocabulario/tipos-ato`;
  - `POST /atos/{matricula}/averbacoes`: retificação estruturada com `alteracoes` (`campo` e `valor_novo`), exclusiva da serventia dona; o servidor preenche `valor_anterior`.
- **Escrita:** existe (nascimentos, casamentos, averbações etc.), mas **não foi confirmado com o tutor** se escrever no staging é permitido, nem se os dados são garantidamente sintéticos.
- **Achado para a motivação do relatório:** pela especificação, a retificação exige só o token da serventia, sem quórum. O gate de aprovação existente (`POST /atos/{id}/aprovacao`) não tem corpo, ou seja, vincula-se ao `id_ato` e não ao conteúdo. Além disso, o `AprovacaoSchema` guarda só a posição atual: mudar de ideia reescreve a linha, sem empilhar histórico. É exatamente o problema que a REF-04 trata.
- No ambiente do Claude.ai a rede não alcançava esse domínio. Na máquina do aluno deve funcionar.

## 7. Estado do código (`ref04-governanca/`)

Python 3.12, FastAPI, Pydantic 2, transitions, psycopg 3, cryptography (Ed25519), PyJWT e httpx. São cerca de 1.100 linhas em `src/ref04/` e 27 testes passando contra Postgres 16 real.

```
src/ref04/
  canonico.py     JSON canônico + SHA-256
  cripto.py       Ed25519: gerar, salvar (chmod 600), assinar, verificar
  tempo.py        UTC ISO; relógio injetável nos serviços (testes controlam o tempo)
  politica.py     piso-v1: cancelamento=2; retificação de atributo de identidade=2; demais=1
  modelos.py      SolicitacaoEntrada, Envelope, DecisaoEntrada, AprovadorEntrada
  registro.py     resolve caminhos (registrado.X, nubente[UUID].X, bloco.X) e aplica a operação
  fontes.py       FonteSnapshot e FonteApiRef (somente leitura)
  executores.py   Executor (Protocol), ExecutorLocal (padrão), ExecutorApiRef (extensão)
  ledger.py       anexar() com advisory lock 4004, hash do evento, assinatura do serviço
  verificador.py  verificação independente de ledger exportado (JSON Lines); CLI
  operacao.py     máquina de estados reconstruída a partir dos eventos
  servico.py      criar, alterar, decidir, executar; visões operacional e de auditoria
  api.py          FastAPI; JWT HS256 de desenvolvimento; Bloqueio vira HTTP 409
  cli.py          CLI do aprovador: chaves, revisar, aprovar, recusar, token
  carga.py        carrega snapshot ou API no registro local
  migracao.py     aplica papéis e esquema (idempotente)
  db.py           conexão (autocommit, dict_row) e aplicação do esquema
sql/000_papeis.sql, sql/001_esquema.sql
dados/snapshot_exemplo.json   3 atos fictícios no formato AtoNoDetalhe
scripts/demo.py               roteiro da demonstração (recria o banco ref04)
scripts/snapshot_ref.py       captura atos da API para dados/snapshot_ref.json
tests/                        conftest (Ambiente com relógio controlável), canonico, fluxo,
                              adversarial, executor_api
evidencias/                   saída dos testes e da demo (usar no relatório)
Dockerfile, docker-compose.yml, .env.example, .gitignore, pyproject.toml, README.md
```

### Detalhes de implementação

**Banco**
- **Tabelas:** `aprovadores`, `registros` (alvo local), `solicitacoes` (conteúdo com dados pessoais, fora do ledger) e `eventos` (ledger).
- **Proteção do ledger:** o papel `ref04_app` só tem SELECT e INSERT em `eventos`; os triggers bloqueiam UPDATE, DELETE e TRUNCATE.

**Ledger**
- **Hash do evento** = SHA-256 canônico de `{seq, id_operacao, tipo, payload, registrado_em, hash_anterior}`. Gênese: 64 zeros. O serviço assina `hash_evento`.
- **Tipos de evento:** `aprovador_registrado`, `operacao_criada`, `conteudo_alterado`, `aprovacao_registrada`, `recusa_registrada`, `operacao_executada`, `operacao_expirada` e `tentativa_bloqueada` (com `motivo`).
- **Privacidade:** o ledger não guarda matrícula nem valores. Usa `ref_alvo`, um hash pseudônimo da matrícula.

**Estados:** `criada`, `em_aprovacao`, `aprovada`, `executada`, `recusada`, `expirada`. Quando o conteúdo é alterado, a operação volta para `criada` e as aprovações anteriores deixam de contar.

**Validação da decisão** (dentro de uma transação, nesta ordem):
1. aprovador conhecido;
2. assinatura;
3. envelope da mesma operação;
4. nonce (replay);
5. audiência;
6. versão da política;
7. hash do conteúdo;
8. hash do alvo;
9. expiração e emissão no futuro;
10. validade máxima de 24 h;
11. não ser o solicitante;
12. papel permitido;
13. aprovador repetido;
14. estado.

O alvo também é rechecado contra o registro atual. Prazo da operação: 7 dias.

**Execução:** confere estado `aprovada`, o hash do conteúdo armazenado contra o aprovado (pega UPDATE direto no banco), as aprovações vigentes (assinatura e expiração no momento da execução) e o hash do alvo. Só então aplica a mudança e grava o evento.

**Bloqueios:** a tentativa é desfeita (rollback) e o bloqueio é gravado depois, em transação própria.

### Como rodar

```bash
cp .env.example .env && docker compose up --build    # NÃO testado ainda (não havia Docker)
# testes (Postgres local): criar banco ref04_test e
pytest -v
# DSNs de teste: REF04_DSN_ADMIN_TESTE e REF04_DSN_TESTE
# (padrão: postgres:postgres@localhost e ref04_app:ref04@localhost)
python scripts/demo.py
# usa REF04_DSN_ADMIN e REF04_DSN (padrão: banco ref04 em localhost)
```

**Testado nesta conversa:** suíte completa; servidor uvicorn real + CLI do aprovador como processos separados + verificador independente sobre ledger exportado.

**Não testado:** Docker Compose; acesso à API real (`snapshot_ref.py`, `FonteApiRef`). O `ExecutorApiRef` só foi testado com `httpx.MockTransport`.

## 8. Próximos passos

### Imediatos

1. **Validar o ambiente na máquina do aluno:** `docker compose up --build`; rodar `pytest` contra o Postgres do Compose (`docker compose exec db createdb -U postgres ref04_test`). Corrigir o que falhar.
2. **Testar a API:** rodar `scripts/snapshot_ref.py` com o token via `.env`, confirmar a URL base e se o tenant tem atos. Se estiver vazio, conversar com o aluno (criar atos exige escrita no staging, ainda não autorizada).
3. **Relatório da EP2** (verificar no Moodle se o prazo de 11/10 foi mantido):
   - o mesmo documento da EP1, revisado, mais os itens da seção 3;
   - diagrama de componentes e diagrama de sequência ou de estados (Mermaid ou Graphviz);
   - métricas formalizadas a partir da tabela de requisitos;
   - evidências da pasta `evidencias/`;
   - ajustes de escopo: API como fonte de dados em vez de base sintética própria, executor plugável, RF04 mantido no executor local, cronograma refeito pela cadência da disciplina;
   - usar o template do Moodle quando o aluno anexar.
4. **Apresentação intermediária (13/10):** usar `scripts/demo.py` como roteiro.

### EP3

- Árvore de Merkle sobre os eventos, checkpoints assinados exportados para fora do banco e provas de inclusão; o verificador passa a detectar truncamento (RS03 completo).
- Quórum 3 e regra de serventias distintas ou papéis distintos (decidir com o aluno).
- Gerador de solicitações com seed sobre atos do snapshot, com rótulo latente separado do piso (decisão 1).
- Classificador scikit-learn (regressão logística como baseline e gradient boosting) com `CalibratedClassifierCV`, avaliado por F1, Brier e ECE, integrado como max(piso, sugestão).
- Primeiras métricas: sobrecarga por política, tempo e tamanho da verificação.

### EP4

- Testes de manipulação adversarial dos atributos declarados (RIA02) e ganho sobre o piso (RIA03).
- Visões de auditoria com visualização da cadeia (Graphviz).
- Análise de resultados e comparação entre planejado e realizado.

## 9. Outro trabalho da disciplina (fora do escopo deste repositório)

Existe uma atividade separada de **análise crítica de artigo científico**, sobre o artigo DLBAC, "Toward Deep Learning Based Access Control" (Nobi et al., CODASPY). Ela tem regras próprias (ABNT, seção de limitações valendo 25%, análise original do aluno). Não misturar com a PoC.
