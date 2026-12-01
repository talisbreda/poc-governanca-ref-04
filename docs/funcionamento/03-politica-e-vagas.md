# 3. Política: catálogo, níveis e vagas

A política (`src/ref04/politica.py`) responde a duas perguntas sobre cada solicitação:

1. **Quão crítica ela é?** Um código do catálogo (OP-01 a OP-05) e um nível do piso (1, 2 ou 3).
2. **Quem precisa aprovar?** Uma lista de **vagas**, cada uma com os papéis aceitos e se o aprovador precisa ser da serventia dona do ato.

A versão da política (`VERSAO = "piso-v3"`) vai para o ledger e para cada envelope assinado.

## 3.1 O catálogo

O catálogo completo, com os critérios (impacto sobre direitos, reversibilidade, competência), está em `docs/operacoes-criticas.md`. No código ele é o dicionário `CATALOGO`:

| Código | Operação | Nível | Implementada |
|---|---|---|---|
| OP-01 | retificação de atributo não identificador | 1 | sim |
| OP-02 | retificação de atributo de identidade | 2 | sim |
| OP-03 | retificação de filiação | 3 | sim |
| OP-04 | cancelamento de ato (exclusão lógica) | 3 | sim |
| OP-05 | cadastro de aprovador | 3 | sim |
| OP-06 | averbação de reconhecimento de paternidade ou maternidade | 3 | só no catálogo |
| OP-07 | averbação de alteração de prenome e gênero | 2 | só no catálogo |
| OP-08 | averbação de divórcio ou separação | 2 | só no catálogo |
| OP-09 | liberação de certidão de inteiro teor com dados restritos | 2 | só no catálogo |

## 3.2 Classificação (`classificar`)

Entrada: o conteúdo da solicitação. Saída: `{versao_politica, codigo_operacao, nivel_piso, regras_acionadas}`.

**Cancelamento** é sempre OP-04, nível 3.

**Retificação**: cada campo alterado é classificado por `codigo_do_campo(campo)`, olhando o **atributo exato** (o último segmento do caminho) e o papel do participante:

| Regra | Exemplos de caminho | Código |
|---|---|---|
| participante `genitor` (`genitor[<id>].<attr>` ou `genitor.<attr>`) ou atributo `filiacao` | `genitor[b100...02].nome` | OP-03 |
| atributo em `{nome, nome_apos_casamento, sexo, data_nascimento, cpf}` | `registrado.nome`, `nubente[<id>].nome_apos_casamento` | OP-02 |
| qualquer outro | `registrado.naturalidade`, `dados_nascimento.hora_nascimento`, `dados_nascimento.tipo_parto` | OP-01 |

A regra de filiação vem primeiro: `genitor[...].nome` é OP-03, não OP-02, embora o atributo seja `nome`.

**Por que atributo exato.** Numa versão anterior do protótipo, a classificação era por substring, e `nome_hospital` caía como identidade por conter "nome". Agora só o último segmento conta, comparado com a lista inteira.

**Campos mistos.** Os campos são agrupados por código e o resultado é o código de **maior** nível (empate resolvido pela ordem do código). Todas as regras acionadas entram na justificativa. Exemplo: alterar `registrado.naturalidade` e `registrado.nome` resulta em OP-02, nível 2, com duas regras:

```
OP-02: retificação de atributo de identidade (registrado.nome) exige nível 2
OP-01: retificação de atributo não identificador (registrado.naturalidade) exige nível 1
```

O piso usa **só atributos verificados**: tipo de operação e caminhos dos campos. Finalidade e justificativa, que o solicitante escreve, não entram.

## 3.3 Nível final

O nível do piso pode ser elevado pela IA (documento 7):

```
nivel_final = max(nivel_piso, sugestao_da_ia)     # com modelo válido
nivel_final = nivel_piso                           # sem modelo
```

Quando a IA eleva, uma linha é acrescentada às regras acionadas, por exemplo: `IA f625f69cf2ea319c: risco eleva para nível 3 (principais fatores: conflitos, fora_expediente, log_volume_24h)`. As vagas seguem o **nível final**.

## 3.4 Vagas (`vagas_do_nivel`)

Uma vaga é `{papeis: [...], titular: bool}`. `titular: true` quer dizer que o aprovador precisa ser da **serventia dona do ato** (`serventia_titular`).

| Nível | Vagas | Quórum | Que independência dá |
|---|---|---|---|
| 1 | `[{papeis: [oficial, substituto], titular: true}]` | 1 | solicitante e aprovador distintos |
| 2 | `[{papeis: [oficial], titular: true}, {papeis: [substituto], titular: true}]` | 2 | dois papéis distintos dentro da serventia |
| 3 | as duas do nível 2 + `{papeis: [registrador_externo], titular: false}` | 3 | um aprovador fora da hierarquia da serventia |

Quem pede não ocupa vaga, com uma exceção: quando ninguém mais na serventia pode ocupar a vaga do papel do solicitante (seção 3.8).

`quorum_exigido = len(vagas)` e `papeis_permitidos` é a união dos papéis das vagas. Os dois são gravados em `operacao_criada`, junto com as próprias vagas: a composição exigida fica fixada no ledger no momento da criação.

**Por que vagas, e não contagem.** Com contagem simples, como numa versão anterior do protótipo, "duas aprovações quaisquer" podia ser satisfeito por dois substitutos, ou por um oficial e um aprovador de outra serventia. As vagas exigem a **composição**, não só a quantidade.

## 3.5 Preencher uma vaga (`preencher_vaga`)

Função pura, usada tanto na decisão sobre operações quanto no cadastro de aprovadores:

```python
preencher_vaga(vagas, ocupadas, papel, serventia, serventia_titular) -> índice da vaga
```

Algoritmo:
1. vagas cujo `papeis` contém o papel do aprovador; nenhuma → `papel_inadequado`;
2. dessas, as que aceitam a serventia dele (vaga não titular, ou serventia igual à titular); nenhuma → `serventia_nao_titular`;
3. dessas, as ainda livres; nenhuma → `papel_ja_representado`;
4. devolve a primeira livre.

Exemplos para um ato da serventia S:

| Nível | Quem aprova | Resultado |
|---|---|---|
| 1 | substituto de S | ocupa a vaga 0; quórum atingido |
| 1 | oficial de outra serventia | `serventia_nao_titular` |
| 1 | registrador externo | `papel_inadequado` (o registrador externo não aprova nos níveis 1 e 2) |
| 2 | oficial de S, depois outro substituto de S | vagas 0 e 1; quórum atingido |
| 2 | substituto de S, depois outro substituto de S | o segundo recebe `papel_ja_representado` |
| 3 | oficial de S, substituto de S | vagas 0 e 1 ocupadas; falta a 2 (registrador externo) |
| 3 | registrador externo | vaga 2 (não titular: a serventia dele não importa) |

O índice da vaga ocupada é gravado no evento `aprovacao_registrada` (`vaga`) e reconferido na execução (`_cabe_na_vaga`).

## 3.6 Quórum atingido e vagas pendentes

Em `operacao.py`:
- `vagas_ocupadas()` é o conjunto de índices das aprovações que valem para o conteúdo atual;
- `quorum_atingido()` é verdadeiro quando **todas** as vagas estão ocupadas;
- `vagas_pendentes()` lista os papéis que faltam, como `["oficial", "substituto", "registrador_externo"]`, ou `["oficial ou substituto"]` no nível 1. A vaga reservada pela exceção aparece como `oficial (o solicitante, por exceção)` (seção 3.8).

Na execução, se a operação está `em_aprovacao` e a única vaga pendente é a do registrador externo, o motivo do bloqueio é o explícito `registrador_externo_exigido`. Se faltar mais de uma vaga, o motivo é o genérico `estado_invalido:em_aprovacao`.

## 3.7 A classificação é fixada na criação

Código, nível e vagas são calculados **uma vez**, na criação, e gravados em `operacao_criada`. Para que continuem descrevendo o que será executado, a alteração de conteúdo só pode mudar **valores**: o tipo de operação e o conjunto de campos são imutáveis (`tipo_de_operacao_imutavel` e `alteracao_muda_campos`, documento 4, seção 4.3).

Tudo o que a política e a IA decidiram deriva do tipo e dos campos: o código OP-xx, o nível do piso, a justificativa do quórum (que cita os campos) e os atributos `n_campos`, `tem_identidade` e `tem_filiacao` do vetor da IA. Com os campos fixos, nada disso pode ficar desatualizado.

Histórico: até 07/11/2026, a alteração aceitava trocar os campos sem reclassificar. Uma OP-01 alterada para mudar `registrado.nome` era executada com uma única aprovação, furando o piso do catálogo. O caso é coberto por testes adversariais e pelo catálogo de avaliação.

## 3.8 Exceção: vaga sem outro ocupante

**O problema.** Nos níveis 2 e 3, as vagas exigem o oficial e um substituto da serventia dona do ato, e quem pede não pode aprovar. A maioria das serventias tem só duas pessoas que aprovam: o oficial e um substituto. Quando uma delas pede uma operação de nível 2 ou 3, a vaga do próprio papel fica sem ninguém que possa ocupá-la, e a operação nunca chegaria ao quórum. O mesmo acontece com o oficial em qualquer serventia, porque cada serventia tem um único oficial.

**A regra.** Nesse caso, o próprio solicitante ocupa a vaga do seu papel, com uma aprovação assinada como a de qualquer aprovador. As outras vagas continuam exigindo outras pessoas. A exceção se aplica quando todas as condições abaixo valem na criação da operação:

1. o nível final é 2 ou 3;
2. o papel do solicitante é oficial ou substituto;
3. o solicitante está cadastrado como aprovador ativo, com esse papel, na serventia dona do ato;
4. não há nenhum outro aprovador ativo com esse papel nessa serventia.

A decisão é da função pura `excecao_do_solicitante(vagas, papel, solicitante_habilitado, outros_do_papel)`. O serviço só fornece os fatos, consultando a tabela `aprovadores`. A função procura uma vaga titular que aceite **apenas** o papel do solicitante. No nível 1, a única vaga aceita dois papéis, então a exceção nunca se aplica: a autoaprovação no nível 1 executaria a operação com uma pessoa só.

**Exemplos** (serventia S com a oficial Ana e o substituto Bruno; Rui é registrador externo):

| Quem pede | Operação | Exceção | Quem precisa aprovar |
|---|---|---|---|
| Ana | retificação do nome (nível 2) | vaga de oficial | Ana e Bruno |
| Bruno | retificação de filiação (nível 3) | vaga de substituto | Bruno, Ana e Rui |
| Ana | retificação de naturalidade (nível 1) | não | Bruno |
| escrevente de S | qualquer uma | não (nenhuma vaga aceita escrevente) | as vagas normais |
| Bruno, numa serventia com outro substituto ativo | nível 2 | não | Ana e o outro substituto |

**Fixada na criação.** O resultado vai para `operacao_criada` como `excecao`: `{"vaga": 0, "papel": "oficial", "motivo": "vaga_sem_outro_ocupante"}` ou `null`. A justificativa do quórum ganha uma linha:

```
exceção: a vaga de oficial não tem outro ocupante ativo na serventia; o solicitante a ocupa com aprovação assinada
```

Como as vagas, a exceção não é recalculada. Se outro oficial for cadastrado depois, as operações já criadas continuam com a exceção, e só as novas deixam de recebê-la.

**O que continua garantido.** Toda operação precisa da aprovação de ao menos uma pessoa diferente do solicitante, e o solicitante ocupa no máximo uma vaga. O que diminui é a independência: numa serventia de duas pessoas, o nível 2 passa a ter uma única aprovação além da de quem pede. Os riscos estão no documento 10.

A versão da política passou para `piso-v3` com essa regra, porque mudou quem pode ocupar uma vaga.
