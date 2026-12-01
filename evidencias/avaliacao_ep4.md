# Avaliação da EP4

Gerado em 2026-12-01T21:04:47+00:00 a partir do commit `8f021a6`.

**Resultado:** completo. Suíte com 330 testes.

## Resumo

| Status | Itens |
|---|---|
| passou | 45 |
| risco_aceito | 3 |
| falhou | 0 |
| pulado | 0 |
| nao_executado | 0 |
| sem_teste | 0 |

## Itens por categoria

### Falha

| ID | Ameaça ou falha | Teste | Esperado | Resultado | Risco residual |
|---|---|---|---|---|---|
| F-01 | Conteúdo da solicitação alterado no banco depois das aprovações | `tests/test_falhas.py::test_deve_bloquear_execucao_quando_o_conteudo_e_alterado_no_banco` | passou | passou | A alteração é detectada na execução, não no momento da escrita |
| F-02 | Alvo alterado no registro depois das aprovações | `tests/test_falhas.py::test_deve_bloquear_execucao_quando_o_alvo_e_alterado_no_registro` | passou | passou | O registro pode ser alterado por quem tem escrita direta; a detecção ocorre na execução |
| F-03 | Evento editado na exportação do ledger | `tests/test_falhas.py::test_deve_detectar_evento_editado_no_ledger` | passou | passou | A detecção depende de o auditor verificar a exportação, não do banco em tempo real |
| F-04 | Evento removido do meio da cadeia | `tests/test_falhas.py::test_deve_detectar_lacuna_quando_um_evento_e_removido` | passou | passou | Uma remoção que preserve a numeração exigiria reescrever hashes e assinaturas |
| F-05 | Eventos reordenados na exportação | `tests/test_falhas.py::test_deve_detectar_reordenacao_de_eventos` | passou | passou | A ordem é verificada pela cadeia de hashes, não por um relógio confiável |
| F-06 | Assinatura do serviço trocada em um evento | `tests/test_falhas.py::test_deve_detectar_assinatura_de_servico_invalida` | passou | passou | Quem tiver a chave privada do serviço pode assinar eventos novos; a chave fica fora do banco |
| F-07 | Últimos eventos removidos do ledger | `tests/test_falhas.py::test_deve_detectar_truncamento_com_checkpoint_anterior` | passou | passou | O truncamento posterior ao último checkpoint não é detectado; a janela é de até 300 segundos com o checkpoint periódico |
| F-08 | Checkpoint com assinatura inválida | `tests/test_falhas.py::test_deve_recusar_checkpoint_com_assinatura_invalida` | passou | passou | O verificador precisa da chave pública correta do serviço |
| F-09 | Checkpoint com raiz divergente do ledger | `tests/test_falhas.py::test_deve_apontar_raiz_divergente_no_checkpoint` | passou | passou | Um checkpoint forjado com a chave do serviço seria aceito, por definição de confiança |
| F-10 | Prova de inclusão alterada | `tests/test_falhas.py::test_deve_recusar_prova_de_inclusao_alterada` | passou | passou | A prova só é válida para o checkpoint e o tamanho usados na geração |
| F-11 | Duas execuções simultâneas da mesma operação | `tests/test_falhas.py::test_deve_executar_uma_unica_vez_sob_duas_execucoes_concorrentes` | passou | passou | A garantia é local ao banco; réplicas com bancos distintos não estão no escopo |
| F-12 | Diretório de checkpoints indisponível na execução | `tests/test_falhas.py::test_deve_concluir_operacao_quando_o_checkpoint_falha` | passou | passou | A operação fica sem checkpoint de término até a próxima emissão periódica |
| F-13 | Aprovador desativado depois de aprovar | `tests/test_falhas.py::test_deve_bloquear_execucao_quando_o_aprovador_e_desativado` | passou | passou | Uma desativação após a execução não desfaz a operação |
| F-14 | Aprovação expirada antes da execução | `tests/test_falhas.py::test_deve_bloquear_execucao_quando_a_aprovacao_expira` | passou | passou | O prazo depende do relógio do serviço e da tolerância de dois minutos |
| F-15 | Operação de nível 3 sem registrador externo | `tests/test_falhas.py::test_deve_bloquear_execucao_de_nivel_3_sem_registrador_externo` | passou | passou | A independência é verificada por papel e serventia, não por vínculo pessoal |
| F-16 | Operação executada depois do prazo | `tests/test_falhas.py::test_deve_bloquear_execucao_de_operacao_expirada` | passou | passou | O prazo é fixo em sete dias e não é configurável por tipo de operação |
| F-17 | Modelo de risco ausente no serviço | `tests/test_falhas.py::test_deve_aplicar_so_o_piso_quando_o_modelo_esta_ausente` | passou | passou | Sem modelo, o nível final é sempre o piso e não há ganho de classificação |
| F-18 | Arquivo do modelo adulterado depois do treino | `tests/test_falhas.py::test_deve_recusar_modelo_quando_o_sha256_nao_confere` | passou | passou | O `sha256` sozinho não protege contra quem reescreve o arquivo e os metadados, por isso há assinatura |
| F-19 | Metadados do modelo adulterados | `tests/test_falhas.py::test_deve_recusar_modelo_quando_os_metadados_foram_adulterados` | passou | passou | Quem tiver a chave privada do modelo pode assinar metadados novos |
| F-20 | Metadados do modelo sem assinatura | `tests/test_falhas.py::test_deve_recusar_modelo_sem_assinatura` | passou | passou | Modelos gerados por `ref04.ia.treinar` sem chave precisam ser assinados por `scripts/preparar_modelo.py` |
| F-21 | Chave pública do modelo ausente no serviço | `tests/test_falhas.py::test_deve_recusar_modelo_quando_nao_ha_chave_publica` | passou | passou | Sem a chave pública, o serviço sobe com o piso e não usa IA |
| F-22 | Testemunha de checkpoints indisponível na emissão | `tests/test_testemunha.py::test_deve_concluir_a_operacao_quando_a_testemunha_esta_indisponivel` | passou | passou | Os checkpoints que faltam na testemunha aparecem como aviso no verificador até ela voltar |

### Ataque

| ID | Ameaça ou falha | Teste | Esperado | Resultado | Risco residual |
|---|---|---|---|---|---|
| A-01 | Aprovador assina a versão antiga depois de o solicitante alterar o conteúdo | `tests/test_adversarial.py::test_alteracao_do_conteudo_entre_aprovacoes_invalida_a_anterior` | passou | passou | A alteração é permitida; o controle invalida o que foi aprovado, não impede a edição |
| A-02 | Replay da mesma aprovação assinada | `tests/test_adversarial.py::test_replay_da_mesma_aprovacao` | passou | passou | O nonce é verificável no banco; um banco restaurado de backup poderia aceitar replay antigo |
| A-03 | Aprovação de uma operação reutilizada em outra | `tests/test_adversarial.py::test_aprovacao_reutilizada_em_outra_operacao` | passou | passou | O envelope é vinculado ao identificador da operação e ao hash do conteúdo |
| A-04 | Solicitante tenta aprovar o próprio pedido sem a exceção de quórum | `tests/test_adversarial.py::test_solicitante_nao_aprova_o_proprio_pedido` | passou | passou | Dois cadastros da mesma pessoa permitem contornar a regra; ver R-02 |
| A-05 | Aprovador com papel fora da vaga tenta decidir | `tests/test_adversarial.py::test_papel_inadequado` | passou | passou | O papel vem do token verificado, não do corpo da requisição |
| A-06 | Mesmo aprovador tenta contar duas vezes | `tests/test_adversarial.py::test_mesmo_aprovador_duas_vezes` | passou | passou | A repetição é por identificador de aprovador, não por pessoa física; ver R-02 |
| A-07 | Assinatura forjada com a chave de outro aprovador | `tests/test_adversarial.py::test_assinatura_forjada` | passou | passou | Quem tiver a chave privada de um aprovador ativo pode assinar como ele |
| A-08 | Envelope assinado com versão de política diferente | `tests/test_adversarial.py::test_versao_de_politica_divergente` | passou | passou | A versão é comparada com a política em uso; não há negociação entre versões |
| A-09 | Servidor esconde conteúdo e pede assinatura ao aprovador | `tests/test_adversarial.py::test_cli_recusa_assinar_se_o_servidor_mentir_o_hash` | passou | passou | A CLI confere o conteúdo recebido, mas não protege contra um cliente que assine sem conferir |
| A-10 | Aplicação tenta alterar ou apagar eventos | `tests/test_adversarial.py::test_papel_da_aplicacao_nao_altera_nem_apaga_eventos` | passou | passou | O privilégio do usuário da aplicação precisa continuar restrito em produção |
| A-11 | Administrador tenta apagar eventos | `tests/test_adversarial.py::test_trigger_bloqueia_ate_o_administrador` | passou | passou | O administrador ainda pode desligar o trigger; a detecção fica com o verificador |
| A-12 | Administrador desliga o trigger e edita um evento | `tests/test_adversarial.py::test_superusuario_edita_evento_e_o_verificador_detecta` | passou | passou | A detecção é posterior e depende de alguém executar a verificação |
| A-13 | Administrador desliga o trigger e remove um evento | `tests/test_adversarial.py::test_superusuario_remove_evento_do_meio` | passou | passou | A trilha original só é recuperável a partir de backup ou exportação anterior |
| A-14 | Administrador recalcula hashes para esconder a edição | `tests/test_adversarial.py::test_superusuario_recalcula_hashes_mas_nao_tem_a_chave_do_servico` | passou | passou | Quem obtiver a chave privada do serviço pode reescrever a cadeia de forma consistente |
| A-15 | Solicitante cria uma operação de nível baixo e altera os campos para uma de nível maior | `tests/test_adversarial.py::test_deve_bloquear_alteracao_que_troca_o_campo_por_um_de_nivel_maior` | passou | passou | A alteração só corrige valores; mudar a natureza do pedido exige uma nova operação, com nova classificação |
| A-16 | Solicitante tenta usar a exceção de quórum quando há outro aprovador ativo do seu papel | `tests/test_excecao.py::test_nao_deve_aplicar_a_excecao_quando_ha_outro_substituto_ativo` | passou | passou | A elegibilidade depende do cadastro ativo; ver R-03 |
| A-17 | Oficial tenta aprovar o próprio pedido de nível 1 | `tests/test_excecao.py::test_nao_deve_aplicar_a_excecao_quando_o_nivel_e_1` | passou | passou | Uma serventia com uma única pessoa que aprova não consegue fechar nem o nível 1 |
| A-18 | Solicitante com a exceção tenta ocupar também a vaga do outro papel | `tests/test_excecao.py::test_deve_bloquear_a_segunda_aprovacao_do_solicitante_quando_ele_ja_ocupou_a_vaga` | passou | passou | A operação continua dependendo de outra pessoa |
| A-19 | Decisão do solicitante cairia numa vaga diferente da reservada | `tests/test_excecao.py::test_deve_bloquear_o_solicitante_quando_a_vaga_nao_e_a_da_excecao` | passou | passou | Com o catálogo atual o caso não ocorre; o teste monta a operação direto no ledger |
| A-20 | Execução só com a aprovação do solicitante | `tests/test_excecao.py::test_deve_bloquear_a_execucao_quando_so_o_solicitante_aprovou` | passou | passou | Com o catálogo atual o caso não ocorre; o teste monta a operação direto no ledger |
| A-21 | Ledger mostra decisão do solicitante sem exceção registrada, ou fora da vaga reservada | `tests/test_excecao.py::test_deve_apontar_decisao_do_solicitante_quando_ocupa_outra_vaga` | passou | passou | O verificador não refaz a elegibilidade, porque a desativação de aprovadores não gera evento |
| A-22 | Ledger mostra execução cujo único aprovador é o solicitante | `tests/test_excecao.py::test_deve_apontar_execucao_quando_o_unico_aprovador_e_o_solicitante` | passou | passou | A detecção é posterior e depende de alguém executar a verificação |
| A-23 | Superusuário trunca o ledger e apaga o arquivo de checkpoints do servidor | `tests/test_testemunha.py::test_deve_detectar_o_truncamento_pela_testemunha_quando_o_arquivo_do_servidor_foi_apagado` | passou | passou | Na PoC, a testemunha fica na mesma máquina; quem tem a chave do serviço ainda pode forjar checkpoints nas duas cópias |

### Robustez

| ID | Ameaça ou falha | Teste | Esperado | Resultado | Risco residual |
|---|---|---|---|---|---|
| R-01 | Conluio com o quórum completo: todos os aprovadores exigidos agem juntos | `tests/test_falhas.py::test_aceita_conluio_quando_o_quorum_completo_aprova` | risco_aceito | passou | Não há controle técnico contra conluio; a mitigação exige investigação posterior e segregação organizacional |
| R-02 | Mesma pessoa física com dois cadastros e chaves distintas | `tests/test_falhas.py::test_aceita_a_mesma_pessoa_em_dois_cadastros_quando_as_chaves_sao_distintas` | risco_aceito | passou | A identidade é validada apenas no cadastro; deduplicação exigiria prova de vida ou base externa |
| R-03 | Insider desativa, direto no banco, o outro aprovador do seu papel para ganhar a exceção de quórum | `tests/test_excecao.py::test_aceita_a_excecao_quando_o_outro_do_papel_foi_desativado_antes_do_pedido` | risco_aceito | passou | A desativação de aprovadores não tem rota governada nem evento no ledger |

## Problemas

Nenhum item falhou, foi pulado, não foi executado ou ficou sem teste.
