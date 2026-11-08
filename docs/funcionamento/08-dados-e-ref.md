# 8. Dados, registro local e integração com o REF

## 8.1 Decisão de escopo: o REF como fonte de dados

A API do REF é usada **só para leitura**. As operações aprovadas são aplicadas num **registro local** (Postgres, tabela `registros`), atrás de uma interface `Executor`. A escrita no ambiente de testes do REF não está autorizada, e a PoC não depende dela para demonstrar a governança: o mecanismo de aprovação e evidência é o mesmo, qualquer que seja o destino da escrita.

```
   API do REF (staging) ──leitura──▶ snapshot JSON ──carga──▶ registros (local) ◀──Executor── Servico
                                                                                   └─ ExecutorApiRef (extensão, só com mock)
```

## 8.2 O formato dos atos

Os atos seguem o schema `AtoNoDetalhe` da especificação OpenAPI do REF. Os campos que a PoC usa:

| Campo | Uso |
|---|---|
| `matricula` | chave do ato no registro local |
| `id_serventia` | serventia dona do ato: define quem solicita e o titular das vagas |
| `status` | `ativo`, `retificado` ou `cancelado` |
| `participantes` | lista com `id_pessoa`, `papel` (`registrando`, `genitor`, `nubente`, `falecido`...) e `dados_declarados` |
| blocos de dados | `dados_nascimento`, `dados_casamento` etc., com atributos como `hora_nascimento`, `tipo_parto` |

O ato inteiro, do jeito que está no registro, entra no `hash_alvo`.

`dados/snapshot_exemplo.json` tem 3 atos fictícios da mesma serventia (`6ebd7bfa-...`):
- nascimento `...0011`: registrando com nome, sexo e naturalidade; um genitor (com 2 conflitos no mapa de exemplo);
- nascimento `...0022`: registrando com 1 conflito;
- casamento `...0033`: dois nubentes com `nome_apos_casamento`.

Ele traz também um mapa `conflitos` (`id_pessoa → quantidade`) que substitui `GET /pessoas/{id}/conflitos` quando não há acesso à API.

## 8.3 Caminhos de campo (`registro.py`)

Uma alteração aponta o campo por um caminho:

| Caminho | Resolve para |
|---|---|
| `registrado.<attr>` | `dados_declarados` do único participante com papel `registrando` |
| `falecido.<attr>`, `natimorto.<attr>` | o único participante com esse papel |
| `<papel>[<id_pessoa>].<attr>` | o participante com esse papel e esse `id_pessoa` (ex.: `nubente[...]`, `genitor[...]`) |
| `<bloco>.<attr>` | um bloco de dados do ato (ex.: `dados_nascimento.hora_nascimento`) |

São os mesmos caminhos que a retificação estruturada do REF aceita (`registrado.nome`, `nubente[UUID].nome`).

`registro.aplicar(ato, conteudo)` sempre trabalha numa **cópia**:
- **cancelamento**: `status` vira `cancelado` (ato já cancelado → erro);
- **retificação**: cada campo recebe o valor novo e `status` vira `retificado` (ato cancelado → erro).

Erros (`CampoInvalido`): caminho não suportado, bloco inexistente, participante não encontrado, mais de um participante com o papel. Na criação e na alteração, esse erro vira o bloqueio `operacao_invalida`.

O mesmo `aplicar` é usado duas vezes: no **ensaio** (criação e alteração, para recusar pedidos impossíveis antes de pedir aprovação) e na **execução**.

## 8.4 Carga (`carga.py`)

```bash
python -m ref04.carga --snapshot dados/snapshot_exemplo.json     # ou --api, com REF_API_URL e REF_API_TOKEN
```

Para cada matrícula da fonte, numa transação:
- insere o ato em `registros` (se a matrícula já existe, não sobrescreve);
- para cada participante, grava em `conflitos` a quantidade de conflitos da pessoa (`ON CONFLICT ... DO UPDATE`).

No Compose, a carga roda depois da migração, com o snapshot de `REF04_SNAPSHOT`.

## 8.5 Fontes (`fontes.py`)

| Fonte | Lê de | Conflitos |
|---|---|---|
| `FonteSnapshot` | arquivo JSON | mapa `conflitos` do arquivo (0 se ausente) |
| `FonteApiRef` | `GET /atos`, `GET /atos/{matricula}` com o token da serventia | `GET /pessoas/{id}/conflitos`; a quantidade é o tamanho da lista de `ConflitoHistorico` |

O token só vem de variável de ambiente.

## 8.6 Executores (`executores.py`)

A camada de governança não sabe onde a mudança é aplicada. Ela fala com um `Executor`:

```python
estado_alvo(conn, matricula, bloquear=False) -> dict | None
aplicar(conn, conteudo, chave_idempotencia) -> dict
```

### `ExecutorLocal` (padrão)

- `estado_alvo` lê `registros` (com `FOR UPDATE` quando `bloquear=True`);
- `aplicar` lê o ato com lock, aplica com `registro.aplicar`, grava o novo JSON e incrementa `versao`.

Como tudo acontece na **mesma conexão e na mesma transação** que verifica o quórum e grava `operacao_executada`, a execução é atômica: ou a mudança e a evidência acontecem juntas, ou nenhuma. É a garantia mais forte contra TOCTOU.

### `ExecutorApiRef` (extensão, testada só com mock)

- `estado_alvo` faz `GET /atos/{matricula}` (404 → inexistente);
- `aplicar` faz `POST /atos/{matricula}/averbacoes`:
  - retificação: forma estruturada, com `alteracoes`, `titulo` (cita a operação), `comentario` (a justificativa) e `idempotency_key` (o id da operação);
  - cancelamento: averbação do tipo `cancelamento`, com a justificativa e a `idempotency_key`.

Diferença importante: a escrita é **remota**. A reverificação acontece imediatamente antes da chamada e a `idempotency_key` impede execução duplicada, mas **não há atomicidade** entre a escrita no REF e o evento no ledger. Se a chamada der certo e a transação local falhar depois, o REF muda sem evento. Por isso ela é extensão, e o executor local é o padrão.

## 8.7 Snapshot real (`scripts/snapshot_ref.py`)

```bash
set -a; source .env; set +a
python scripts/snapshot_ref.py --limite 100
```

O script lê `REF_API_URL` e `REF_API_TOKEN` do ambiente, coleta até N atos e grava `dados/snapshot_ref.json` (fora do git). Em qualquer resultado, grava `evidencias/snapshot_ref.txt`: sucesso, configuração ausente ou inválida, ou falha HTTP. O token **nunca** aparece na evidência: a URL é limpa de credenciais e de parâmetros, e qualquer ocorrência do token em mensagens de erro é removida.

Resultado em 07/11/2026: a base correta é `https://staging-infraref.lab.rec.br/app` (a URL `/api/v1/docs` é só a documentação). O token autenticou, mas o tenant tem **0 atos**. O snapshot ficou vazio, e o treino e a demo usam o snapshot de exemplo.

Para usar um snapshot real com atos, se houver:
```bash
REF04_SNAPSHOT=dados/snapshot_ref.json docker compose up
```
