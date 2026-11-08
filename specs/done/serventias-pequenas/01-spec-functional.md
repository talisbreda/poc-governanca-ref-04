# Spec Funcional: Exceção de quórum para vaga sem outro ocupante
**Versão:** 1.0
**Status:** done
**Discovery:** specs/done/serventias-pequenas/discovery.md

> O tutor ainda não respondeu. Esta spec adota o critério **por vaga impossível**, decidido em 08/11/2026, e pode mudar quando ele responder.

## Contexto
Nas operações de nível 2 e 3, a política exige o oficial e um substituto da serventia dona do ato (e, no nível 3, também o corregedor). Quem pede nunca pode aprovar. Segundo o tutor, a maioria das serventias tem só oficial e substituto. Nelas, quando um dos dois pede uma operação de nível 2 ou 3, a vaga do próprio papel não tem quem a ocupe, e a operação nunca alcança o quórum. O mesmo vale para qualquer serventia quando quem pede é o oficial, porque cada serventia tem um único oficial.

A exceção resolve isso sem reduzir a exigência de pessoas distintas abaixo de duas. Quando a vaga do papel do solicitante não tem outro ocupante possível, o próprio solicitante pode ocupá-la com uma aprovação assinada. As demais vagas continuam exigindo outras pessoas.

## Usuários e Benefício
- **Oficiais e substitutos**, que pedem e aprovam operações. As operações de nível 2 e 3 deixam de travar quando o solicitante é o único do seu papel na serventia.
- **Corregedor**, que continua sendo a pessoa externa do nível 3.
- **Auditores**, que veem no ledger quando a exceção foi aplicada, por quê e em qual vaga, e conferem isso com o verificador independente.

O ganho é tornar a governança aplicável à realidade da maioria das serventias, sem permitir em nenhum caso que uma pessoa sozinha execute uma operação.

## Regra de elegibilidade
A exceção é decidida **uma única vez, na criação da operação**, e vale até o fim dela. Ela se aplica quando todas as condições abaixo são verdadeiras:

1. o nível final da operação (depois da sugestão da IA, quando houver) é 2 ou 3;
2. o papel do solicitante é oficial ou substituto;
3. o solicitante está cadastrado como aprovador ativo, com o mesmo papel, na serventia dona do ato;
4. não existe **nenhum outro** aprovador ativo com esse papel nessa serventia.

Quando a exceção se aplica, a vaga do papel do solicitante passa a aceitar a aprovação do próprio solicitante, e só ela. As outras vagas não mudam.

No nível 1, a única vaga aceita oficial ou substituto. Por isso a exceção nunca se aplica nesse nível: a autoaprovação no nível 1 executaria a operação com uma pessoa só.

## Comportamento Esperado

**Fluxo 1: oficial pede uma operação de nível 2**
DADO uma serventia com um único oficial (Ana) e um único substituto (Bruno), ambos aprovadores ativos
QUANDO Ana pede a retificação de um atributo de identidade (nível 2)
ENTÃO a operação é criada com a exceção registrada: a vaga de oficial pode ser ocupada pela própria Ana
E a justificativa do quórum explica que a vaga de oficial não tem outro ocupante possível
E a operação é aprovada depois que Ana e Bruno assinam, em qualquer ordem
E a execução é aceita

**Fluxo 2: substituto pede uma operação de nível 3**
DADO a mesma serventia e um corregedor ativo (Rui)
QUANDO Bruno pede a retificação de filiação (nível 3)
ENTÃO a operação é criada com a exceção na vaga de substituto
E ela só fica aprovada com as assinaturas de Bruno, Ana e Rui
E falta corregedor enquanto Rui não assina, como acontece hoje

**Fluxo 3: há outro ocupante possível**
DADO uma serventia com um oficial e dois substitutos (Bruno e Edu)
QUANDO Bruno pede uma operação de nível 2
ENTÃO a exceção não se aplica
E a tentativa de Bruno de aprovar é bloqueada com `solicitante_nao_pode_aprovar`
E a vaga de substituto precisa ser ocupada por Edu, como hoje

**Fluxo 4: nível 1**
DADO qualquer serventia
QUANDO o oficial pede uma operação de nível 1
ENTÃO a exceção não se aplica, e a autoaprovação continua bloqueada com `solicitante_nao_pode_aprovar`

**Fluxo 5: escrevente pede**
DADO uma serventia com escrevente
QUANDO a escrevente pede uma operação de qualquer nível
ENTÃO a exceção não se aplica, porque nenhuma vaga aceita o papel de escrevente

**Fluxo 6: alteração depois da autoaprovação**
DADO uma operação com exceção, já aprovada pelo próprio solicitante
QUANDO o solicitante altera os valores do pedido
ENTÃO a aprovação dele é invalidada junto com as demais, como acontece com qualquer aprovação
E ele precisa assinar de novo o conteúdo atual

**Fluxo 7: composição muda depois da criação**
DADO uma operação criada com a exceção
QUANDO um segundo oficial é cadastrado na serventia antes da execução
ENTÃO a exceção dessa operação continua valendo, porque foi decidida e registrada na criação
E as operações criadas a partir daí não recebem a exceção

**Fluxo 8: auditoria independente**
DADO um ledger exportado
QUANDO o verificador independente é executado
ENTÃO ele aponta como problema qualquer decisão assinada pelo solicitante de uma operação sem a exceção registrada, ou fora da vaga registrada
E aponta como problema qualquer execução cujos aprovadores sejam só o próprio solicitante

## Contrato de Interface
Não há rota nova. Mudam os dados devolvidos e os registrados:

- **`POST /operacoes`** e **`GET /operacoes/{id}`** (visão operacional) passam a incluir:
  - `excecao: objeto | null`: `null` quando a exceção não se aplica; quando se aplica, `{ vaga: int, papel: "oficial" | "substituto", motivo: "vaga_sem_outro_ocupante" }`.
- **Evento `operacao_criada`**: ganha o mesmo campo `excecao`, e `regras_acionadas` ganha uma linha que explica a exceção. A versão da política muda para `piso-v3`.
- **`POST /operacoes/{id}/decisoes`**: o mesmo envelope assinado de hoje. Quando a exceção se aplica, o envelope do solicitante é aceito para a vaga registrada.
- **CLI do aprovador**: sem comando novo. O solicitante usa o mesmo comando de decisão de qualquer aprovador.
- **Verificador independente**: novas mensagens de problema no relatório (fluxo 8).

**Erros tratados:**
- `solicitante_nao_pode_aprovar`: o solicitante tenta decidir numa operação sem a exceção. Comportamento atual mantido.
- `aprovador_repetido`: o solicitante tenta assinar duas vezes. Comportamento atual mantido.
- `vaga_fora_da_excecao`: a decisão do solicitante cairia numa vaga diferente da registrada. Com o catálogo atual isso não acontece, porque cada vaga de nível 2 e 3 aceita um único papel; a checagem protege contra mudanças futuras no catálogo.
- `aprovacao_externa_ausente`: na execução, nenhuma aprovação vigente é de alguém diferente do solicitante. Pela composição das vagas, isso nunca deve acontecer; a checagem existe como defesa adicional.
- Todos os bloqueios são registrados como `tentativa_bloqueada`, como hoje.

## Casos de Borda
- [ ] Solicitante sem chave cadastrada, ou com papel diferente no cadastro: a exceção não se aplica, e a operação fica como hoje.
- [ ] Solicitante desativado depois de aprovar: a aprovação dele não conta na execução, como acontece com qualquer aprovador inativo.
- [ ] Solicitante assina antes ou depois dos demais: a ordem não importa.
- [ ] Solicitante assina uma recusa: a operação é recusada, como acontece com a recusa de qualquer aprovador (é a forma de desistir do próprio pedido).
- [ ] A IA eleva uma operação do nível 1 para o 2: a exceção é avaliada sobre o nível final e pode se aplicar. Numa serventia de 2 pessoas, essa elevação acrescenta a assinatura do solicitante, mas não acrescenta outra pessoa.
- [ ] Oficial pede numa serventia maior (com escrevente e um ou mais substitutos): a exceção se aplica à vaga de oficial, porque só há um oficial.
- [ ] Serventia sem substituto, ou sem oficial: a vaga do papel ausente continua impossível de ocupar (fora do escopo).
- [ ] Cadastro de aprovador: não é afetado. Ele é autorizado por endossos, não por um pedido.

## Critérios de Aceite
- [ ] AC-01: Numa serventia com um oficial e um substituto, uma operação de nível 2 pedida pelo oficial é executada com a aprovação dele e a do substituto.
- [ ] AC-02: Na mesma serventia, uma operação de nível 3 pedida pelo substituto é executada com a aprovação dele, a do oficial e a do corregedor, e fica bloqueada com `corregedor_exigido` enquanto o corregedor não aprova.
- [ ] AC-03: Quando há outro aprovador ativo com o papel do solicitante na serventia, a exceção não é registrada e a decisão do solicitante é bloqueada com `solicitante_nao_pode_aprovar`.
- [ ] AC-04: No nível 1, a exceção nunca é registrada, qualquer que seja a composição da serventia.
- [ ] AC-05: Um pedido feito por escrevente nunca recebe a exceção.
- [ ] AC-06: Com a exceção, o solicitante só ocupa a vaga registrada; ele não ocupa outra vaga, nem duas.
- [ ] AC-07: Nenhuma operação é executada se todas as aprovações vigentes forem do solicitante.
- [ ] AC-08: O evento `operacao_criada` registra `excecao` (objeto ou `null`), uma regra explicativa em `regras_acionadas` quando a exceção se aplica e a versão `piso-v3`.
- [ ] AC-09: Mudanças no cadastro depois da criação (novo aprovador do mesmo papel, ou desativação) não alteram a exceção de uma operação já criada.
- [ ] AC-10: A alteração de conteúdo invalida também a aprovação do solicitante.
- [ ] AC-11: O verificador independente aponta decisão do solicitante sem exceção registrada, decisão do solicitante fora da vaga registrada e execução sem aprovador diferente do solicitante; um ledger produzido pelo serviço continua íntegro.
- [ ] AC-12: A visão operacional mostra a exceção e as vagas pendentes de forma que o aprovador entenda quem ainda falta.
- [ ] AC-13: A suíte existente continua passando, e o catálogo de avaliação e a documentação de funcionamento descrevem a exceção e seu risco.

## Fora do Escopo
- Mudar a composição das vagas do catálogo.
- Mudar o papel do corregedor no nível 3.
- Autoaprovação no nível 1, ou qualquer execução com uma pessoa só.
- Rota governada para desativar aprovadores. O risco de manipular a composição da serventia fica documentado.
- Serventia sem oficial ou sem substituto.
- Cadastro de aprovador (repor o substituto de uma serventia que ficou só com o oficial continua travado).
- Composição real das serventias vinda do REF ou do CNJ.
- Validade jurídica da exceção.
- Operações do catálogo ainda não implementadas.

## Dúvidas em Aberto
1. **Confirmação do tutor.** O critério "por vaga impossível" foi adotado provisoriamente. Se ele preferir "por tamanho" (só serventias de 2 pessoas), muda a regra de elegibilidade, sem mudar o restante do mecanismo.

**Resolvidas em 08/11/2026:**
- **Envelope do pedido:** reaproveita o envelope de decisão existente. O solicitante assina uma aprovação comum, aceita só na vaga da exceção. Não há envelope novo.
- **Recusa do próprio solicitante:** permitida quando a exceção se aplica, como forma de desistência. Sem a exceção, ele continua sem poder decidir.

## Como foi implementado
Implementado em 08/11/2026, seguindo as decisões D1 a D8 da spec técnica, sem desvio de comportamento.

- **Elegibilidade:** a função pura `politica.excecao_do_solicitante` decide sobre as vagas do nível final, e o serviço só consulta a composição do papel na tabela `aprovadores`. A política passou para `piso-v3`.
- **Registro:** o campo `excecao` (objeto ou `null`) é obrigatório em `operacao_criada`. Quando a exceção se aplica, `regras_acionadas` ganha uma linha que a explica. A decisão nunca é recalculada.
- **Decisão e execução:** o solicitante usa o envelope de decisão comum e só é aceito na vaga registrada (`vaga_fora_da_excecao`). A execução exige ao menos uma aprovação de outra pessoa (`aprovacao_externa_ausente`).
- **Verificador:** três checagens novas, testadas com ledgers adulterados e reassinados pela chave do serviço.
- **Apresentação:** a vaga da exceção aparece como "oficial (o solicitante, por exceção)" ou "substituto (o solicitante, por exceção)". O `revisar` da CLI mostra uma linha com a exceção. A cena 7 da demo mostra a oficial ocupando a vaga dela e sendo barrada ao tentar fechar a operação sozinha.

Acréscimos fora do plano original:
- `excecao` entrou na lista de campos exibidos pela página da cadeia (`scripts/visualizar.py`).
- Foram corrigidos documentos que diziam que quem pede nunca aprova: `00-contexto.md`, `operacoes-criticas.md`, `fluxo-do-codigo.md`, os documentos 02 e 05 e o README.
- O catálogo de avaliação ganhou o risco aceito R-03: quem desativa um colega direto no banco antes de pedir ganha a exceção. Mesmo assim, a operação ainda exige outra pessoa.

A regra continua provisória, até o tutor confirmar o critério "por vaga impossível".
