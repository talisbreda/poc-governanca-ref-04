# Metodologia de avaliação da EP4

Este documento fixa o modelo de ameaça e o catálogo de falhas, ataques e riscos aceitos da PoC
REF-04. O catálogo é lido por `scripts/avaliacao.py`, que cruza cada item com o resultado real do
pytest e grava `evidencias/avaliacao_ep4.{json,md}`. A fonte única do resultado é o teste
automatizado, não a descrição deste documento.

## 1. Objetivo e escopo

A avaliação responde a três perguntas:

1. O gateway bloqueia as tentativas de desvio previstas no modelo de ameaça?
2. O verificador independente detecta adulteração, remoção e truncamento do ledger?
3. Os controles que não existem estão declarados como risco aceito, com teste que prova o
   comportamento atual?

A avaliação cobre o núcleo de governança, o ledger, os checkpoints, o cadastro de aprovadores e o
carregamento do modelo de risco. Ela não cobre a segurança do host, da rede ou do provedor de
identidade, que estão fora do escopo da PoC.

## 2. Modelo de ameaça

### 2.1 Ativos

| Ativo | Por que importa |
|---|---|
| Integridade do ledger | A trilha é a evidência de que a operação foi aprovada e executada como registrada |
| Vínculo entre aprovação e conteúdo | Uma aprovação precisa valer exatamente para o conteúdo assinado |
| Chave do serviço | Assina eventos e checkpoints; sem ela o verificador não confia na trilha |
| Chave privada do modelo | Assina os metadados do classificador usado em produção |
| Disponibilidade da execução | Uma operação aprovada precisa concluir mesmo se a evidência auxiliar falhar |
| Dados pessoais | O ledger e a exportação não podem expor nome, matrícula, CPF ou conteúdo de alteração |

### 2.2 Adversários considerados

| Adversário | Capacidade assumida |
|---|---|
| Solicitante | Cria e altera operações, tenta aprovar o próprio pedido ou trocar o conteúdo depois da aprovação |
| Aprovador malicioso | Assina envelopes, tenta replay, reutilização em outra operação ou assinatura com chave alheia |
| Insider com acesso ao banco | Executa SQL direto em `solicitacoes`, `registros` ou `eventos` |
| Administrador do banco | Desliga triggers, edita ou remove eventos, recalcula hashes |
| Operador do serviço | Controla o diretório de checkpoints e o arquivo do modelo |
| Atacante externo | Não tem chave privada de aprovador nem do serviço, mas pode tentar forjar payloads |

### 2.3 Premissas

- As chaves privadas dos aprovadores ficam com os aprovadores, fora do banco e do serviço.
- A chave privada do serviço não é gravada no banco; o verificador usa a chave pública.
- A chave privada do modelo fica em `chaves_modelo/`, fora do container, e o serviço recebe apenas
  `chaves/modelo.pub`.
- O banco de testes é real (Postgres), com triggers e privilégios iguais aos de produção local.
- O token do REF pode não estar disponível. A ausência é registrada como limitação, não como falha
  da avaliação.
- O rótulo latente do gerador sintético é referência apenas para as métricas de IA. Ele não é
  verdade sobre o mundo.

### 2.4 Fora do escopo

- Negação de serviço volumétrica e esgotamento de recursos.
- Comprometimento do host, do container ou da cadeia de suprimentos.
- Segurança de TLS, do provedor de identidade ou da rede.
- Verificação, pelo verificador independente, das assinaturas de endosso do cadastro.
- Interface web completa e implementação das operações OP-06 a OP-09.
- Comparação com gradient boosting.

## 3. Como ler o catálogo

Cada linha tem sete colunas:

- `ID`: `F-nn` para falha, `A-nn` para ataque e `R-nn` para risco aceito.
- `Categoria`: `Falha`, `Ataque` ou `Robustez`.
- `Ameaça ou falha`: a condição testada.
- `Controle esperado`: o comportamento que o sistema deve ter.
- `Teste`: o nodeid exato do pytest, entre crases.
- `Resultado esperado`: `passou` ou `risco_aceito`.
- `Risco residual`: o que continua exposto mesmo com o controle.

Um item `risco_aceito` não é falha da avaliação: o teste prova que o sistema se comporta como
documentado e o risco fica registrado para tratamento organizacional. Um item cujo teste falha,
foi pulado ou não foi executado torna a avaliação incompleta.

## 4. Catálogo

| ID | Categoria | Ameaça ou falha | Controle esperado | Teste | Resultado esperado | Risco residual |
|---|---|---|---|---|---|---|
| F-01 | Falha | Conteúdo da solicitação alterado no banco depois das aprovações | Execução bloqueada com `conteudo_adulterado` | `tests/test_falhas.py::test_deve_bloquear_execucao_quando_o_conteudo_e_alterado_no_banco` | passou | A alteração é detectada na execução, não no momento da escrita |
| F-02 | Falha | Alvo alterado no registro depois das aprovações | Execução bloqueada com `alvo_alterado` | `tests/test_falhas.py::test_deve_bloquear_execucao_quando_o_alvo_e_alterado_no_registro` | passou | O registro pode ser alterado por quem tem escrita direta; a detecção ocorre na execução |
| F-03 | Falha | Evento editado na exportação do ledger | Verificador aponta conteúdo divergente do hash | `tests/test_falhas.py::test_deve_detectar_evento_editado_no_ledger` | passou | A detecção depende de o auditor verificar a exportação, não do banco em tempo real |
| F-04 | Falha | Evento removido do meio da cadeia | Verificador aponta lacuna de sequência | `tests/test_falhas.py::test_deve_detectar_lacuna_quando_um_evento_e_removido` | passou | Uma remoção que preserve a numeração exigiria reescrever hashes e assinaturas |
| F-05 | Falha | Eventos reordenados na exportação | Verificador aponta encadeamento quebrado | `tests/test_falhas.py::test_deve_detectar_reordenacao_de_eventos` | passou | A ordem é verificada pela cadeia de hashes, não por um relógio confiável |
| F-06 | Falha | Assinatura do serviço trocada em um evento | Verificador aponta assinatura inválida | `tests/test_falhas.py::test_deve_detectar_assinatura_de_servico_invalida` | passou | Quem tiver a chave privada do serviço pode assinar eventos novos; a chave fica fora do banco |
| F-07 | Falha | Últimos eventos removidos do ledger | Verificador aponta truncamento contra checkpoint anterior | `tests/test_falhas.py::test_deve_detectar_truncamento_com_checkpoint_anterior` | passou | O truncamento posterior ao último checkpoint não é detectado; a janela é de até 300 segundos com o checkpoint periódico |
| F-08 | Falha | Checkpoint com assinatura inválida | Checkpoint recusado | `tests/test_falhas.py::test_deve_recusar_checkpoint_com_assinatura_invalida` | passou | O verificador precisa da chave pública correta do serviço |
| F-09 | Falha | Checkpoint com raiz divergente do ledger | Verificador aponta raiz divergente | `tests/test_falhas.py::test_deve_apontar_raiz_divergente_no_checkpoint` | passou | Um checkpoint forjado com a chave do serviço seria aceito, por definição de confiança |
| F-10 | Falha | Prova de inclusão alterada | Prova recusada | `tests/test_falhas.py::test_deve_recusar_prova_de_inclusao_alterada` | passou | A prova só é válida para o checkpoint e o tamanho usados na geração |
| F-11 | Falha | Duas execuções simultâneas da mesma operação | Uma execução conclui e a outra é bloqueada; o registro é aplicado uma vez | `tests/test_falhas.py::test_deve_executar_uma_unica_vez_sob_duas_execucoes_concorrentes` | passou | A garantia é local ao banco; réplicas com bancos distintos não estão no escopo |
| F-12 | Falha | Diretório de checkpoints indisponível na execução | Operação conclui e a falha de checkpoint vai para o log | `tests/test_falhas.py::test_deve_concluir_operacao_quando_o_checkpoint_falha` | passou | A operação fica sem checkpoint de término até a próxima emissão periódica |
| F-13 | Falha | Aprovador desativado depois de aprovar | Execução bloqueada com `quorum_insuficiente_na_execucao` | `tests/test_falhas.py::test_deve_bloquear_execucao_quando_o_aprovador_e_desativado` | passou | Uma desativação após a execução não desfaz a operação |
| F-14 | Falha | Aprovação expirada antes da execução | Execução bloqueada com `quorum_insuficiente_na_execucao` | `tests/test_falhas.py::test_deve_bloquear_execucao_quando_a_aprovacao_expira` | passou | O prazo depende do relógio do serviço e da tolerância de dois minutos |
| F-15 | Falha | Operação de nível 3 sem registrador externo | Execução bloqueada com `registrador_externo_exigido` | `tests/test_falhas.py::test_deve_bloquear_execucao_de_nivel_3_sem_registrador_externo` | passou | A independência é verificada por papel e serventia, não por vínculo pessoal |
| F-16 | Falha | Operação executada depois do prazo | Execução bloqueada com `operacao_expirada` | `tests/test_falhas.py::test_deve_bloquear_execucao_de_operacao_expirada` | passou | O prazo é fixo em sete dias e não é configurável por tipo de operação |
| F-17 | Falha | Modelo de risco ausente no serviço | Serviço aplica só o piso e registra `ia: {aplicada: false}` | `tests/test_falhas.py::test_deve_aplicar_so_o_piso_quando_o_modelo_esta_ausente` | passou | Sem modelo, o nível final é sempre o piso e não há ganho de classificação |
| F-18 | Falha | Arquivo do modelo adulterado depois do treino | `ModeloRisco.carregar` recusa o modelo pelo `sha256` | `tests/test_falhas.py::test_deve_recusar_modelo_quando_o_sha256_nao_confere` | passou | O `sha256` sozinho não protege contra quem reescreve o arquivo e os metadados, por isso há assinatura |
| F-19 | Falha | Metadados do modelo adulterados | `ModeloRisco.carregar` recusa pela assinatura | `tests/test_falhas.py::test_deve_recusar_modelo_quando_os_metadados_foram_adulterados` | passou | Quem tiver a chave privada do modelo pode assinar metadados novos |
| F-20 | Falha | Metadados do modelo sem assinatura | `ModeloRisco.carregar` recusa o modelo | `tests/test_falhas.py::test_deve_recusar_modelo_sem_assinatura` | passou | Modelos gerados por `ref04.ia.treinar` sem chave precisam ser assinados por `scripts/preparar_modelo.py` |
| F-21 | Falha | Chave pública do modelo ausente no serviço | `ModeloRisco.carregar` recusa o modelo e registra o motivo | `tests/test_falhas.py::test_deve_recusar_modelo_quando_nao_ha_chave_publica` | passou | Sem a chave pública, o serviço sobe com o piso e não usa IA |
| F-22 | Falha | Testemunha de checkpoints indisponível na emissão | A operação conclui, o checkpoint fica no servidor e a falha vai para o log | `tests/test_testemunha.py::test_deve_concluir_a_operacao_quando_a_testemunha_esta_indisponivel` | passou | Os checkpoints que faltam na testemunha aparecem como aviso no verificador até ela voltar |
| A-01 | Ataque | Aprovador assina a versão antiga depois de o solicitante alterar o conteúdo | Decisão bloqueada com `conteudo_divergente`; aprovações anteriores são invalidadas | `tests/test_adversarial.py::test_alteracao_do_conteudo_entre_aprovacoes_invalida_a_anterior` | passou | A alteração é permitida; o controle invalida o que foi aprovado, não impede a edição |
| A-02 | Ataque | Replay da mesma aprovação assinada | Segunda decisão bloqueada com `replay` | `tests/test_adversarial.py::test_replay_da_mesma_aprovacao` | passou | O nonce é verificável no banco; um banco restaurado de backup poderia aceitar replay antigo |
| A-03 | Ataque | Aprovação de uma operação reutilizada em outra | Decisão bloqueada com `envelope_de_outra_operacao` | `tests/test_adversarial.py::test_aprovacao_reutilizada_em_outra_operacao` | passou | O envelope é vinculado ao identificador da operação e ao hash do conteúdo |
| A-04 | Ataque | Solicitante tenta aprovar o próprio pedido sem a exceção de quórum | Decisão bloqueada com `solicitante_nao_pode_aprovar` | `tests/test_adversarial.py::test_solicitante_nao_aprova_o_proprio_pedido` | passou | Dois cadastros da mesma pessoa permitem contornar a regra; ver R-02 |
| A-05 | Ataque | Aprovador com papel fora da vaga tenta decidir | Decisão bloqueada com `papel_inadequado` | `tests/test_adversarial.py::test_papel_inadequado` | passou | O papel vem do token verificado, não do corpo da requisição |
| A-06 | Ataque | Mesmo aprovador tenta contar duas vezes | Segunda decisão bloqueada com `aprovador_repetido` | `tests/test_adversarial.py::test_mesmo_aprovador_duas_vezes` | passou | A repetição é por identificador de aprovador, não por pessoa física; ver R-02 |
| A-07 | Ataque | Assinatura forjada com a chave de outro aprovador | Decisão bloqueada com `assinatura_invalida` | `tests/test_adversarial.py::test_assinatura_forjada` | passou | Quem tiver a chave privada de um aprovador ativo pode assinar como ele |
| A-08 | Ataque | Envelope assinado com versão de política diferente | Decisão bloqueada com `versao_politica_divergente` | `tests/test_adversarial.py::test_versao_de_politica_divergente` | passou | A versão é comparada com a política em uso; não há negociação entre versões |
| A-09 | Ataque | Servidor esconde conteúdo e pede assinatura ao aprovador | CLI recusa assinar quando o hash não confere | `tests/test_adversarial.py::test_cli_recusa_assinar_se_o_servidor_mentir_o_hash` | passou | A CLI confere o conteúdo recebido, mas não protege contra um cliente que assine sem conferir |
| A-10 | Ataque | Aplicação tenta alterar ou apagar eventos | Banco recusa com `InsufficientPrivilege` | `tests/test_adversarial.py::test_papel_da_aplicacao_nao_altera_nem_apaga_eventos` | passou | O privilégio do usuário da aplicação precisa continuar restrito em produção |
| A-11 | Ataque | Administrador tenta apagar eventos | Trigger recusa a exclusão | `tests/test_adversarial.py::test_trigger_bloqueia_ate_o_administrador` | passou | O administrador ainda pode desligar o trigger; a detecção fica com o verificador |
| A-12 | Ataque | Administrador desliga o trigger e edita um evento | Verificador detecta hash divergente | `tests/test_adversarial.py::test_superusuario_edita_evento_e_o_verificador_detecta` | passou | A detecção é posterior e depende de alguém executar a verificação |
| A-13 | Ataque | Administrador desliga o trigger e remove um evento | Verificador detecta lacuna e encadeamento quebrado | `tests/test_adversarial.py::test_superusuario_remove_evento_do_meio` | passou | A trilha original só é recuperável a partir de backup ou exportação anterior |
| A-14 | Ataque | Administrador recalcula hashes para esconder a edição | Verificador detecta assinatura do serviço inválida | `tests/test_adversarial.py::test_superusuario_recalcula_hashes_mas_nao_tem_a_chave_do_servico` | passou | Quem obtiver a chave privada do serviço pode reescrever a cadeia de forma consistente |
| A-15 | Ataque | Solicitante cria uma operação de nível baixo e altera os campos para uma de nível maior | Alteração bloqueada com `alteracao_muda_campos`; a operação mantém conteúdo e aprovações | `tests/test_adversarial.py::test_deve_bloquear_alteracao_que_troca_o_campo_por_um_de_nivel_maior` | passou | A alteração só corrige valores; mudar a natureza do pedido exige uma nova operação, com nova classificação |
| A-16 | Ataque | Solicitante tenta usar a exceção de quórum quando há outro aprovador ativo do seu papel | Exceção não registrada; decisão bloqueada com `solicitante_nao_pode_aprovar` | `tests/test_excecao.py::test_nao_deve_aplicar_a_excecao_quando_ha_outro_substituto_ativo` | passou | A elegibilidade depende do cadastro ativo; ver R-03 |
| A-17 | Ataque | Oficial tenta aprovar o próprio pedido de nível 1 | Exceção nunca registrada no nível 1; decisão bloqueada com `solicitante_nao_pode_aprovar` | `tests/test_excecao.py::test_nao_deve_aplicar_a_excecao_quando_o_nivel_e_1` | passou | Uma serventia com uma única pessoa que aprova não consegue fechar nem o nível 1 |
| A-18 | Ataque | Solicitante com a exceção tenta ocupar também a vaga do outro papel | Segunda decisão bloqueada com `aprovador_repetido` | `tests/test_excecao.py::test_deve_bloquear_a_segunda_aprovacao_do_solicitante_quando_ele_ja_ocupou_a_vaga` | passou | A operação continua dependendo de outra pessoa |
| A-19 | Ataque | Decisão do solicitante cairia numa vaga diferente da reservada | Decisão bloqueada com `vaga_fora_da_excecao` | `tests/test_excecao.py::test_deve_bloquear_o_solicitante_quando_a_vaga_nao_e_a_da_excecao` | passou | Com o catálogo atual o caso não ocorre; o teste monta a operação direto no ledger |
| A-20 | Ataque | Execução só com a aprovação do solicitante | Execução bloqueada com `aprovacao_externa_ausente` | `tests/test_excecao.py::test_deve_bloquear_a_execucao_quando_so_o_solicitante_aprovou` | passou | Com o catálogo atual o caso não ocorre; o teste monta a operação direto no ledger |
| A-21 | Ataque | Ledger mostra decisão do solicitante sem exceção registrada, ou fora da vaga reservada | Verificador aponta a decisão | `tests/test_excecao.py::test_deve_apontar_decisao_do_solicitante_quando_ocupa_outra_vaga` | passou | O verificador não refaz a elegibilidade, porque a desativação de aprovadores não gera evento |
| A-22 | Ataque | Ledger mostra execução cujo único aprovador é o solicitante | Verificador aponta a execução | `tests/test_excecao.py::test_deve_apontar_execucao_quando_o_unico_aprovador_e_o_solicitante` | passou | A detecção é posterior e depende de alguém executar a verificação |
| A-23 | Ataque | Superusuário trunca o ledger e apaga o arquivo de checkpoints do servidor | Verificador aponta o truncamento com a cópia da testemunha, obtida fora do serviço | `tests/test_testemunha.py::test_deve_detectar_o_truncamento_pela_testemunha_quando_o_arquivo_do_servidor_foi_apagado` | passou | Na PoC, a testemunha fica na mesma máquina; quem tem a chave do serviço ainda pode forjar checkpoints nas duas cópias |
| R-01 | Robustez | Conluio com o quórum completo: todos os aprovadores exigidos agem juntos | O sistema verifica o processo, não a intenção; o quórum completo conivente executa a operação | `tests/test_falhas.py::test_aceita_conluio_quando_o_quorum_completo_aprova` | risco_aceito | Não há controle técnico contra conluio; a mitigação exige investigação posterior e segregação organizacional |
| R-02 | Robustez | Mesma pessoa física com dois cadastros e chaves distintas | Dois cadastros preenchem duas vagas, porque o sistema distingue chaves, não pessoas | `tests/test_falhas.py::test_aceita_a_mesma_pessoa_em_dois_cadastros_quando_as_chaves_sao_distintas` | risco_aceito | A identidade é validada apenas no cadastro; deduplicação exigiria prova de vida ou base externa |
| R-03 | Robustez | Insider desativa, direto no banco, o outro aprovador do seu papel para ganhar a exceção de quórum | A exceção é aplicada e fica registrada em `operacao_criada`; a operação ainda exige outra pessoa | `tests/test_excecao.py::test_aceita_a_excecao_quando_o_outro_do_papel_foi_desativado_antes_do_pedido` | risco_aceito | A desativação de aprovadores não tem rota governada nem evento no ledger |

## 5. Riscos aceitos

R-01, R-02 e R-03 são riscos de natureza organizacional, não falhas de implementação. O teste associado
prova que o comportamento atual é exatamente o documentado, e o runner os contabiliza como
`risco_aceito`, sem reprovar a avaliação.

- R-01: se todos os aprovadores exigidos pelo nível agirem em conluio, a operação é executada. O
  controle garante que o processo foi cumprido, não que a decisão foi correta. A mitigação está em
  segregação de funções, auditoria posterior e canal de denúncia.
- R-02: o cadastro distingue chaves públicas, não pessoas. A mesma pessoa com dois cadastros e duas
  chaves pode preencher duas vagas. A deduplicação exigiria prova de vida, base externa ou
  vinculação biométrica, que estão fora do escopo da PoC.
- R-03: a exceção de quórum, que deixa o solicitante ocupar a vaga do próprio papel quando ninguém
  mais na serventia tem esse papel, depende de quem está ativo no cadastro. Hoje a desativação é
  feita direto no banco, sem rota governada nem evento no ledger, então um insider com acesso ao
  banco pode desativar o colega antes de pedir. Mesmo assim a operação exige outra pessoa, e a
  exceção fica registrada na criação. A mitigação seria tornar a desativação uma operação
  governada, com evento no ledger.

## 6. Como reproduzir

```bash
python scripts/avaliacao.py
python scripts/avaliacao.py --junit /tmp/junit.xml
python scripts/avaliacao.py --catalogo docs/metodologia-avaliacao.md --evidencias evidencias
```

Sem `--junit`, o runner executa a suíte completa e usa o XML gerado. Com `--junit`, ele apenas lê um
resultado já existente, o que permite avaliar uma execução feita em outro ambiente.

O código de saída é 0 apenas quando todos os itens estão `passou` ou `risco_aceito`. Qualquer item
`falhou`, `pulado`, `nao_executado` ou `sem_teste` produz código 1 e aparece na lista de problemas
da evidência.

## 7. Limitações declaradas

- O catálogo referencia testes do repositório, não uma especificação externa. Se um teste for
  renomeado, o item aparece como `nao_executado` até o catálogo ser atualizado.
- A avaliação mede o comportamento observado no banco de testes local, não em produção.
- O snapshot real da API do REF pode não estar disponível. A tentativa fica documentada no
  relatório e não altera o resultado dos testes.
- As métricas de IA usam um rótulo latente sintético. Elas medem consistência do classificador com
  o gerador, não acerto sobre casos reais.
