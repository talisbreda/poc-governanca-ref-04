# Plano: EP3, Desenvolvimento e Validação
**Spec funcional:** specs/wip/ep3/01-spec-functional.md
**Spec técnica:** specs/wip/ep3/02-spec-tech.md
**Status:** ready

Cada seção `###` é um commit (Conventional Commits, branch `ep3`). Ao fim de cada seção: suíte completa passando no Docker Compose.

## Tarefas

### S0. Preparação

- [x] TASK-01 — Inicializar git no projeto, commit do estado da EP2 em `main` e criar a branch `ep3`
  - Spec ref: AC-32 (rastreabilidade das entregas)
  - Done quando: `git log` mostra o commit da EP2; `.env`, `chaves/`, `chaves_aprovadores/`, `.venv/` e `exportado/` fora do versionamento

- [x] TASK-02 — Adicionar `scikit-learn==1.9.1`, `numpy==2.5.4` e `joblib==1.6.0` ao `pyproject.toml`; reconstruir a imagem e o `.venv`
  - Spec ref: D7
  - Done quando: `import sklearn` funciona no container e no `.venv`; 27 testes passando

### S1. Catálogo de operações críticas e política `piso-v2`

- [x] TASK-03 — Escrever `docs/operacoes-criticas.md` com OP-01 a OP-09, critérios, nível, vagas, justificativa e situação na PoC, incluindo a nota de que o corregedor é controle proposto
  - Spec ref: AC-01
  - Done quando: documento com as 9 operações e os 3 critérios

- [x] TASK-04 — Reescrever `politica.py`: `VERSAO = "piso-v2"`, `CATALOGO`, `classificar()` por atributo exato, `vagas_do_nivel()` e `preencher_vaga()` (função pura reutilizada na decisão e no cadastro)
  - Spec ref: AC-02, D1
  - Done quando: `tests/test_politica.py` cobre naturalidade → OP-01/1, nome → OP-02/2, genitor → OP-03/3, cancelamento → OP-04/3, campos mistos → maior nível e as regras de preenchimento de vaga

- [x] TASK-05 — `criar_operacao` grava `codigo_operacao`, `nivel_piso`, `nivel_final`, `vagas`, `serventia_titular`; `Operacao` aceita eventos com e sem `vagas` (compatibilidade `piso-v1`)
  - Spec ref: AC-03, AC-04
  - Done quando: teste com ledger contendo eventos v1 e v2 reconstrói as duas operações e passa na verificação

### S2. Bootstrap e cadastro governado de aprovadores

- [x] TASK-06 — Papel `corregedor` em `modelos.py` e `politica.py`; claim `serventia` no token (`emitir_token`, dependência `usuario`)
  - Spec ref: D2
  - Done quando: token com e sem serventia decodificado corretamente; corregedor aceito em `AprovadorEntrada`

- [x] TASK-07 — `bootstrap.py` (arquivo ou stdin, idempotente, eventos com origem `bootstrap`), `dados/aprovadores_exemplo.json`, passo no Compose; `conftest.py` passa a usar bootstrap com aprovadores da serventia do snapshot, um aprovador de outra serventia e o corregedor `rui`
  - Spec ref: AC-09
  - Done quando: bootstrap duas vezes não duplica; testes existentes passando com o novo `conftest`

- [x] TASK-08 — `EnvelopeEndosso`; `POST /aprovadores` com endossos (validação, deduplicação, vagas de OP-05, `corregedor_somente_bootstrap`, `aprovador_existente`); `nonce_usado` busca também em `endossos`; `tentativa_bloqueada` com `id_operacao` nulo
  - Spec ref: AC-10, AC-11, AC-12, AC-13
  - Done quando: `tests/test_cadastro.py` cobre oficial sozinho (bloqueado), endossos insuficientes, endossos válidos, endosso reutilizado, sobre outros dados, expirado, duplicado no mesmo pedido e cadastro de corregedor

- [x] TASK-09 — CLI: comandos `endossar` (gera o endosso assinado em arquivo) e `cadastrar-aprovador` (envia dados e endossos com token)
  - Spec ref: AC-16 (parte)
  - Done quando: teste de ponta a ponta cadastra um aprovador usando as funções da CLI

### S3. Independência entre aprovadores e quórum 3

- [x] TASK-10 — `_validar_envelope` com vagas (`papel_inadequado`, `serventia_nao_titular`, `papel_ja_representado`); índice da vaga em `aprovacao_registrada`; `Operacao.quorum_atingido` por vagas; `_aprovacoes_vigentes` reconfere vaga e aprovador ativo
  - Spec ref: AC-05, AC-06, AC-07
  - Done quando: `tests/test_independencia.py` cobre níveis 1, 2 e 3, aprovador de outra serventia, dois substitutos, corregedor em nível 1 ou 2 e aprovador desativado antes da execução

- [x] TASK-11 — Execução em `em_aprovacao` com vaga de corregedor pendente → `corregedor_exigido`; `vagas_pendentes` na visão operacional
  - Spec ref: AC-07
  - Done quando: teste de nível 3 sem corregedor recebe `corregedor_exigido`

- [x] TASK-12 — `solicitante_fora_da_serventia` em criar e alterar
  - Spec ref: AC-08
  - Done quando: teste com escrevente de outra serventia bloqueado e registrado

- [x] TASK-13 — Ajustar os testes existentes cujo comportamento muda de propósito (genitor vira nível 3, cancelamento vira nível 3, composição por vagas)
  - Spec ref: AC-32
  - Done quando: suíte completa passando; cada ajuste justificado no commit

### S4. Consultas autenticadas e `ref_alvo` com HMAC

- [x] TASK-14 — Dependência `usuario` com `Header(None)` e 401; regras de acesso da visão operacional (titular ou corregedor) e da auditoria (oficial ou corregedor); exportação e verificação públicas
  - Spec ref: AC-14, AC-15
  - Done quando: `tests/test_consultas.py` cobre sem token (401), outra serventia (403), corregedor (200), auditoria por escrevente (403), exportação sem token (200)

- [x] TASK-15 — CLI com `--token` e `REF04_TOKEN`; `decidir()` com `headers`; `conftest` atualizado
  - Spec ref: AC-16
  - Done quando: revisar, aprovar e endossar funcionam com token nos testes

- [x] TASK-16 — `cripto.carregar_ou_criar_segredo`; `ref_alvo` com HMAC; `Servico` recebe `chave_hmac`; variável `REF04_CHAVE_HMAC`
  - Spec ref: AC-17
  - Done quando: teste mostra `ref_alvo` estável por matrícula e diferente do hash sem chave

### S5. Árvore de Merkle, checkpoints e provas de inclusão

- [x] TASK-17 — `merkle.py` (folha, nó, raiz, prova, verificação no estilo RFC 6962/9162)
  - Spec ref: AC-19, D6
  - Done quando: para todo n até 33 e todo m menor que n, a prova verifica; alterar folha, caminho, índice ou raiz faz a verificação falhar; raiz da árvore vazia conferida

- [x] TASK-18 — `checkpoints.py` (emissão assinada, append em arquivo, leitura); emissão depois de execução, recusa e expiração; `POST/GET /ledger/checkpoints`; `GET /ledger/provas/{seq}`; checkpoints na exportação; volume no Compose
  - Spec ref: AC-18
  - Done quando: teste confere checkpoint gravado em arquivo ao fim de cada tipo de término e sob demanda; falha de escrita gera log e não desfaz a operação

- [x] TASK-19 — Verificador com `--checkpoints` (assinatura, truncamento, raiz divergente) e `--prova`
  - Spec ref: AC-19, AC-20, AC-21
  - Done quando: `tests/test_merkle.py` detecta edição, remoção, reordenação e truncamento (100%), checkpoint com assinatura inválida e raiz divergente, e valida prova de inclusão de todo evento

### S6. Gerador de solicitações

- [x] TASK-20 — `ia/atributos.py` (vetor único de atributos) e `ia/gerador.py` (seed, sinais calculados, função latente documentada, partições)
  - Spec ref: AC-22, AC-23, AC-24, AC-28
  - Done quando: `tests/test_ia.py` confere mesma seed → arquivo idêntico, seeds diferentes → arquivos diferentes, rótulo ≥ piso em 100%, elevações entre 15% e 30%, partições disjuntas e ausência de finalidade e justificativa no vetor

### S7. Classificador calibrado e integração

- [x] TASK-21 — Tabela `conflitos`, mapa `conflitos` no snapshot de exemplo e carga (snapshot e API)
  - Spec ref: D7
  - Done quando: carga popula `conflitos`; teste de carga passando

- [x] TASK-22 — `ia/treinar.py`: regressão logística calibrada (método escolhido na validação), métricas no holdout (F1, Brier, ECE de 10 faixas, matriz de confusão), diagrama de confiabilidade em SVG, `modelo.joblib` e `metadados.json` com sha256
  - Spec ref: AC-25
  - Done quando: `evidencias/ia_avaliacao.{json,md}` e o SVG gerados com seed registrada; teste treina com N pequeno e confere o formato do relatório

- [x] TASK-23 — `ia/modelo.py` (carregamento com sha256, sugestão, explicação) e integração em `criar_operacao` (sinais por SQL, hora em UTC−3, `nivel_final = max`, vagas pelo nível final, evento com `ia`)
  - Spec ref: AC-26, AC-27
  - Done quando: testes cobrem IA elevando OP-01 para nível 3 (exige corregedor), 0 casos com nível final abaixo do piso, modelo ausente ou com hash errado (só piso e `aplicada: false`) e igualdade do vetor do gerador e do serviço para o mesmo caso

### S8. Métricas

- [x] TASK-24 — `scripts/metricas.py`: latência p50/p95 por nível (30 operações cada), eventos e bytes por operação, verificação e provas para 100, 1.000 e 10.000 eventos
  - Spec ref: AC-29, AC-30
  - Done quando: `evidencias/metricas_ep3.{json,md}` gerados

### S9. Snapshot real da API do REF (P4)

- [ ] TASK-25 (adiada para a EP4: sem token da serventia no `.env`) — Rodar `scripts/snapshot_ref.py` com o token do aluno; corrigir a URL base se preciso; documentar em `evidencias/snapshot_ref.txt`
  - Spec ref: AC-31
  - Done quando: snapshot gerado ou resultado da tentativa documentado (depende do token no `.env`)

### S10. Demo, documentação e relatório

- [x] TASK-26 — Atualizar `scripts/demo.py` (bootstrap, serventia, nível 3 com corregedor, cadastro bloqueado, truncamento detectado) e regenerar `evidencias/`
  - Spec ref: AC-32
  - Done quando: demo roda do início ao fim e a saída é salva

- [x] TASK-27 — Atualizar `scripts/ao_vivo.sh` (bootstrap via stdin, tokens com serventia, corregedor, endosso, checkpoints, prova), `docs/guia-da-demo.md`, `docs/comandos-da-demo.md`, `docs/fluxo-do-codigo.md` e `README.md`
  - Spec ref: AC-32
  - Done quando: roteiro ao vivo ensaiado do início ao fim em zsh

- [x] TASK-28 — Relatório da EP3 em `relatorio/relatorio.html` e PDF: evolução, alterações de escopo, catálogo de operações críticas em destaque, ressalva do corregedor como controle proposto, testes, resultados preliminares, métricas, análise de segurança e privacidade, problemas, pendências
  - Spec ref: AC-32
  - Done quando: PDF gerado e conferido página a página, sem travessões

## Ordem sugerida de implementação
1. TASK-01, TASK-02
2. TASK-03, TASK-04, TASK-05
3. TASK-06, TASK-07, TASK-08, TASK-09
4. TASK-10, TASK-11, TASK-12, TASK-13
5. TASK-14, TASK-15, TASK-16
6. TASK-17, TASK-18, TASK-19
7. TASK-20
8. TASK-21, TASK-22, TASK-23
9. TASK-24
10. TASK-25
11. TASK-26, TASK-27, TASK-28

Corte por prazo, se necessário: S9 e S8 caem primeiro; em S7, só a regressão logística. S10 nunca cai.

## Pontos de incerteza técnica
- **TASK-07:** o `conftest` atual cadastra aprovadores pelo `POST /aprovadores`, que deixa de funcionar sem endossos. A troca para bootstrap mexe em todos os testes; feita antes da S3 para não acumular quebra.
- **TASK-13:** testes existentes mudam de propósito (genitor e cancelamento sobem para nível 3). Cada ajuste deve citar a decisão da spec, para não mascarar regressão.
- **TASK-20 e TASK-22:** os pesos da função latente precisam ser calibrados para que as elevações fiquem entre 15% e 30%; pode exigir algumas iterações.
- **TASK-23:** atributos calculados por SQL no serviço precisam bater com os do gerador; mitigado pelo teste de igualdade do vetor.
- **TASK-18:** arquivos criados pelo container ficam com dono root; a leitura pelo verificador no host precisa ser testada.
- **TASK-25:** depende do token no `.env`; sem ele, só documentar.
- **TASK-27:** o bootstrap da demo ao vivo precisa chegar ao container por stdin, porque `chaves/` pertence ao root no host.

## Pendências registradas durante o build
- **Remover a compatibilidade com a `piso-v1`** (pedido do aluno em 2026-10-26): nenhum dado real foi produzido sob a v1, então a política pode ser só a atual. Afeta `operacao.py` (`CAMPOS_V2`, ramos com `vagas is None`), `servico.py` (`_vaga`, `_cabe_na_vaga`, `_autorizar_leitura`) e o teste de ledger misto em `test_fluxo.py`. Fazer depois da EP3; o relatório já apresenta só a versão atual.
- **Checkpoints periódicos** (achado da TASK-26): hoje o checkpoint sai só ao fim de cada operação ou sob demanda; eventos posteriores ao último checkpoint ficam fora da detecção de truncamento. Emitir também por intervalo de tempo reduz essa janela (candidato à EP4).
- **Snapshot real da API do REF (TASK-25)** adiado para a EP4 em 2026-10-27, por decisão do aluno: o token da serventia ainda não está no `.env`. Já consta como pendência no relatório da EP3 (seção 16).
