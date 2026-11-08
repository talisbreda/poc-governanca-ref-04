# Plano: Exceção de quórum para vaga sem outro ocupante
**Spec funcional:** specs/done/serventias-pequenas/01-spec-functional.md
**Spec técnica:** specs/done/serventias-pequenas/02-spec-tech.md
**Status:** ready

> Critério "por vaga impossível", adotado provisoriamente enquanto o tutor não responde. Cada seção abaixo corresponde a um commit.

## Tarefas

### Política

- [x] TASK-01: Criar `politica.excecao_do_solicitante(vagas, papel_solicitante, solicitante_habilitado, outros_do_papel)` e o texto da regra da exceção; mudar `VERSAO` para `piso-v3`
  - Spec ref: AC-04, AC-05, AC-08; D1, D6
  - Done quando:
    - os testes de unidade em `tests/test_excecao.py` cobrem os casos abaixo, sem banco:
      - nível 2 e nível 3 com o oficial e com o substituto (devolve a vaga certa);
      - outro ocupante disponível, solicitante não habilitado, escrevente e nível 1 (devolvem `None`);
    - `tests/test_politica.py` está atualizado para `piso-v3` e passa.

### Serviço e máquina de estados

- [x] TASK-02: Tornar `excecao` obrigatório em `CAMPOS_OPERACAO_CRIADA` e rotular a vaga da exceção em `Operacao.vagas_pendentes()`
  - Spec ref: AC-08, AC-12; D2, D7
  - Nota: `excecao` também entrou na lista de permissão da página da cadeia (`scripts/visualizar.py`), porque é metadado de governança, sem dado pessoal, e o auditor precisa vê-lo
  - Done quando:
    - os eventos `operacao_criada` montados à mão em `tests/test_falhas.py` e `tests/test_visualizar.py` têm `excecao` e `piso-v3`;
    - a vaga da exceção aparece como `"<papel> (o solicitante, por exceção)"`;
    - o rótulo `corregedor` continua inalterado.

- [x] TASK-03: Na criação, consultar a composição do papel na serventia titular, chamar `excecao_do_solicitante` sobre as vagas do nível final, gravar `excecao` (e a regra, quando houver) em `operacao_criada` e devolver `excecao` na visão operacional
  - Spec ref: AC-01 a AC-05, AC-08, AC-09; D1, D2
  - Done quando: a criação feita pela oficial `ana` (única oficial da fixture) registra a exceção na vaga 0; a feita pela escrevente `carla` registra `null`; a feita pelo substituto `bruno` (com `edu` ativo) registra `null`.

- [x] TASK-04: Em `_validar_envelope`, aceitar a decisão do solicitante só quando há exceção e só na vaga registrada (`solicitante_nao_pode_aprovar` condicional; novo `vaga_fora_da_excecao`)
  - Spec ref: AC-01, AC-02, AC-03, AC-06; D3
  - Done quando:
    - o teste existente `test_solicitante_nao_aprova_o_proprio_pedido` continua passando;
    - o solicitante com exceção aprova uma vez;
    - a segunda tentativa dele é bloqueada com `aprovador_repetido`.

- [x] TASK-05: Em `executar`, bloquear com `aprovacao_externa_ausente` quando nenhuma aprovação vigente é de alguém diferente do solicitante
  - Spec ref: AC-07; D4
  - Done quando: há teste que força o caso, montando no ledger uma operação de vaga única com aprovação do solicitante e reassinando o evento, e confere o bloqueio e o registro de `tentativa_bloqueada`.

- [x] TASK-06: Testes de integração dos fluxos 1 a 7 da spec funcional em `tests/test_excecao.py`
  - Spec ref: AC-01 a AC-03, AC-06, AC-09, AC-10, AC-12
  - Done quando:
    - existe um helper que desativa `edu` com uma conexão administrativa, para montar a serventia de 2 pessoas;
    - os testes cobrem, contra Postgres real:
      - oficial no nível 2;
      - substituto no nível 3, incluindo `corregedor_exigido`;
      - outro substituto ativo;
      - nível 1;
      - escrevente;
      - alteração que invalida a aprovação do solicitante;
      - novo aprovador cadastrado depois da criação;
      - desativação do solicitante depois de aprovar;
      - recusa do solicitante;
      - IA que eleva do nível 1 para o 2 (com um modelo falso que sugere 2);
    - a suíte completa passa.

### Verificador independente

- [x] TASK-07: Acrescentar a `verificar_cadeia` as três checagens da exceção
  - Spec ref: AC-11; D5
  - Done quando:
    - um ledger produzido pelo serviço com exceção (fluxos 1 e 2) é íntegro;
    - cada uma destas três adulterações, com reassinatura pela chave do serviço, gera a mensagem esperada:
      - decisão do solicitante sem exceção;
      - decisão fora da vaga;
      - execução só com o solicitante.

### CLI e demo

- [x] TASK-08: Mostrar a exceção no resumo da CLI (`cli._resumo`)
  - Spec ref: AC-12; D7
  - Done quando: `ref04-aprovador revisar` exibe uma linha com o papel e a vaga ocupada pelo solicitante quando há exceção, e nada quando `excecao` é `null`; `tests/test_cli.py` cobre os dois casos.

- [x] TASK-09: Ajustar a cena 7 de `scripts/demo.py` e o que o guia e a colinha da demo dizem dela
  - Spec ref: D8
  - Done quando:
    - a cena mostra o seguinte, nesta ordem:
      1. a oficial pede uma operação de nível 2 e a exceção é registrada;
      2. a aprovação dela é aceita;
      3. a segunda aprovação dela é bloqueada (`aprovador_repetido`);
      4. a execução é bloqueada enquanto falta o substituto;
    - o restante da cena (pedido da escrevente, alteração que invalida a aprovação) continua igual;
    - `docs/guia-da-demo.md` e `docs/comandos-da-demo.md` descrevem o que aparece;
  - Nota: a colinha não descreve a demo automática, então só o guia mudou; a lista da demo automática no guia estava desatualizada (7 cenas) e passou a refletir as 9 cenas atuais. A demo ao vivo cria as operações com o token da escrevente e não é afetada
    - `tests/test_demo.py` passa.

### Documentação

- [x] TASK-10: Atualizar `docs/funcionamento/` nos documentos 03, 04, 06 e 10
  - Spec ref: AC-13
  - Done quando:
    - **03:** nova seção sobre a exceção, com a regra de elegibilidade, um exemplo e a versão `piso-v3`;
    - **04:** checagem do solicitante condicional, `vaga_fora_da_excecao` e `aprovacao_externa_ausente`;
    - **06:** as três checagens novas do verificador e o limite (ele não refaz a elegibilidade);
    - **10:** a garantia ajustada ("nenhuma operação executada por uma pessoa só"), a ameaça "manipular a composição da serventia", o risco do quórum efetivo menor e o efeito sobre a elevação da IA em serventias de 2 pessoas;
    - nenhum texto usa travessão nem identificador sem explicação.

- [x] TASK-11: Acrescentar ao catálogo de avaliação (`docs/metodologia-avaliacao.md`) os itens da exceção, cada um apontando para um teste existente
  - Spec ref: AC-13
  - Nota: entraram A-16 a A-22 e o risco aceito R-03 (desativação direto no banco abre a exceção), com o teste `test_aceita_a_excecao_quando_o_outro_do_papel_foi_desativado_antes_do_pedido`; o catálogo ficou com 46 itens (43 passaram, 3 riscos aceitos). Também foram atualizados `docs/funcionamento/00-contexto.md` e `docs/operacoes-criticas.md`, que diziam que quem pede nunca aprova
  - Done quando: o catálogo tem os itens novos (pelo menos o uso da exceção sem qualificação, a autoaprovação no nível 1, a execução só com o solicitante e a decisão fora da vaga registrada no verificador), e `scripts/avaliacao.py` lê o catálogo sem erro.

- [x] TASK-12: Atualizar `specs/CONTEXT.md` (versão da política e a exceção em Features Implementadas) e `handoff.md` (estado da feature e a pendência do tutor)
  - Spec ref: AC-13
  - Done quando: os dois arquivos citam `piso-v3` e a exceção, e nenhum outro documento cita `piso-v2` como versão atual.

### Evidências

- [x] TASK-13: Rodar a suíte completa e gerar de novo as evidências afetadas
  - Spec ref: AC-13
  - Done quando:
    - `evidencias/testes_ep4.txt` e `evidencias/avaliacao_ep4.{json,md}` foram regenerados, com todos os itens `passou` ou `risco_aceito`;
    - `evidencias/demo_ep4.txt` foi regenerado com o modelo oficial;
    - `evidencias/cadeia.html` foi regenerado a partir da nova exportação da demo, com a prova do evento de execução da operação da cena de IA;
    - as contagens citadas em `docs/funcionamento/09-implantacao-e-avaliacao.md` foram atualizadas.
  - Nota: regeradas em 08/11. Suíte com 294 testes; avaliação com 46 itens (43 passaram, 3 riscos aceitos); demo com o modelo `f625f69cf2ea319c`, 48 eventos e 14 tentativas bloqueadas; `cadeia.html` com a prova válida do evento 48 (execução da operação da cena de IA) e checkpoints válidos. O comando da página foi atualizado no documento 6. As evidências ficam fora do commit desta seção e entram no commit final da EP4, como previsto

## Ordem sugerida de implementação
1. TASK-01
2. TASK-02
3. TASK-03
4. TASK-04
5. TASK-05
6. TASK-06
7. TASK-07
8. TASK-08
9. TASK-09
10. TASK-10
11. TASK-11
12. TASK-12
13. TASK-13

O plano da EP4 continua depois desta feature, a partir da demo ao vivo e do relatório, porque o relatório precisa das evidências finais.

## Pontos de incerteza técnica
- **TASK-05:** pelo catálogo atual, o caso `aprovacao_externa_ausente` não acontece pelo fluxo normal. O teste precisa montar o estado direto no ledger (com o papel administrativo e reassinando com a chave do serviço). Se isso ficar artificial demais, a alternativa é testar a regra com uma `Operacao` montada em memória.
- **TASK-06, desativação de `edu`:** o papel `ref04_app` tem `UPDATE` em `aprovadores`, mas o teste deve usar a conexão administrativa para deixar claro que é preparação de cenário, e não um caminho do sistema.
- **TASK-06, caso da IA:** depende de um modelo falso que implemente `sugerir`. Se a fixture atual não aceitar injetar um modelo, o teste instancia `Servico` com `modelo_risco` próprio.
- **TASK-13:** a demo depende do modelo assinado em `modelos/` e de `chaves/modelo.pub`. A pasta `chaves/` pertence ao root, o que já deu problema antes. Os números dos eventos da demo mudam, então a prova em `cadeia.html` precisa apontar o novo número.
- **Resposta do tutor:** se chegar no meio da implementação com outro critério, só a TASK-01 e a consulta da TASK-03 mudam; os testes de elegibilidade precisam ser revistos.
