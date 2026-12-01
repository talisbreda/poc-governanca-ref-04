# 0. Contexto: o REF, o problema e a lacuna

## 0.1 O registro civil

O registro civil das pessoas naturais é feito pelas **serventias** (cartórios de registro civil). Cada serventia é uma delegação do poder público, com uma hierarquia interna:

- o **oficial** é o titular da delegação;
- os **substitutos** respondem no lugar do oficial; são escolhidos e designados por ele (Lei 8.935/94, art. 20);
- os **escreventes** praticam os atos sob responsabilidade do oficial.

As **Corregedorias** dos tribunais de justiça fiscalizam as serventias.

Os atos se dividem em três famílias:

| Família | O que é | Exemplos |
|---|---|---|
| Registro | o assento que constitui o fato; cada um tem uma **matrícula** de 32 dígitos | nascimento, casamento, óbito, natimorto |
| Averbação | lançamento à margem do assento que **altera** o que ele diz; o original não é apagado | divórcio, reconhecimento de paternidade, retificação, cancelamento |
| Anotação | remissão a um ato posterior que alcança o assento, sem alterá-lo | o casamento anotado à margem do nascimento |

A **retificação** de um assento pode ser judicial (Lei 6.015/73, art. 109) ou administrativa, feita pelo próprio oficial quando se trata de erro que não exige investigação (art. 110, com a redação da Lei 13.484/2017). Ou seja: hoje, uma única pessoa pode alterar um assento.

A matrícula tem estrutura previsível: código da serventia (6 dígitos), acervo (2), serviço (2), ano (4), tipo de livro (1), livro (5), folha (3), termo (7) e dígito verificador (2). Isso importa para a privacidade do ledger (documento 6, seção 6.4).

## 0.2 O que é o REF

O Registro Eletrônico Federado (REF) é descrito, na sua especificação OpenAPI, como o "Núcleo Autoritativo da Rede Federada": a API central de uma rede federada de registro civil, responsável pela custódia dos atos e pela integridade nacional.

| Elemento | Como funciona |
|---|---|
| Nós de borda | as serventias, autenticadas por JWT com `tenant_id` |
| Isolamento | Row Level Security por tenant: cada serventia vê completos só os próprios atos |
| Identidade da pessoa | CPN, identificador nacional atribuído no nascimento, com dígito verificador |
| Integridade | `hash_integridade` por ato, cadeia de custódia por SHA-256, assinatura de atos por One-Time Code |
| Vocabulário | espécies de ato iguais para todas as serventias |
| Atores declarados | serventias, entidades fiscalizadoras, terceiros e cidadãos |

### Processos do REF

| Processo | Rotas | O que faz |
|---|---|---|
| Lavratura | `POST /nascimentos`, `/casamentos`, `/obitos`, `/natimortos` | constitui o ato; o nascimento cria a pessoa e o CPN |
| Comunicação e aceite entre serventias | `GET /comunicacoes`, `POST /atos/{id_ato}/aprovacao` e `/recusa` | quando um ato envolve pessoa do acervo de outra serventia, ele fica pendente até o aceite dela |
| Anotações | `GET /atos/{id}/antecessores`, `POST /anotacoes` | a serventia que guarda o ato antecessor faz a remissão |
| Vinculação do acervo em papel | `/vinculacoes` | traz ao REF um assento que só existe no livro físico |
| Averbações | `POST /atos/{matricula}/averbacoes` | **retificação estruturada** (com `alteracoes: [{campo, valor_novo}]`, exclusiva da serventia dona do ato) ou **averbação textual** (admitida sobre ato de outra serventia, como o divórcio) |
| Consultas | `/atos`, `/atos/{matricula}`, `/atos/{matricula}/trilha`, `/pessoas/...` | ato, trilha registral, história civil, genitores, descendentes |
| Conflitos | `GET /pessoas/{id}/conflitos` | relê a história da pessoa e aponta atos que ela não admitiria; só aponta, não anula |

Os tipos de averbação previstos incluem `retificacao`, `cancelamento`, `divorcio`, `separacao_judicial`, `reconhecimento_paternidade`, `adocao`, `morte_presumida`, `ausencia` e `nulidade_anulacao_casamento`, entre outros.

## 0.3 O problema

**O REF autentica a serventia, não a pessoa.** O token carrega o `tenant_id`: para o REF, quem pratica um ato é "a serventia X". Ele não distingue o oficial de um escrevente e não exige uma segunda pessoa.

Daí decorrem dois riscos para operações de alto impacto (retificação, cancelamento, averbação sensível):

1. **Credencial única.** O comprometimento de um token, ou a ação de um insider, basta para alterar ou cancelar um assento.
2. **TOCTOU.** Mesmo que houvesse uma aprovação, o conteúdo poderia mudar entre a aprovação e a execução (*time-of-check to time-of-use*) sem que ninguém percebesse.

Há ainda um efeito de auditoria: as evidências de quem aprovou o quê, sob qual regra e quando, ficam dispersas ou não existem.

### O que a especificação do REF mostra

- A retificação estruturada exige só o token da serventia, sem quórum.
- O único mecanismo de aprovação que o REF tem é o **aceite entre serventias** (`POST /atos/{id_ato}/aprovacao`). Ele não tem corpo: vincula-se ao identificador do ato, não a um conteúdo. E o registro dessa decisão (`AprovacaoSchema`) guarda só a posição atual: mudar de ideia reescreve a linha, sem histórico. Ele também não se aplica a retificações: é outro processo.
- A especificação promete um "feed de auditoria para verificação independente", mas nenhuma rota corresponde a ele.
- Pela descrição da rota de averbações, a forma textual é admitida sobre ato de outra serventia, e `cancelamento` é um dos tipos. Se o servidor não restringir esse tipo, uma serventia poderia cancelar o ato de outra. É uma leitura da especificação, não testada.

## 0.4 A lacuna que a REF-04 preenche

O gateway REF-04 fica **na frente das escritas sensíveis, dentro da serventia**, e acrescenta o que o REF não tem:

| O REF tem | A REF-04 acrescenta |
|---|---|
| identidade da serventia | identidade individual: oficial, substituto, escrevente, registrador externo |
| qualquer portador do token escreve | quórum proporcional à criticidade, com papéis distintos |
| aceite sem conteúdo e sem histórico | aprovação assinada sobre o hash do conteúdo exato e do estado do ato |
| integridade dos **atos** | evidência verificável do **processo de decisão**: quem pediu, quem aprovou qual versão, o que foi bloqueado |

O token da serventia continua sendo o único que escreve no REF, e o REF não precisa mudar nada. O ledger do REF guarda o que mudou no assento; o ledger da REF-04 prova que a mudança foi autorizada como devia.

### Quanto rigor cada operação recebe

A REF-04 não trata todas as alterações do mesmo jeito. Cada operação é classificada em um de **três níveis de criticidade**, considerando três perguntas: quanto ela afeta direitos da pessoa (identidade, filiação, a própria existência do registro), quão difícil é desfazê-la e se, no mundo real, o oficial pode praticá-la sozinho ou se o efeito se aproxima de uma decisão judicial. O nível define quem precisa aprovar:

| Nível | Quando se aplica | Quem precisa aprovar |
|---|---|---|
| 1 | correção de um dado que não identifica a pessoa (naturalidade, hora ou tipo de parto) | o oficial **ou** um substituto da serventia dona do ato |
| 2 | mudança na identidade civil (nome, sexo, data de nascimento, CPF) | o oficial **e** um substituto da serventia dona do ato |
| 3 | mudança de filiação, cancelamento do ato e cadastro de um novo aprovador | o oficial, um substituto **e** um registrador externo |

Em regra, quem pede não aprova o próprio pedido. A exceção existe porque a maioria das serventias tem só um oficial e um substituto: quando um deles pede uma operação de nível 2 ou 3 e ninguém mais na serventia tem o seu papel, ele ocupa a vaga do próprio papel com uma aprovação assinada, e as demais vagas continuam exigindo outras pessoas. No nível 1 não há exceção, e em nenhum nível uma pessoa sozinha executa uma operação. Uma alteração que mexe em dados de níveis diferentes recebe o maior deles. Além dessas regras fixas, um classificador de risco pode **elevar** o nível quando o contexto do pedido é suspeito (horário atípico, muitos pedidos seguidos, histórico de conflitos da pessoa), mas nunca reduzi-lo. A classificação detalhada está no documento 3.

### Onde cada processo do REF se encaixa

| Processo do REF | O que a REF-04 faz | Nível | Situação |
|---|---|---|---|
| Retificação de dado que não identifica a pessoa | exige aprovação antes de aplicar | 1 | implementado |
| Retificação de dado de identidade | exige aprovação antes de aplicar | 2 | implementado |
| Retificação de filiação (dados de genitor) | exige aprovação antes de aplicar | 3 | implementado |
| Cancelamento de ato | exige aprovação antes de aplicar | 3 | implementado |
| Averbação de reconhecimento de paternidade ou maternidade | classificada, mesmo mecanismo | 3 | previsto, não implementado |
| Averbação de alteração de prenome e gênero | classificada, mesmo mecanismo | 2 | previsto, não implementado |
| Averbação de divórcio ou separação | classificada, mesmo mecanismo | 2 | previsto, não implementado |
| Liberação de certidão de inteiro teor com dados restritos (adoção, alteração de gênero) | classificada, mesmo mecanismo | 2 | previsto, não implementado |
| Cadastro de um novo aprovador (não existe no REF; é interno ao gateway) | exige o endosso assinado de aprovadores já existentes | 3 | implementado |
| Leitura de atos e de conflitos | fonte de dados: carrega os atos no registro local e alimenta o classificador de risco | | implementado (só leitura) |
| Aceite entre serventias, lavratura, anotação, vinculação | fora do escopo | | |

## 0.5 O registrador externo como controle proposto

No nível 3 (filiação, cancelamento e cadastro de aprovador), a PoC exige, além do oficial e do substituto da serventia, um **registrador externo**: o oficial registrador de outra serventia, fora da hierarquia da serventia titular. A justificativa:

1. **Oficial e substituto não são independentes.** O substituto é designado pelo próprio oficial. Exigir os dois segura um insider sozinho, mas não um conluio interno.
2. **Quem responde é um registrador.** "Registrador" é o oficial titular de uma serventia (Lei 8.935/94). Um registrador de fora conhece o ato e o procedimento, responde pela própria delegação e não está subordinado ao oficial que aprova o pedido. Essa escolha veio do retorno da apresentação, em que se observou que o responsável numa instância acima da serventia é sempre um registrador, e não um juiz que aprovaria cada retificação.
3. **Não exige mudança no REF.** O registrador externo só autoriza no gateway; a escrita continua exclusiva da serventia titular.
4. **É uma escolha declarada.** Pelo art. 110 da Lei 6.015/73, o oficial retifica sozinho. O registrador externo é um controle **mais forte que o mínimo legal**, aplicado só ao nível mais crítico, e não uma afirmação sobre o que a lei exige.

A independência cresce com a criticidade: no nível 2, papéis distintos dentro da serventia; no nível 3, um aprovador fora dela.

## 0.6 Escopo da PoC

- A API do REF é usada **só para leitura**; as operações são aplicadas num registro local (documento 8).
- A federação é simulada: as serventias e os registradores externos são atributos e chaves dentro de um único serviço.
- A PoC não determina validade jurídica, não conclui fraude e não acusa automaticamente; a supervisão humana é obrigatória.
- Ficam fora: escrita no REF real, provedor de identidade completo, HSM, carimbo de tempo externo (RFC 3161), consenso distribuído.
