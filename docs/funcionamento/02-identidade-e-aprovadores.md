# 2. Identidade, papéis e cadastro de aprovadores

O sistema tem duas formas de identidade, com funções diferentes:

| Forma | Para quê | Onde |
|---|---|---|
| **Token JWT** | dizer quem está fazendo a requisição (pedir, alterar, executar, ler) | `api.py`, dependência `usuario` |
| **Chave Ed25519 do aprovador** | provar que uma pessoa específica decidiu sobre um conteúdo específico | `cli.py` (assina), `servico.py` (verifica) |

O token autentica a requisição; a assinatura autentica a **decisão**. Por isso a rota de decisão (`POST /operacoes/{id}/decisoes`) não exige token: a prova é a própria assinatura.

## 2.1 Token JWT

`emitir_token(usuario, papel, segredo, serventia=None)` gera um JWT HS256 com:

| Claim | Exemplo | Uso |
|---|---|---|
| `sub` | `carla` | id do usuário (`usuario["id"]`) |
| `papel` | `escrevente` | o que ele pode fazer |
| `serventia` | `6ebd7bfa-...` | a serventia dele; **ausente para o registrador externo** |

`usuario_do_token` decodifica e devolve `{id, papel, serventia}`. Token ausente ou inválido (assinatura errada, claim faltando) resulta em **401**.

O segredo vem de `REF04_JWT_SECRET`. Na PoC o token é emitido localmente (`ref04-aprovador token ...`); em produção viria de um provedor de identidade (Keycloak está fora do escopo).

## 2.2 Papéis e permissões

`politica.PAPEIS_SOLICITANTES = {oficial, substituto, escrevente}` e `politica.PAPEIS_APROVADORES = {oficial, substituto, registrador externo}`.

| Ação | Quem pode | Onde é checado |
|---|---|---|
| Pedir operação | oficial, substituto ou escrevente **da serventia dona do ato** | `_criar_operacao` (`papel_nao_pode_solicitar`, `solicitante_fora_da_serventia`) |
| Alterar conteúdo | só o próprio solicitante, ainda da serventia titular | `_alterar_conteudo` |
| Aprovar ou recusar | quem tiver chave cadastrada, estiver ativo e couber numa vaga livre; o solicitante só na exceção de quórum (documento 3, seção 3.8) | `_validar_envelope` |
| Executar | qualquer usuário autenticado; a execução só depende do quórum | `executar` |
| Ver a operação (`GET /operacoes/{id}`) | usuários da serventia titular, ou registrador externo | `_autorizar_leitura` (403) |
| Ver a auditoria | oficial da serventia titular, ou registrador externo | `_autorizar_leitura(..., auditoria=True)` (403) |
| Emitir checkpoint sob demanda | oficial ou registrador externo | rota `POST /ledger/checkpoints` (403) |
| Exportar o ledger, listar checkpoints, pedir prova, verificar | qualquer pessoa, sem token | rotas `/ledger/*` públicas |
| Submeter cadastro de aprovador | qualquer usuário autenticado; quem autoriza são os endossos | `POST /aprovadores` |

Observações:
- Executar não exige papel especial porque a execução é só o gatilho: se o quórum não estiver completo e vigente, ela é bloqueada de qualquer jeito.
- A visão operacional traz o conteúdo com dados pessoais; por isso fica restrita à serventia titular. A exportação do ledger não tem dado pessoal e é pública por desenho.

## 2.3 A tabela `aprovadores`

Cada linha guarda `id`, `nome`, `papel`, `serventia`, `chave_publica` e `ativo`. Ela inclui todos os usuários com chave, não só os que aprovam: a escrevente também tem linha (com papel `escrevente`), mas nunca preenche uma vaga, porque nenhuma vaga aceita esse papel.

Só aprovadores com `ativo = true` são considerados (`Servico._aprovador`). Desativar um aprovador tem efeito imediato inclusive sobre aprovações já dadas: na execução, uma aprovação de aprovador inativo não conta (ver documento 4).

Registradores externos usam `serventia = "externa"`.

## 2.4 Bootstrap: os primeiros aprovadores

Quem aprova o primeiro aprovador? O sistema resolve isso com um **bootstrap** na implantação (`src/ref04/bootstrap.py`):

```bash
python -m ref04.bootstrap dados/aprovadores_exemplo.json   # ou "-" para ler da entrada padrão
```

Formato: `{"aprovadores": [{"id", "nome", "papel", "serventia", "chave_publica"}, ...]}`.

`aplicar(conn, ledger, aprovadores)`:
1. abre uma transação e pega o advisory lock do ledger (4004);
2. se a tabela `aprovadores` já tiver qualquer linha, **não faz nada** e devolve 0;
3. senão, insere todos e anexa, para cada um, um evento `aprovador_registrado` com `origem: "bootstrap"`, o papel, a serventia e a chave pública.

Consequências:
- O bootstrap roda uma única vez: uma segunda implantação não duplica nem acrescenta ninguém.
- Registradores externos e novas serventias **só** entram por aqui. Depois do bootstrap, a única porta de entrada é o cadastro governado.
- A chave pública de cada aprovador fica registrada no ledger. É dali que o verificador independente tira as chaves para conferir as assinaturas das decisões, sem depender do banco.

No Compose, o bootstrap roda depois da migração quando `REF04_BOOTSTRAP` aponta para um arquivo. A demo ao vivo manda o JSON por stdin, porque a pasta `chaves/` do host pertence ao root.

## 2.5 Cadastro governado de aprovadores

Numa versão anterior do protótipo, um oficial podia cadastrar sozinho um aprovador fictício (com uma chave que ele mesmo controlava) e fechar um quórum 2 aprovando duas vezes. A correção transformou o cadastro em operação crítica de **nível 3** (no catálogo, a OP-05): exige o oficial e um substituto da serventia do novo aprovador e um registrador externo.

### O endosso

Cada endossante assina, na própria CLI, um `EnvelopeEndosso` (`modelos.py`):

| Campo | Função |
|---|---|
| `versao_envelope` (1) e `tipo` (`endosso_cadastro`) | distinguem o endosso de um envelope de decisão |
| `hash_aprovador` | `hash_canonico` dos dados exatos do novo aprovador (id, nome, papel, serventia, chave pública) |
| `audiencia` | o gateway a que o endosso se destina |
| `endossante_id` | quem endossa |
| `nonce` | valor aleatório de 16 bytes em hexadecimal, contra replay |
| `emitido_em`, `expira_em` | janela de validade |

Como o hash cobre a chave pública, um endosso dado para "Eva com a chave X" não serve para "Eva com a chave Y".

Na CLI:
```bash
ref04-aprovador endossar --id ana --chave chaves_aprovadores/ana.key --dados eva.json --saida endosso_ana.json
ref04-aprovador cadastrar-aprovador --dados eva.json --endossos endosso_ana.json endosso_bruno.json endosso_rui.json
```
`endossar` valida o formato dos dados, mostra um resumo com o hash e assina. `cadastrar-aprovador` envia `{aprovador, endossos}` para `POST /aprovadores` com o token.

### A validação (`Servico.cadastrar_aprovador`)

Tudo numa transação, com o advisory lock do ledger:

1. papel `registrador_externo` → `registrador_externo_somente_bootstrap`;
2. id já existente → `aprovador_existente`;
3. calcula `hash_novo = hash_canonico(dados)` e as vagas do nível 3 (`vagas_do_nivel(3)`);
4. para cada endosso, na ordem recebida:
   - endossante repetido no mesmo pedido é ignorado (conta uma vez);
   - `_validar_endosso`: endossante ativo (`endossante_desconhecido`), assinatura (`assinatura_invalida`), nonce inédito (`replay`), audiência (`audiencia_incorreta`), hash dos dados (`endosso_de_outro_cadastro`) e janela (`endosso_expirado`, `emitido_no_futuro`, `validade_excessiva`);
   - `preencher_vaga` com a serventia do **novo aprovador** como titular: o endossante precisa caber numa vaga livre (`papel_inadequado`, `serventia_nao_titular`, `papel_ja_representado`);
5. se sobrar vaga vazia → `endossos_insuficientes`, com a lista do que falta no detalhe;
6. insere o aprovador e anexa `aprovador_registrado` com `origem: "endossos"`, os endossos completos (envelope e assinatura) e `submetido_por`.

Qualquer endosso inválido bloqueia o pedido inteiro. O bloqueio é registrado como `tentativa_bloqueada` com `id_operacao` nulo.

### Por que funciona contra o oficial mal-intencionado

Para cadastrar alguém na serventia S, são necessários: o oficial de S, um substituto de S e um registrador externo. O oficial sozinho preenche só uma vaga. Para fechar as três, ele precisa da cooperação de duas outras pessoas, uma delas fora da serventia.

### Os nonces dos endossos

`Ledger.nonce_usado` procura o nonce tanto em `payload.envelope.nonce` (decisões) quanto dentro de `payload.endossos` (containment jsonb). Um endosso usado num cadastro não pode ser reaproveitado em outro, e um nonce de endosso também não pode reaparecer como nonce de decisão.

## 2.6 Limites desta camada

- O sistema distingue **chaves**, não **pessoas**: a mesma pessoa com dois cadastros e duas chaves ocupa duas vagas. É um risco aceito e documentado na avaliação.
- O JWT é local, HS256, e não expira na PoC.
- O verificador independente confere as assinaturas das decisões, mas **não** as dos endossos de cadastro (declarado fora do escopo em `docs/metodologia-avaliacao.md`, seção 2.4). Um auditor externo vê os endossos no ledger, mas precisa conferi-los por conta própria.
