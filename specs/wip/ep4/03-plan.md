# Plano: EP4, Consolidação e Avaliação
**Spec funcional:** specs/wip/ep4/01-spec-functional.md
**Spec técnica:** specs/wip/ep4/02-spec-tech.md
**Status:** ready

Cada seção `###` é um commit (Conventional Commits em inglês, imperativo, prefixo `[ep4]`). Branch de trabalho: `ep3`, a atual. Ao fim de cada seção, a suíte completa precisa passar.

## Tarefas

### S0. Preparação

- [x] TASK-01: Confirmar o estado da branch, a suíte atual e a ausência do token do REF; registrar a linha de base
  - Spec ref: AC-52, AC-51
  - Done quando: `git status` limpo exceto `handoff.md`; suíte atual passa; ausência de `REF_API_TOKEN` e de `REF_API_URL` registrada no `handoff.md`

- [x] TASK-02: Fixar a convenção de commits e a ordem de trabalho da EP4 no `handoff.md`
  - Spec ref: AC-32 (rastreabilidade)
  - Done quando: `handoff.md` aponta a spec funcional, a spec técnica e este plano; nenhum segredo no arquivo

### S1. Remoção da compatibilidade com `piso-v1`

- [x] TASK-03: Remover `CAMPOS_V2` e os ramos de compatibilidade de `src/ref04/operacao.py`; exigir os campos da política atual em `operacao_criada` e converter evento incompatível em `LookupError`
  - Spec ref: AC-48, D8
  - Done quando: `vagas_pendentes` e `quorum_atingido` não checam `vagas is None`; teste novo espera `LookupError` para evento sem `nivel_final`

- [x] TASK-04: Remover os ramos `piso-v1` de `src/ref04/servico.py` em `_vaga_da_decisao`, `_cabe_na_vaga` e `_autorizar_leitura`, além de comentários e docstrings
  - Spec ref: AC-48, D8
  - Done quando: `grep` por `piso-v1` e `vagas is None` em `src/` não encontra ocorrências

- [x] TASK-05: Remover o teste de ledger misto de `tests/test_fluxo.py`, adicionar o teste de recusa em `tests/test_falhas.py` e atualizar `specs/CONTEXT.md` e `docs/fluxo-do-codigo.md`
  - Spec ref: AC-48, D8
  - Done quando: suíte completa passa; `specs/CONTEXT.md` descreve apenas a política atual

- [x] TASK-06: Commit `[ep4] remove compatibility with piso-v1`
  - Spec ref: AC-48
  - Done quando: `git log` mostra o commit; `git show --stat` contém apenas os arquivos da seção

### S2. Assinatura dos metadados do modelo

- [x] TASK-07: Adicionar `salvar_publica` e `carregar_publica_b64` em `src/ref04/cripto.py`
  - Spec ref: AC-47, D7
  - Done quando: teste unitário grava uma chave pública em PEM, lê de volta e obtém o mesmo base64

- [x] TASK-08: Alterar `ModeloRisco.carregar(diretorio, chave_publica_b64)` para verificar a assinatura antes do `sha256` e do `joblib.load`; converter `explicacao` para `float` na leitura
  - Spec ref: AC-47, D7
  - Done quando: metadados sem assinatura, com assinatura inválida, com `sha256` divergente ou sem chave pública devolvem `None` com log claro

- [x] TASK-09: Alterar `treinar.executar` para gravar números como texto com 6 casas e assinar os metadados com a chave privada; manter `treinar.main` com aviso quando não houver chave
  - Spec ref: AC-47, D7
  - Done quando: `metadados.json` passa em `canonico`; a assinatura confere com a chave pública; a versão do modelo continua sendo o prefixo do `sha256`

- [x] TASK-10: Criar `scripts/preparar_modelo.py` idempotente, com geração do dataset, treino, assinatura e reutilização do artefato válido
  - Spec ref: AC-47, AC-49, D7
  - Done quando: primeira execução gera `modelos/`, `chaves/modelo.pub` e `evidencias/ia_avaliacao.*`; segunda execução sem `--forcar` não retreina e informa a versão

- [x] TASK-11: Atualizar `api.criar_app_env`, `docker-compose.yml`, `.env.example` e `.gitignore` para `REF04_CHAVE_MODELO` e `chaves_modelo/`
  - Spec ref: AC-47, D7
  - Done quando: serviço sobe com a chave pública montada em `chaves/`; `chaves_modelo/` não é montado nem versionado

- [x] TASK-12: Atualizar `tests/test_ia.py` para o modelo assinado e adicionar o teste de carga com assinatura válida
  - Spec ref: AC-47, D7
  - Done quando: os testes de IA geram chave, assinam os metadados e carregam o modelo; os cenários de recusa ficam na TASK-21

- [x] TASK-13: Commit `[ep4] sign model metadata`
  - Spec ref: AC-47
  - Done quando: `git log` mostra o commit; suíte completa passa

### S3. Checkpoint periódico

- [x] TASK-14: Adicionar `Repositorio.gravar_se_novo` em `src/ref04/checkpoints.py`
  - Spec ref: AC-46, D6
  - Done quando: checkpoint com mesmo `tamanho` e mesma `raiz` não é gravado; com tamanho novo, é

- [x] TASK-15: Adicionar `Servico.emitir_checkpoint_se_necessario` e `AgendadorCheckpoints` com `threading.Event`, conexão própria e parada limpa
  - Spec ref: AC-46, D6
  - Done quando: emissão ocorre só quando o intervalo passou e o ledger mudou; `0` desliga; falha vai para o log sem encerrar a thread

- [x] TASK-16: Integrar o agendador ao `lifespan` de `criar_app` e criar a conexão dedicada em `criar_app_env`; ler `REF04_INTERVALO_CHECKPOINT`
  - Spec ref: AC-46, D6
  - Done quando: `criar_app` sem agendador não cria thread; `criar_app_env` inicia e encerra o agendador; valor inválido usa 300 com aviso

- [x] TASK-17: Adicionar os seis testes de checkpoint periódico e atualizar `.env.example` e `README.md`
  - Spec ref: AC-46, D6
  - Done quando: testes de emissão, não emissão, zero, duplicata, falha e shutdown passam; documentação cita a variável

- [x] TASK-18: Commit `[ep4] add periodic checkpoint`
  - Spec ref: AC-46
  - Done quando: `git log` mostra o commit; suíte completa passa

### S4. Testes de falha

- [x] TASK-19: Criar `tests/test_falhas.py` com os cenários de integridade F-01 a F-10
  - Spec ref: AC-36, D2
  - Done quando: adulteração de conteúdo, alvo, ledger, truncamento, checkpoint e prova produzem o resultado esperado; nenhum teste desliga trigger do banco

- [x] TASK-20: Adicionar os cenários de operação F-11 a F-16, com duas conexões no teste de concorrência
  - Spec ref: AC-36, D2
  - Done quando: concorrência produz uma execução e um bloqueio; aprovador desativado, aprovação expirada, corregedor ausente e operação expirada bloqueiam com o motivo correto

- [x] TASK-21: Adicionar os cenários de modelo F-17 a F-21
  - Spec ref: AC-36, D2
  - Done quando: modelo ausente, `sha256` divergente, metadados adulterados, sem assinatura e sem chave pública devolvem `None` e o serviço aplica só o piso

- [x] TASK-22: Commit `[ep4] add failure tests`
  - Spec ref: AC-36
  - Done quando: `git log` mostra o commit; `pytest tests/test_falhas.py -q` passa isolado e na suíte completa

### S5. Catálogo e runner da avaliação

- [x] TASK-23: Escrever `docs/metodologia-avaliacao.md` com modelo de ameaça, catálogo F/A/R, controle esperado, nodeid, resultado esperado e risco residual
  - Spec ref: AC-33, D1
  - Done quando: todos os itens têm teste; os cenários de conluio e identidade duplicada aparecem como `risco_aceito` com teste que prova o comportamento atual

- [x] TASK-24: Implementar `scripts/avaliacao.py` com leitura do catálogo, execução ou consumo do JUnit XML, índice por nodeid, cruzamento e saída JSON/MD
  - Spec ref: AC-34, AC-35, D1
  - Done quando: catálogo inválido retorna 2; teste ausente vira `nao_executado`; falha vira `falhou`; sucesso gera `evidencias/avaliacao_ep4.{json,md}`

- [x] TASK-25: Adicionar `tests/test_avaliacao.py` com catálogo e XML sintéticos
  - Spec ref: AC-34, D1
  - Done quando: os casos `passou`, `falhou`, `pulado`, `nao_executado` e `sem_teste` são cobertos sem depender do banco

- [x] TASK-26: Commit `[ep4] add evaluation catalog and runner`
  - Spec ref: AC-33, AC-34, AC-35
  - Done quando: `git log` mostra o commit; o runner roda contra a suíte real e reporta `completo` apenas quando todos os itens passam

### S6. RIA02

- [x] TASK-27: Implementar `scripts/ria02.py` com linha de base, quatro cenários, métricas, deltas e tratamento de divisão por zero
  - Spec ref: AC-38, AC-39, AC-40, D3
  - Done quando: cada cenário tem taxa de elevação, nível final médio, casos afetados, elevações perdidas e violações do piso; `violacoes_piso` é 0

- [x] TASK-28: Gerar `evidencias/ria02.json`, `.md` e o gráfico SVG
  - Spec ref: AC-39, D3
  - Done quando: os três arquivos são reproduzíveis por seed e o Markdown explica que o rótulo é sintético
  - Bloqueio: depende de `python scripts/preparar_modelo.py --n 10000 --seed 42`; smoke com 600 solicitações em `/tmp` teve 0 violações do piso

- [x] TASK-29: Adicionar `tests/test_ria02.py` para transformações, métricas e zero-divisão
  - Spec ref: AC-38, D3
  - Done quando: os testes não dependem do modelo treinado e cobrem os quatro cenários

- [x] TASK-30: Commit `[ep4] add ria02`
  - Spec ref: AC-38, AC-39, AC-40
  - Done quando: `git log` mostra o commit; testes passam; evidência gerada com o modelo completo

### S7. RIA03

- [x] TASK-31: Estender `treinar.avaliar` com taxa de elevação, precisão e recall das elevações, distribuição dos níveis finais e custo em aprovações
  - Spec ref: AC-41, AC-42, D4
  - Done quando: os campos novos aparecem no JSON e `violacoes_do_piso` continua 0

- [x] TASK-32: Estender `relatorio_md` com as novas métricas e a leitura do custo extra
  - Spec ref: AC-42, D4
  - Done quando: `evidencias/ia_avaliacao.md` mostra piso, `max(piso, IA)` e a diferença de aprovações

- [x] TASK-33: Atualizar `tests/test_ia.py` para os novos campos e para o custo em aprovações
  - Spec ref: AC-41, AC-42, D4
  - Done quando: testes cobrem precision, recall, distribuição e custo, inclusive denominador zero

- [x] TASK-34: Commit `[ep4] complete ria03`
  - Spec ref: AC-41, AC-42
  - Done quando: `git log` mostra o commit; evidência gerada com o modelo completo
  - Bloqueio: a evidência oficial depende de `python scripts/preparar_modelo.py --n 10000 --seed 42`; smoke com 600 solicitações confirmou as métricas

### S8. Visualização do RF07

- [x] TASK-35: Implementar `scripts/visualizar.py` com leitura da exportação, verificação da cadeia, raiz de Merkle e prova de inclusão
  - Spec ref: AC-43, AC-44, D5
  - Done quando: exportação íntegra gera prova válida; exportação sem checkpoint gera aviso; exportação vazia não quebra

- [x] TASK-36: Implementar o HTML autocontido e o SVG da cadeia, com resumo, checkpoints, prova e auditoria
  - Spec ref: AC-44, D5
  - Done quando: a página abre offline no navegador e mostra todas as seções; acima de 200 eventos ela mostra primeiros, últimos e o bloco de omissão

- [x] TASK-37: Aplicar a lista de permissão de payload e adicionar testes de privacidade, ledger adulterado e exportação sem checkpoints
  - Spec ref: AC-45, D5
  - Done quando: nome, matrícula, CPF, conteúdo e identificadores de aprovador não aparecem no HTML; problemas de verificação aparecem na página

- [x] TASK-38: Commit `[ep4] add ledger visualization`
  - Spec ref: AC-43, AC-44, AC-45
  - Done quando: `git log` mostra o commit; testes passam; página de exemplo gerada a partir da demo
  - Nota: o commit foi feito e os testes passam; página de exemplo em `evidencias/cadeia.html`, gerada em 07/11 a partir da exportação da demo (`exportado/ledger_demo.json`), com a prova do evento 47 e a auditoria da operação da cena de IA

### S9. Demo, documentação, evidências e relatório

- [x] TASK-39: Atualizar `scripts/demo.py` com `--modelo`, `--chave-modelo`, `--preparar`, `--sem-modelo`, cena de IA e cena adversarial
  - Spec ref: AC-49, D9
  - Done quando: modelo ausente encerra com instrução clara; `--sem-modelo` é o único modo que pula a cena; a cena de IA eleva uma OP-01 para nível 3 e exige corregedor
  - Nota: relógio fixo da demo (início 10:00 e cena de IA às 22:00 em Brasília); o modelo é ligado só na cena 8, para as demais cenas mostrarem o piso de forma previsível. A demo grava `exportado/ledger_demo.json` antes do truncamento, entrada da página de exemplo da TASK-38. Validada com modelo temporário de 2.000 solicitações fora do repositório; `tests/test_demo.py` cobre o portão do modelo

- [x] TASK-40: Atualizar `scripts/ao_vivo.sh`, `docs/guia-da-demo.md`, `docs/comandos-da-demo.md` e `README.md` com preparação do modelo e visualização
  - Spec ref: AC-49, AC-50, D9
  - Done quando: a ordem preparar, subir, demonstrar, visualizar e verificar está documentada e os atalhos funcionam
  - Nota (08/11): atalhos novos `preparar_modelo`, `visualizar` e `visualizar_demo`; `ativar_ia` avisa quando falta o modelo; `demo_automatica` passou a rodar no host, para a exportação da demo ficar em `exportado/`. Dois defeitos achados no teste ao vivo: `reiniciar` subia a imagem antiga (agora usa `--build`) e mantinha os checkpoints de ensaios anteriores, que acusavam truncamento no ledger novo (agora os apaga pelo container, dono da pasta). Testado de ponta a ponta: demo automática com a página da cena de IA, e o caminho ao vivo com criação, aprovações, execução, exportação, página, verificação e prova

- [x] TASK-41: Atualizar `scripts/snapshot_ref.py` para gravar `evidencias/snapshot_ref.txt` com token ausente, falha HTTP ou sucesso, sem vazar o token
  - Spec ref: AC-51, D9
  - Done quando: execução sem token grava a evidência e retorna 2; execução com token grava `dados/snapshot_ref.json` e o resumo
  - Nota: a API do staging respondeu 0 atos para o token; o snapshot vazio e a observação estão registrados na evidência

- [x] TASK-42: Preparar o modelo completo com `python scripts/preparar_modelo.py --n 10000 --seed 42` e gerar as evidências de IA
  - Spec ref: AC-47, AC-49, D7, D9
  - Done quando: `modelos/`, `chaves/modelo.pub`, `evidencias/ia_avaliacao.*`, `ria02.*` e `ria03` usam a mesma versão de modelo
  - Nota (07/11): o `preparar_modelo.py` reaproveitava qualquer `dados/solicitacoes_42.jsonl` existente, e o da EP3 tinha 5.000 linhas. Agora confere quantidade e seed: no caminho padrão regera, com `--dados` explícito para com a explicação (`tests/test_preparar_modelo.py`). `chaves/` pertence ao root (criada pelo container) e precisa de `chown` antes do preparo

- [x] TASK-43: Executar a demo e capturar `evidencias/demo_ep4.txt`
  - Spec ref: AC-49, D9
  - Done quando: a cena de IA e a cena adversarial aparecem no transcript; a versão do modelo está registrada

- [x] TASK-44: Rodar a suíte com JUnit, executar `scripts/avaliacao.py` e gerar `evidencias/testes_ep4.txt` e `evidencias/avaliacao_ep4.*`
  - Spec ref: AC-34, AC-35, AC-36, AC-37, AC-52
  - Done quando: `completo: true`; nenhum item `falhou`, `pulado`, `nao_executado` ou `sem_teste`

- [x] TASK-45: Atualizar `relatorio/relatorio.html` com as seções da EP4, as correções da revisão e a comparação planejado versus realizado
  - Spec ref: AC-50, D9
  - Done quando: o HTML cobre solução, arquitetura, funcionamento, metodologia, resultados, RIA02, RIA03, RF07, limitações, discussão crítica e pendências; não há travessão
  - Nota (08/11): relatório reescrito para a EP4, com 18 seções: metodologia de avaliação, falhas e ataques, RIA02, RIA03, RF07, planejado versus realizado e discussão crítica; exceção de quórum descrita como decisão provisória, com seus riscos. Corrigidos a subconfiança do modelo, o mecanismo de aprovação do REF ("não vincula conteúdo nem guarda histórico") e o `openapi.json` como disponível. Desempenho segue as medições da EP3 (`metricas_ep3`), com a fonte citada

- [x] TASK-46: Gerar `relatorio/EP4_REF04_Talis_Breda.pdf` e revisar o PDF
  - Spec ref: AC-50, D9
  - Done quando: o PDF abre, tem paginação correta, não tem texto cortado e não usa travessão
  - Nota (08/11): PDF com 10 páginas A4, revisado visualmente; sem texto cortado nem travessões

- [x] TASK-47: Revisão final de segurança e escopo
  - Spec ref: AC-51, AC-52
  - Done quando: `git status` não mostra `.env`, chaves, modelos ou dados sintéticos; `grep` por `piso-v1` e `CAMPOS_V2` está vazio em `src/` e `tests/`; a verificação independente continua íntegra
  - Nota (08/11): nenhum `.env`, chave, modelo ou dado sintético fora do `.gitignore`; nenhum valor secreto do `.env` nos 123 arquivos versionáveis; `piso-v1`, `piso-v2` e `CAMPOS_V2` ausentes de `src/` e `tests/`; verificador íntegro no ledger da demo (48 eventos, 5 checkpoints) e no da demo ao vivo; suíte com 294 testes passando

- [x] TASK-48: Commit `[ep4] add ep4 evidence and report`
  - Spec ref: AC-49, AC-50, AC-51, AC-52
  - Done quando: `git log` mostra o commit; a árvore de trabalho está limpa
  - Nota (08/11): o trabalho pendente foi separado em commits por feature, a pedido do Talis: fechamento da exceção de quórum, TASK-40 (demo), testemunha de checkpoints e, por fim, este commit com evidências, relatório, PDF, plano e handoff

## Ordem sugerida de implementação
1. TASK-01 e TASK-02 (preparação)
2. TASK-03 a TASK-06 (remoção da v1)
3. TASK-07 a TASK-13 (assinatura do modelo)
4. TASK-14 a TASK-18 (checkpoint periódico)
5. TASK-19 a TASK-22 (testes de falha)
6. TASK-23 a TASK-26 (catálogo e runner)
7. TASK-27 a TASK-30 (RIA02)
8. TASK-31 a TASK-34 (RIA03)
9. TASK-35 a TASK-38 (visualização)
10. TASK-39 a TASK-48 (demo, documentos, evidências, relatório)

## Pontos de incerteza técnica e dependências
- **Modelo completo:** as tarefas TASK-42 a TASK-46 dependem de você rodar o treinamento. O código fica pronto antes; a evidência e o relatório ficam bloqueados até o modelo existir.
- **Cena de IA da demo:** a elevação para nível 3 depende do modelo real. A demo faz pré-verificação e aumenta o volume até 10. Se ainda assim não elevar, falha com mensagem clara, em vez de esconder a cena.
- **RIA02:** o efeito pode ser pequeno, porque o ataque só consegue evitar elevações. O relatório precisa descrever isso como resultado, não como falha do experimento.
- **Concorrência:** o teste usa duas conexões e dois clientes. Se o `TestClient` se mostrar instável em threads, o teste usa chamadas diretas ao `Servico` com a mesma barreira.
- **Template do Moodle:** confirmar até 12/11. Se não aparecer, o PDF segue o formato da EP1.
- **Snapshot real:** depende de `REF_API_TOKEN` e `REF_API_URL`. Sem eles, TASK-41 grava a tentativa e a pendência segue declarada.
- **Estabilidade com 3 seeds:** opcional. Se o prazo permitir, entra como tarefa extra depois da TASK-42, sem alterar os critérios de aceite.

## Correções fora do plano

- **07/11, alteração que mudava a classificação (segurança, RS04):** `_alterar_conteudo` aceitava trocar os campos sem reclassificar; uma OP-01 alterada para `registrado.nome` era executada com uma só aprovação. Corrigido com a regra `alteracao_muda_campos` (os campos da criação são imutáveis; a alteração só corrige valores), aprovada pelo aluno. Testes em `tests/test_adversarial.py`, item A-15 em `docs/metodologia-avaliacao.md`; evidências de testes, avaliação, demo e página do RF07 regeneradas (263 testes; 38 itens, 36 passaram e 2 riscos aceitos)
