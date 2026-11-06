# Spec Funcional: EP4, Consolidação e Avaliação
**Versão:** 1.0
**Status:** in progress
**Discovery:** specs/wip/ep4/discovery.md

## Contexto
A EP3 entregou o núcleo da PoC funcionando e uma primeira rodada de métricas. A EP4 exige consolidar: demonstrar o funcionamento completo, avaliar sob falha e sob ataque, analisar as métricas com método, comparar o planejado com o realizado e assumir as limitações em discussão crítica.

O que existe hoje cobre o caminho feliz e vários ataques isolados, mas falta:
- um **catálogo de ameaças e falhas** que ligue cada cenário ao controle esperado, ao teste que o cobre e ao resultado observado;
- o **RIA02** medindo o ataque relevante, que é burlar os sinais calculados pelo sistema, e não apenas confirmar que atributos declarados ficam fora do vetor;
- o **RIA03** fechado com a análise completa do ganho sobre o piso;
- o **RF07** com uma visualização útil para auditoria, e não só JSON;
- a limpeza de dívidas declaradas: compatibilidade com `piso-v1`, janela de truncamento após o último checkpoint e metadados do modelo sem assinatura;
- o relatório cumulativo com os itens obrigatórios da EP4 e as correções apontadas na revisão.

## Usuários e Benefício
- **Banca e professores:** evidência organizada de que os controles resistem a falhas e ataques, com resultado e risco residual para cada cenário.
- **Auditor:** visualização da cadeia, dos checkpoints e de uma prova de inclusão, com verificação independente e sem confiar no operador do banco.
- **Aprovadores e serventia:** confirmação de que insider, replay, conteúdo alterado, banco adulterado e modelo trocado não produzem execução indevida.
- **Aluno:** relatório final cumulativo com metodologia, resultados, comparação planejado versus realizado, discussão crítica e pendências.

## Comportamento Esperado

### Bloco 1: Metodologia de avaliação
**Fluxo: catálogo de ameaças e falhas**
DADO o conjunto de controles da PoC (quórum, assinatura, janela, ledger, Merkle, checkpoint, classificador)
QUANDO a avaliação é planejada
ENTÃO existe um catálogo em `docs/metodologia-avaliacao.md` com, para cada item: identificador, ameaça ou falha, controle esperado, teste automatizado que cobre, resultado esperado e risco residual

**Fluxo: execução reproduzível da avaliação**
DADO o ambiente da PoC com banco de testes
QUANDO `scripts/avaliacao.py` é executado
ENTÃO ele roda a suíte de falhas e a suíte adversarial, cruza os resultados com o catálogo e grava `evidencias/avaliacao_ep4.{json,md}` com o resultado de cada item

**Fluxo: item sem teste**
DADO um item do catálogo sem teste automatizado associado
QUANDO a avaliação é executada
ENTÃO o item aparece como `sem_teste` no relatório de evidências e a avaliação não pode ser considerada completa

### Bloco 2: Testes de falha
**Fluxo: adulteração direta no banco**
DADO uma operação com aprovações válidas
QUANDO um insider com acesso ao banco altera o conteúdo da solicitação
ENTÃO a execução é bloqueada por `conteudo_adulterado` e nada é escrito no registro

**Fluxo: adulteração do alvo**
DADO uma operação com aprovações válidas
QUANDO o ato alvo é alterado no registro
ENTÃO a execução é bloqueada por `alvo_alterado`

**Fluxo: adulteração do ledger**
DADO um ledger já verificado
QUANDO um superusuário edita, remove ou reordena eventos, ou recalcula hashes sem a chave do serviço
ENTÃO o verificador aponta conteúdo divergente, lacuna, encadeamento quebrado ou assinatura inválida

**Fluxo: truncamento do final**
DADO um checkpoint assinado anterior ao truncamento
QUANDO os últimos eventos são removidos
ENTÃO o verificador aponta `truncamento`

**Fluxo: checkpoint ou prova inválidos**
DADO um checkpoint com assinatura trocada ou raiz divergente, ou uma prova de inclusão alterada
QUANDO o verificador é executado
ENTÃO o checkpoint ou a prova é apontado como inválido

**Fluxo: concorrência**
DADO duas tentativas de execução da mesma operação aprovada
QUANDO as duas chegam ao mesmo tempo
ENTÃO apenas uma executa, a outra é bloqueada por estado já executado, e o registro é aplicado uma única vez

**Fluxo: indisponibilidade de checkpoint**
DADO que o diretório de checkpoints está indisponível
QUANDO uma operação termina
ENTÃO a operação é concluída e registrada, a falha de checkpoint vai para o log e o problema fica declarado

**Fluxo: modelo inválido**
DADO um modelo ausente, corrompido, com sha256 divergente ou com metadados adulterados
QUANDO uma operação é criada
ENTÃO o serviço aplica só o piso e registra `ia: {aplicada: false}`

**Fluxo: aprovação que deixa de valer**
DADO uma aprovação válida no momento da decisão
QUANDO o aprovador é desativado, a aprovação expira ou ela deixa de caber na vaga antes da execução
ENTÃO a aprovação não conta e a execução é bloqueada por quórum insuficiente

**Fluxo: quórum incompleto**
DADO uma operação de nível 3 sem a aprovação do corregedor
QUANDO a execução é tentada
ENTÃO o bloqueio é `corregedor_exigido`

### Bloco 3: Testes adversariais
**Fluxo: insider sozinho**
DADO um oficial mal-intencionado da serventia titular
QUANDO ele tenta aprovar sozinho uma operação de nível 2 ou 3, cadastrar um aprovador fictício ou executar sem quórum
ENTÃO nenhuma tentativa é bem-sucedida e todas ficam registradas no ledger

**Fluxo: cliente mentiroso**
DADO um cliente que recebe do servidor uma visão com hash de conteúdo diferente do real
QUANDO ele tenta assinar o envelope
ENTÃO a CLI recusa assinar

**Fluxo: replay e reutilização**
DADO um envelope de aprovação já usado
QUANDO ele é reapresentado na mesma operação ou em outra
ENTÃO a decisão é bloqueada por replay ou por envelope de outra operação

**Fluxo: serventia estranha**
DADO um usuário de outra serventia
QUANDO ele tenta solicitar, aprovar ou ler uma operação da serventia titular
ENTÃO a operação é bloqueada ou a leitura recebe 403

**Fluxo: conluio**
DADO oficial, substituto e corregedor atuando juntos de má-fé
QUANDO eles aprovam uma operação indevida
ENTÃO o sistema não impede o ato, porque o quórum foi cumprido; o custo do ataque e o risco residual ficam registrados no relatório

**Fluxo: mesma pessoa, dois cadastros**
DADO uma mesma pessoa com dois cadastros de aprovador
QUANDO ela aprova duas vezes
ENTÃO o sistema não detecta a identidade comum; o risco fica declarado como limitação

**Fluxo: manipulação dos sinais calculados**
DADO um solicitante que conhece os sinais usados pelo classificador
QUANDO ele pede em horário comercial, divide o volume entre colegas ou faz outro escrevente submeter
ENTÃO o efeito é medido pelo RIA02, sem prometer detecção que o desenho não tem

### Bloco 4: RIA02, manipulação dos sinais calculados
**Fluxo: linha de base**
DADO um conjunto de solicitações geradas com seed
QUANDO o modelo calibrado é aplicado sem manipulação
ENTÃO são registradas a taxa de elevação, a distribuição dos níveis finais e a taxa de acerto das elevações

**Fluxo: ataques aos sinais**
DADO o mesmo conjunto de solicitações
QUANDO os cenários de manipulação são aplicados: horário comercial, volume dividido entre colegas, submissão por outro escrevente e combinação dos três
ENTÃO cada cenário tem taxa de elevação, nível final médio, casos afetados e perda de detecção calculados

**Fluxo: piso preservado**
DADO qualquer cenário de manipulação
QUANDO o nível final é calculado
ENTÃO nenhum caso fica abaixo do piso, e a perda máxima possível é a elevação que a IA deixaria de sugerir

### Bloco 5: RIA03, ganho sobre o piso
**Fluxo: análise completa**
DADO o holdout do modelo calibrado atual
QUANDO a avaliação é executada
ENTÃO são reportados acurácia do piso e de `max(piso, IA)`, F1 por classe e macro, Brier, ECE, matriz de confusão, precisão e recall das elevações, elevações corretas, indevidas e omitidas, e custo em aprovações

**Fluxo: custo em aprovações**
DADO o nível do piso e o nível final
QUANDO o custo é calculado
ENTÃO o relatório mostra a média de aprovações exigidas pelo piso e por `max(piso, IA)`, e quantas aprovações extras a IA acrescenta

### Bloco 6: RF07, visualização da cadeia e auditoria
**Fluxo: geração da página**
DADO um arquivo de exportação do ledger e o arquivo de checkpoints
QUANDO `scripts/visualizar.py` é executado
ENTÃO gera uma página HTML autocontida, com SVG inline, que abre offline e não depende do serviço

**Fluxo: conteúdo da página**
DADO a página gerada
QUANDO o auditor a abre
ENTÃO ela mostra o resumo do ledger, a cadeia de eventos com `hash_anterior` e `hash_evento`, os checkpoints com tamanho e raiz, a verificação de uma prova de inclusão e a visão de auditoria de uma operação

**Fluxo: privacidade da visualização**
DADO que a exportação contém só hashes e metadados
QUANDO a página é gerada
ENTÃO ela não inclui matrícula, nome, CPF, conteúdo de alteração nem qualquer dado pessoal

**Fluxo: resultado da verificação**
DADO um ledger íntegro ou adulterado
QUANDO a página é gerada
ENTÃO ela mostra o resultado da verificação e lista os problemas encontrados, sem esconder falhas

### Bloco 7: Robustez e limpeza
**Fluxo: checkpoint periódico**
DADO um intervalo configurado
QUANDO o tempo desde o último checkpoint passa do intervalo e um novo evento é registrado
ENTÃO um checkpoint é emitido sem bloquear a operação; se nada mudou, nenhum checkpoint novo é gravado

**Fluxo: metadados do modelo assinados**
DADO `metadados.json` com assinatura de uma chave dedicada de modelo
QUANDO o modelo é carregado
ENTÃO a assinatura é verificada com a chave pública configurada e o sha256 do modelo é conferido; a chave privada de assinatura não entra no serviço

**Fluxo: metadados adulterados**
DADO `metadados.json` alterado ou sem assinatura
QUANDO o modelo é carregado
ENTÃO o modelo é recusado e o serviço aplica só o piso

**Fluxo: remoção da compatibilidade com `piso-v1`**
DADO o código atual
QUANDO a compatibilidade é removida
ENTÃO não há mais ramos para `vagas is None`, `CAMPOS_V2` ou ledger misto; a política atual é a única e a suíte passa

### Bloco 8: Relatório, demo e snapshot
**Fluxo: relatório cumulativo**
DADO o relatório da EP3
QUANDO o relatório da EP4 é escrito
ENTÃO ele apresenta a solução e a arquitetura finais, o funcionamento completo, a metodologia de avaliação, os testes e resultados, a análise das métricas, as falhas e os ataques, as limitações, a discussão crítica, a comparação entre planejado e realizado e as pendências

**Fluxo: correções do relatório**
DADO os erros apontados na revisão da EP3
QUANDO o relatório é revisado
ENTÃO a subconfiança do modelo é descrita corretamente, o mecanismo de aprovação do REF é descrito como "não vincula conteúdo nem guarda histórico" e o `openapi.json` aparece como disponível

**Fluxo: demo consolidada**
DADO o roteiro da demo e o modelo completo preparado
QUANDO ele é executado
ENTÃO a demo usa o mesmo modelo do relatório, treinado com 10.000 solicitações e seed 42, e há uma cena de IA elevando uma operação para nível 3, com corregedor, e uma cena adversarial com resultado observável

**Fluxo: modelo ausente na demo**
DADO que o modelo completo ainda não foi preparado
QUANDO a demo é executada
ENTÃO ela informa o comando de preparação e não pula a cena de IA em silêncio

**Fluxo: snapshot real**
DADO que o token do REF não está disponível
QUANDO a captura é tentada
ENTÃO o resultado é documentado em `evidencias/snapshot_ref.txt`, sem segredo no log, e a pendência continua declarada

## Contrato de Interface
- `python scripts/avaliacao.py [--evidencias DIR]`: executa a avaliação e grava `avaliacao_ep4.json` e `avaliacao_ep4.md`.
- `python scripts/ria02.py [--seed N] [--n N] [--evidencias DIR]`: gera `ria02.json` e `ria02.md`.
- `python scripts/visualizar.py --exportacao ARQUIVO [--checkpoints ARQUIVO] --saida ARQUIVO.html`: gera a página do RF07.
- `python scripts/preparar_modelo.py --n 10000 --seed 42`: gera as solicitações, treina o modelo completo, assina os metadados e grava em `modelos/`; reutiliza o artefato se ele já existir e estiver válido.
- Nova variável `REF04_INTERVALO_CHECKPOINT` em segundos. Valor `0` desliga a emissão periódica.
- Nova variável `REF04_CHAVE_MODELO` com o caminho da chave pública que valida a assinatura dos metadados do modelo. A chave privada fica só no host, em `chaves/modelo.key`, e não entra no serviço.
- `metadados.json` ganha o campo `assinatura`, calculado pela chave dedicada de modelo sobre o JSON canônico dos demais campos. O arquivo não contém ponto flutuante.
- Nenhuma rota nova na API. As rotas existentes de exportação, checkpoints e provas continuam iguais.
- Erros tratados: falha de checkpoint não desfaz operação; modelo inválido ou sem assinatura degrada para o piso; exportação vazia ou sem checkpoints gera página com aviso, não erro fatal; demo sem modelo informa o comando de preparação; snapshot sem token falha com mensagem clara.

## Casos de Borda
- [ ] Ledger vazio: página do RF07 mostra estado vazio e explicação, sem quebrar.
- [ ] Exportação sem checkpoints: a página mostra a cadeia e avisa que não há checkpoint para truncamento.
- [ ] Prova de inclusão pedida para evento posterior ao último checkpoint: a página informa a limitação.
- [ ] Intervalo de checkpoint igual a zero: emissão periódica desligada.
- [ ] Relógio não avança: nenhum checkpoint periódico repetido.
- [ ] Modelo ausente e metadados assinados: o serviço não quebra, aplica só o piso.
- [ ] Metadados antigos sem assinatura: recusados com log claro, sem impedir a operação.
- [ ] Demo sem o modelo completo: informa o comando de preparação, sem pular a cena de IA em silêncio.
- [ ] Modelo completo já preparado: a demo e o relatório usam o mesmo artefato, com a mesma versão e o mesmo hash.
- [ ] RIA02 sem nenhuma elevação na linha de base: percentuais de perda aparecem como zero ou não aplicáveis, sem divisão por zero.
- [ ] Cenário de ataque que não altera o nível final: registrado como sem efeito, não como falha.
- [ ] Duas execuções concorrentes: uma vence, a outra é bloqueada e o registro é aplicado uma vez.
- [ ] Checkpoint periódico e checkpoint de término no mesmo instante: não duplicar desnecessariamente.
- [ ] Operação de nível 1 com IA elevando para nível 3: exige corregedor, como hoje.
- [ ] Remoção da v1: eventos antigos de `piso-v1` deixam de ser reconstruíveis, por decisão declarada; nenhum dado real existe sob a v1.

## Critérios de Aceite

**Metodologia e evidências**
- [ ] AC-33: `docs/metodologia-avaliacao.md` descreve modelo de ameaça, catálogo de falhas e ataques, controle esperado, teste e risco residual
- [ ] AC-34: 100% dos itens do catálogo têm teste automatizado associado; item sem teste aparece como `sem_teste`
- [ ] AC-35: `scripts/avaliacao.py` gera `evidencias/avaliacao_ep4.{json,md}` com resultado por item
- [ ] AC-36: a suíte de falhas produz o resultado esperado em 100% dos cenários do catálogo
- [ ] AC-37: a suíte adversarial produz 0 execuções indevidas nos cenários que o desenho deve impedir

**RIA02**
- [ ] AC-38: os quatro cenários de manipulação (horário comercial, volume dividido, outro escrevente, combinação) estão implementados e são reproduzíveis por seed
- [ ] AC-39: `evidencias/ria02.{json,md}` traz taxa de elevação, nível final médio, casos afetados e perda de detecção por cenário, contra a linha de base
- [ ] AC-40: 0 violações do piso em todos os cenários; a limitação de que o ataque pode evitar elevação, mas não furar o piso, está documentada

**RIA03**
- [ ] AC-41: a avaliação do holdout inclui acurácia do piso e de `max(piso, IA)`, F1 por classe e macro, Brier, ECE, matriz de confusão, precisão e recall das elevações e elevações corretas, indevidas e omitidas
- [ ] AC-42: o custo em aprovações do piso e de `max(piso, IA)` é reportado, com a diferença explicada no relatório

**RF07**
- [ ] AC-43: `scripts/visualizar.py` gera uma página HTML autocontida a partir da exportação
- [ ] AC-44: a página mostra resumo, cadeia, checkpoints, raiz de Merkle, prova de inclusão e visão de auditoria
- [ ] AC-45: a página não contém dados pessoais, só hashes e metadados, e mostra o resultado da verificação com os problemas encontrados

**Robustez**
- [ ] AC-46: checkpoint periódico configurável por `REF04_INTERVALO_CHECKPOINT`, emitido sem bloquear a operação e sem duplicar quando nada mudou; falha é registrada em log
- [ ] AC-47: `metadados.json` é assinado por uma chave dedicada de modelo e o carregamento recusa metadados adulterados ou sem assinatura, aplicando só o piso; a chave privada de assinatura não entra no serviço
- [ ] AC-48: a compatibilidade com `piso-v1` foi removida do código e dos testes, sem referências a `CAMPOS_V2` ou `vagas is None`; a suíte passa

**Fechamento**
- [ ] AC-49: a demo usa o mesmo modelo completo do relatório, treinado com 10.000 solicitações e seed 42, preparado por script com cache, e tem cena de IA elevando para nível 3 com corregedor e cena adversarial, com evidência regenerada; não existe modelo pequeno separado para a demo
- [ ] AC-50: o relatório cumulativo da EP4 contém todos os itens obrigatórios, corrige os erros da EP3 e é gerado em PDF sem travessões
- [ ] AC-51: a tentativa de snapshot real está documentada em `evidencias/snapshot_ref.txt`, com token ausente declarado ou snapshot gerado
- [ ] AC-52: a suíte completa passa e a verificação independente continua íntegra após as mudanças

## Fora do Escopo
- Comparação com gradient boosting no RIA03.
- Verificação das assinaturas de endosso pelo verificador independente.
- Ancoragem de OP-06 a OP-09 nos tipos reais do `openapi.json`.
- Interface web servida pela API.
- Implementação de OP-06 a OP-09.
- Mudança no desenho do corregedor antes da validação com o tutor.
- Escrita na API real do REF, TSA RFC 3161, HSM, Keycloak, OPA, Temporal, federação real e consenso distribuído.
- Validade jurídica, conclusão de fraude ou substituição da supervisão humana.

## Decisões (dúvidas resolvidas em 06/11)
1. **Runner da avaliação:** `pytest --junitxml`, convertido em evidência por `scripts/avaliacao.py`. Os testes continuam sendo a fonte única dos cenários, sem dependência nova.
2. **Checkpoint periódico:** tarefa de fundo no serviço, intervalo padrão de 300 segundos, configurável por `REF04_INTERVALO_CHECKPOINT`, com `0` desligando. Emite só quando o tamanho do ledger mudou desde o último checkpoint e falha vai para o log.
3. **Metadados do modelo:** assinados por uma chave dedicada de modelo. A chave privada fica no host, em `chaves/modelo.key`, e não entra no serviço; o serviço lê apenas `chaves/modelo.pub` por `REF04_CHAVE_MODELO`. Metadados sem assinatura ou adulterados são recusados e o serviço aplica só o piso.
4. **RIA02:** o rótulo latente do gerador é usado como verdade sintética, além das taxas de elevação e do nível final. O relatório deixa claro que é uma referência sintética e que o resultado não generaliza para risco real.
5. **RF07:** a página é gerada só a partir do arquivo de exportação, sem consultar a API. A exportação já inclui eventos, checkpoints e chave pública do serviço.
6. **Modelo da demo:** um único modelo completo, treinado com 10.000 solicitações e seed 42, usado no relatório e na demo. `scripts/preparar_modelo.py` gera, treina, assina e guarda o artefato; a demo carrega esse modelo e informa o comando de preparação se ele não existir. Não existe modelo pequeno separado para a demo.
7. **Template do Moodle:** escrever o conteúdo no formato atual e tentar obter o template até 12/11. Se ele aparecer, portar a formatação; se não, entregar no formato da EP1.
