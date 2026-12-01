# Operações críticas: catálogo da política de quórum

Este catálogo define quais operações sobre o registro civil a PoC REF-04 trata como críticas, em que nível e com que exigência de aprovação. Ele é a base da política de quórum ([politica.py](../src/ref04/politica.py)), do quórum 3 e do gerador de solicitações usado no treino do classificador.

## Critérios de classificação

Cada operação é avaliada por três critérios:

| Critério | Pergunta | Peso no nível |
|---|---|---|
| **(a) Impacto sobre direitos** | A operação altera identidade civil, vínculo de filiação, estado civil ou a própria existência do ato? | identidade → nível 2; filiação ou existência do ato → nível 3 |
| **(b) Reversibilidade** | Um erro pode ser desfeito com uma nova retificação simples, ou produz efeitos difíceis de reverter (sucessão, parentesco, extinção do registro)? | efeito difícil de reverter eleva o nível |
| **(c) Competência para o ato** | No mundo real, o oficial pratica o ato sozinho, como na retificação administrativa de erro evidente (Lei 6.015/73, art. 110), ou o efeito é comparável ao de uma decisão judicial? | quanto mais próximo de decisão judicial, maior o nível |

## Níveis e aprovação exigida

A aprovação é organizada em **vagas**. Cada aprovação válida ocupa uma vaga compatível com o papel do aprovador, e o quórum é atingido quando todas as vagas estão ocupadas.

| Nível | Vagas | Quórum | Independência |
|---|---|---|---|
| 1 | 1 oficial **ou** substituto da serventia titular | 1 | separação entre solicitante e aprovador |
| 2 | 1 oficial **e** 1 substituto da serventia titular | 2 | papéis distintos dentro da serventia |
| 3 | 1 oficial e 1 substituto da titular **e** 1 registrador externo | 3 | um aprovador fora da hierarquia da serventia |

A **serventia titular** é a dona do ato (`id_serventia`). Só ela solicita e só ela escreve no ato; o registrador externo apenas autoriza.

## Catálogo

| Código | Operação | Nível | (a) Impacto | (b) Reversibilidade | (c) Competência | Na PoC |
|---|---|---|---|---|---|---|
| **OP-01** | Retificação de atributo não identificador (naturalidade, hora e tipo de parto, demais dados do ato) | 1 | baixo: não altera identidade | nova retificação desfaz | oficial, erro evidente | implementada |
| **OP-02** | Retificação de atributo de identidade (nome, nome após o casamento, sexo, data de nascimento, CPF) | 2 | altera identidade civil | reversível, mas com efeitos em documentos derivados | oficial, com prova documental | implementada |
| **OP-03** | Retificação de filiação (dados de genitor, filiação) | 3 | altera vínculo de parentesco | efeitos de família e sucessão difíceis de reverter | próximo de decisão judicial | implementada |
| **OP-04** | Cancelamento de ato (exclusão lógica) | 3 | extingue a existência jurídica do registro | reversão difícil | próximo de decisão judicial | implementada |
| **OP-05** | Cadastro de aprovador | 3 | define quem aprova as demais operações | um aprovador indevido compromete todos os quóruns seguintes | administração da governança | implementada |
| **OP-06** | Averbação de reconhecimento de paternidade ou maternidade | 3 | cria vínculo de filiação | efeitos de família e sucessão | ato com efeito de filiação | só no catálogo |
| **OP-07** | Averbação de alteração de prenome e gênero | 2 | altera identidade; envolve dado sensível | reversível por nova averbação | oficial, a requerimento | só no catálogo |
| **OP-08** | Averbação de divórcio ou separação | 2 | altera estado civil | reversível só por novo ato | decorre de sentença ou escritura | só no catálogo |
| **OP-09** | Liberação de certidão de inteiro teor com dados restritos (adoção, alteração de gênero) | 2 | expõe dados pessoais protegidos | exposição irreversível | exige justificativa e autorização | só no catálogo |

## Como a política classifica uma solicitação

- **Cancelamento** → OP-04, nível 3.
- **Retificação:** cada campo alterado é classificado pelo **atributo exato** do caminho (último segmento, como `nome` em `registrado.nome`):
  - campo de participante com papel `genitor` (`genitor[<id>].<atributo>`) ou atributo `filiacao` → OP-03, nível 3;
  - atributo em `nome`, `nome_apos_casamento`, `sexo`, `data_nascimento`, `cpf` → OP-02, nível 2;
  - qualquer outro → OP-01, nível 1.
- Uma retificação com campos de níveis diferentes recebe o **maior** nível, e todas as regras acionadas entram na justificativa.
- **Cadastro de aprovador** → OP-05, nível 3: vagas de oficial e substituto da serventia do novo aprovador, mais registrador externo. Registradores externos e novas serventias entram só pelo bootstrap da implantação.
- **Exceção de quórum:** quem pede não ocupa vaga, salvo quando a vaga do seu papel não tem outro ocupante possível na serventia (nível 2 ou 3, solicitante oficial ou substituto, ninguém mais ativo com esse papel). Nesse caso ele ocupa essa vaga com aprovação assinada e as demais continuam exigindo outras pessoas. A decisão é gravada na criação da operação (detalhes em `docs/funcionamento/03-politica-e-vagas.md`, seção 3.8).
- O classificador de risco pode **elevar** o nível (quórum final = máximo entre piso e sugestão), nunca reduzir. A composição de vagas segue o nível final.

## Ressalvas

- **O quórum 3 com registrador externo é um controle proposto pela PoC**, não uma exigência atual do REF nem da lei. A retificação administrativa do art. 110 da Lei 6.015/73 é feita pelo próprio oficial, sem autorização judicial nem do Ministério Público (redação dada pela Lei 13.484/2017; conferir o texto vigente). O co-aprovador externo é um controle **mais forte que o mínimo legal**, aplicado só ao nível mais crítico. Ele não exige mudança no REF: a escrita no ato continua exclusiva da serventia titular, e o registrador externo apenas autoriza no gateway, que fica na frente do REF.
- **OP-06 a OP-09 estão classificadas, mas não implementadas.** A PoC implementa retificação e cancelamento; as demais seguem o mesmo mecanismo (vagas por nível, envelope assinado, ledger) e ficam documentadas como cobertas pelo desenho. Os nomes serão alinhados aos tipos de averbação da API do REF quando o `openapi.json` estiver disponível.
- **A classificação é uma proposta técnica para a PoC**, e não substitui a avaliação jurídica do registrador.
