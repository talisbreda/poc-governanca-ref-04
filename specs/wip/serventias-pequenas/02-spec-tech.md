# Spec Técnica: Exceção de quórum para vaga sem outro ocupante
**Versão:** 1.0
**Status:** in progress
**Spec funcional:** specs/wip/serventias-pequenas/01-spec-functional.md

## Decisões de Arquitetura

### D1. A elegibilidade é uma função pura da política; o serviço só fornece os fatos
`politica.excecao_do_solicitante(vagas, papel_solicitante, solicitante_habilitado, outros_do_papel)` decide, sem banco, se a exceção se aplica e em qual vaga. O serviço consulta a tabela `aprovadores` e passa dois fatos:
- **`solicitante_habilitado`:** o solicitante é aprovador ativo, com o mesmo papel do token, na serventia dona do ato;
- **`outros_do_papel`:** quantos outros aprovadores ativos têm esse papel nessa serventia.

Assim, a regra fica no mesmo lugar que `vagas_do_nivel` e `preencher_vaga`, e é testada sem Postgres.

A função devolve `{"vaga": i, "papel": p, "motivo": "vaga_sem_outro_ocupante"}` quando quatro condições valem: a política tem 2 ou mais vagas (níveis 2 e 3), existe uma vaga titular cujo único papel aceito é `p`, o solicitante está habilitado e `outros_do_papel == 0`. Nos demais casos, devolve `None`. No nível 1, a única vaga aceita dois papéis, então a função nunca devolve exceção. Essa propriedade vem da própria estrutura das vagas, sem um `if nivel == 1`.

### D2. A decisão fica gravada em `operacao_criada` e não é recalculada
O campo `excecao` (objeto ou `null`) é sempre escrito em `operacao_criada` e passa a ser obrigatório em `CAMPOS_OPERACAO_CRIADA`. A decisão, o solicitante e as outras vagas ficam juntos no mesmo evento assinado, e nada mais tarde volta a consultar a composição da serventia (AC-09). Quando a exceção se aplica, `regras_acionadas` ganha uma linha que a explica.

### D3. O solicitante usa o envelope de decisão existente
Não há envelope novo nem comando novo na CLI. Na decisão, `_validar_envelope` troca a regra fixa por uma condicional:

```python
if env.aprovador_id == op.solicitante_id and not op.excecao:
    raise Bloqueio("solicitante_nao_pode_aprovar")
...
vaga = self._vaga(op, aprovador)
if env.aprovador_id == op.solicitante_id and vaga != op.excecao["vaga"]:
    raise Bloqueio("vaga_fora_da_excecao")
```

Todo o resto continua igual e vale também para o solicitante:
- assinatura, nonce, audiência, versão da política, hash do conteúdo e do alvo, janela de validade e `aprovador_repetido`;
- a invalidação na alteração (`conteudo_alterado` limpa `op.aprovacoes`);
- a reconferência na execução (`_aprovacoes_vigentes`).

A recusa do solicitante segue o mesmo caminho e encerra a operação.

### D4. Defesa adicional na execução
Depois da checagem de quórum, `executar` exige que ao menos uma aprovação vigente seja de alguém diferente do solicitante (`aprovacao_externa_ausente`). Com o catálogo atual, a composição das vagas já garante isso (2 ou mais vagas e aprovadores distintos). A checagem explicita o invariante central da feature e o protege contra mudanças futuras no catálogo.

### D5. O verificador independente confere a exceção pelo ledger
`verificar_cadeia` passa a montar, a partir dos eventos `operacao_criada`, um mapa `id_operacao → (solicitante_id, excecao)` e acrescenta três checagens:
1. decisão (aprovação ou recusa) assinada pelo solicitante numa operação sem `excecao` → `decisão do solicitante sem exceção registrada em seq N`;
2. decisão do solicitante numa vaga diferente de `excecao.vaga` → `decisão do solicitante fora da vaga da exceção em seq N`;
3. `operacao_executada` cujos `aprovadores` sejam só o solicitante → `execução sem aprovador diferente do solicitante em seq N`.

Limite declarado: o verificador não refaz a elegibilidade, porque a desativação de aprovadores não gera evento no ledger. Ele confere que o serviço agiu de acordo com a decisão que registrou.

### D6. A política passa para `piso-v3`
A regra de quem pode ocupar uma vaga mudou, então a versão muda. Os envelopes assinam a versão, e um envelope `piso-v2` é recusado numa operação `piso-v3` (`versao_politica_divergente`), como já acontece hoje.

### D7. A apresentação mostra quem ocupa a vaga da exceção
`Operacao.vagas_pendentes()` rotula a vaga da exceção como `"<papel> (o solicitante, por exceção)"`. As demais vagas mantêm o rótulo atual, inclusive `corregedor`, que `executar` compara literalmente. A visão operacional devolve `excecao`, e o resumo da CLI (`_resumo`) mostra uma linha com a exceção, para que o aprovador saiba que o próprio solicitante ocupa uma das vagas.

### D8. A demo muda na cena do insider
Hoje, na cena 7 da demo, a oficial pede uma retificação de nome (nível 2) e é bloqueada ao tentar aprovar o próprio pedido. Com a exceção, ela é a única oficial, então a aprovação dela passa a ser aceita na vaga de oficial. A cena continua demonstrando que ela não fecha a operação sozinha:
- a segunda aprovação dela é bloqueada (`aprovador_repetido`);
- a execução é bloqueada enquanto o substituto não aprova.

O bloqueio `solicitante_nao_pode_aprovar` continua demonstrado com a escrevente e nos testes.

## Stack e Dependências
Sem dependências novas. Python 3.12, psycopg 3 e pytest, como no restante do projeto.

## Estrutura de Arquivos

**Código**
- `src/ref04/politica.py`: `VERSAO = "piso-v3"`; `excecao_do_solicitante`; texto da regra da exceção.
- `src/ref04/servico.py`:
  - consulta `_composicao_do_papel(solicitante, serventia)`;
  - `_criar_operacao` grava `excecao` e a regra;
  - `_validar_envelope` (D3);
  - `executar` (D4);
  - `visao_operacional` devolve `excecao`.
- `src/ref04/operacao.py`: `excecao` em `CAMPOS_OPERACAO_CRIADA`; rótulo em `vagas_pendentes` (D7).
- `src/ref04/verificador.py`: as três checagens (D5).
- `src/ref04/cli.py`: linha da exceção em `_resumo`.

**Testes**
- `tests/test_excecao.py` (novo): unidade da função pura e integração dos fluxos 1 a 8 contra Postgres real.
- `tests/test_politica.py`, `tests/test_fluxo.py`, `tests/test_falhas.py`, `tests/test_visualizar.py`: versão `piso-v3` e o campo `excecao` nos eventos montados à mão.
- `tests/test_excecao.py`: as três checagens do verificador, sobre ledgers exportados e adulterados (decisão do solicitante sem exceção, fora da vaga e execução só com o solicitante), com eventos reassinados pela chave do serviço para isolar a checagem nova.

**Demo**
- `scripts/demo.py`: cena 7 (D8).
- `docs/guia-da-demo.md` e `docs/comandos-da-demo.md`: o que aparece na cena 7.

**Documentação**
- `docs/funcionamento/03-politica-e-vagas.md`: nova seção sobre a exceção e a versão `piso-v3`.
- `docs/funcionamento/04-ciclo-de-vida.md`: checagem 12 condicional, novo bloqueio na execução.
- `docs/funcionamento/06-ledger-e-verificacao.md`: as checagens novas do verificador.
- `docs/funcionamento/10-garantias-e-limites.md`: ameaça "manipular a composição da serventia", risco do quórum efetivo menor, limite do verificador.
- `docs/metodologia-avaliacao.md`: itens novos do catálogo de avaliação.
- `specs/CONTEXT.md`: versão da política.

**Evidências** (regeradas no fim, porque a versão e a cena 7 mudam): `evidencias/demo_ep4.txt`, `evidencias/cadeia.html`, `evidencias/testes_ep4.txt`, `evidencias/avaliacao_ep4.{json,md}`.

## Modelos e Schemas
Sem mudança no banco.

A elegibilidade é calculada com uma consulta à tabela `aprovadores`, que já existe:

```sql
SELECT id FROM aprovadores
WHERE ativo AND papel = %(papel)s AND serventia = %(serventia)s
```

Se o solicitante está no resultado, ele está habilitado. Os demais ids do resultado formam `outros_do_papel`.

Novo campo em `operacao_criada` (e na visão operacional):

```json
"excecao": {"vaga": 0, "papel": "oficial", "motivo": "vaga_sem_outro_ocupante"}
```

ou `"excecao": null`.

Regra acrescentada a `regras_acionadas` quando a exceção se aplica:

```
exceção: a vaga de oficial não tem outro ocupante ativo na serventia; o solicitante a ocupa com aprovação assinada
```

## Contrato de API
Não há rota nova nem mudança de status HTTP.

| Rota | Mudança |
|---|---|
| `POST /operacoes` | resposta inclui `excecao`; `versao_politica` passa a ser `piso-v3` |
| `GET /operacoes/{id}` | inclui `excecao`; `vagas_pendentes` rotula a vaga da exceção |
| `POST /operacoes/{id}/decisoes` | 409 `vaga_fora_da_excecao` (novo); 409 `solicitante_nao_pode_aprovar` só quando não há exceção |
| `POST /operacoes/{id}/execucao` | 409 `aprovacao_externa_ausente` (novo, defesa adicional) |

## Riscos Técnicos
- **Manipular a composição da serventia antes de pedir** (desativar o outro aprovador do mesmo papel por SQL). Mitigação: a decisão fica gravada na criação; o risco é documentado em `10-garantias-e-limites.md`. A rota governada de desativação está fora do escopo.
- **Mudança de comportamento em testes e na demo que hoje pressupõem a autoaprovação bloqueada para a oficial.** Mitigação: só a cena 7 da demo usa a oficial como solicitante; a suíte usa a escrevente como solicitante padrão. Nos testes, a fixture tem dois substitutos (`bruno` e `edu`), e isso cobre o caso "há outro ocupante".
- **Montar a serventia de 2 pessoas nos testes.** A fixture tem dois substitutos. Para os fluxos 1 e 2, `edu` é desativado na própria tabela, com uma conexão administrativa, antes de criar a operação. Esse é o mesmo caminho que um operador usaria hoje.
- **Rótulo da vaga pendente comparado literalmente em `executar`** (`== ["corregedor"]`). Mitigação: o rótulo da exceção nunca se aplica à vaga do corregedor, que não é titular nem aceita oficial ou substituto; há teste do fluxo 2 cobrindo o bloqueio `corregedor_exigido`.
- **Evidências e relatório com a versão anterior.** Mitigação: regerar as evidências no fim do plano; o relatório cita só a versão atual.

## Dúvidas Técnicas em Aberto
Nenhuma que bloqueie a implementação. A confirmação do tutor sobre o critério continua pendente. Se ele preferir o critério por tamanho, só `excecao_do_solicitante` e a consulta de composição mudam.
