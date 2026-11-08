# 5. Aprovação assinada e vínculo ao conteúdo

O núcleo da proposta: uma aprovação não é um clique num botão, é uma **assinatura digital sobre o hash do conteúdo exato**. Se o conteúdo mudar, a assinatura não serve para o novo conteúdo.

## 5.1 JSON canônico (`canonico.py`)

Para que servidor e aprovador cheguem ao mesmo hash, os dois precisam produzir **os mesmos bytes** para o mesmo dado. Regras, inspiradas no RFC 8785:

- chaves de objeto ordenadas (`sort_keys=True`);
- sem espaços (`separators=(",", ":")`);
- UTF-8, sem escapar caracteres não ASCII (`ensure_ascii=False`);
- **ponto flutuante proibido**: `3.0`, `3`, `3.00` têm representações textuais diferentes entre linguagens e bibliotecas, então qualquer float levanta `ValorNaoCanonico`;
- só são aceitos `dict` com chaves texto, `list`/`tuple`, `str`, `int`, `bool` e `None`.

`hash_canonico(valor) = SHA-256(canonico(valor))` em hexadecimal.

Consequências práticas da proibição de floats:
- `valor_novo` de uma alteração só aceita texto, inteiro, booleano ou nulo (`ValorCampo` em `modelos.py`);
- as probabilidades e contribuições da IA vão para o ledger como **texto** com 4 casas (`"0.7181"`);
- os coeficientes do modelo nos metadados assinados vão como texto com 6 casas.

## 5.2 Os dois hashes

| Hash | Sobre o quê | Detecta |
|---|---|---|
| `hash_solicitacao` | o conteúdo da solicitação (documento 4, seção 4.2), que inclui o `id_operacao` | qualquer mudança no pedido: campo, valor, finalidade, justificativa |
| `hash_alvo` | o JSON inteiro do ato no momento da criação | qualquer mudança no ato por fora do gateway |

O `hash_alvo` existe porque aprovar "mudar a naturalidade para Florianópolis" só faz sentido em relação a um estado do ato. Se outra operação, ou alguém direto no banco, mudar o ato no meio do caminho, a aprovação foi dada sobre uma realidade que não existe mais.

## 5.3 O envelope

O que cada aprovador assina (`Envelope` em `modelos.py`):

| Campo | Para quê |
|---|---|
| `versao_envelope` | versão do formato (1) |
| `id_operacao` | impede usar a aprovação em outra operação |
| `decisao` | `aprova` ou `recusa` |
| `hash_solicitacao` | vincula ao conteúdo exato |
| `hash_alvo` | vincula ao estado do ato |
| `versao_politica` | vincula às regras sob as quais o aprovador decidiu |
| `finalidade` | registra, dentro da assinatura, o propósito declarado que o aprovador leu |
| `audiencia` | impede usar a aprovação em outro gateway (outra implantação) |
| `aprovador_id` | quem decide; a chave que verifica é a dele |
| `nonce` | 32 caracteres hexadecimais aleatórios; impede reenviar a mesma decisão |
| `emitido_em`, `expira_em` | janela de validade (máximo de 24 h; padrão da CLI: 60 min) |

A assinatura é Ed25519 sobre `canonico(envelope)`. Ela vai em base64, ao lado do envelope: `{"envelope": {...}, "assinatura": "..."}`.

## 5.4 A CLI do aprovador (`cli.py`)

A chave privada **nunca sai** da máquina do aprovador. A CLI é o único lugar que a lê.

```bash
ref04-aprovador chaves  --id ana                                   # gera o par de chaves (arquivo com permissão 600)
ref04-aprovador revisar <operacao>                                 # mostra e confere, sem assinar
ref04-aprovador aprovar <operacao> --id ana --chave chaves/ana.key
ref04-aprovador recusar <operacao> --id ana --chave chaves/ana.key
```

O token vem de `--token` ou `REF04_TOKEN`, e a URL de `--url` ou `REF04_URL`.

Fluxo de `aprovar` (`decidir` → `construir_envelope` → `assinar_envelope`):
1. `GET /operacoes/{id}` com o token: recebe o conteúdo, o alvo, os dois hashes, a política e a audiência;
2. **recalcula localmente** `hash_canonico(conteudo)` e `hash_canonico(alvo)` e compara com os hashes que o servidor declara;
3. se qualquer um diverge: `NÃO ASSINADO` e código de saída 2 (`ConteudoNaoConfere`);
4. se conferem: monta o envelope com um nonce novo e a janela de validade, assina com a chave local e envia `POST /operacoes/{id}/decisoes`.

`revisar` mostra a operação (tipo, ato, solicitante, finalidade, justificativa, cada campo e valor novo, quórum e justificativa do quórum, a exceção de quórum quando houver, hash) e faz a mesma conferência.

### Por que recalcular no cliente

Suponha um servidor comprometido que mostra ao aprovador o conteúdo "naturalidade = Florianópolis", mas declara o hash de "nome = Fulano". Se a CLI assinasse o hash declarado sem conferir, o aprovador aprovaria algo que não viu. Recalculando, a CLI só assina o hash do que **ela mesma** recebeu e exibiu. O servidor pode até mentir no conteúdo exibido, mas então a assinatura vale só para aquele conteúdo, e a execução, que confere o conteúdo armazenado, recusa qualquer outro (teste A-09).

## 5.5 Defesas contra TOCTOU, em camadas

TOCTOU (*time-of-check to time-of-use*): o conteúdo aprovado não é o conteúdo executado. O sistema fecha a janela em quatro pontos:

| Momento | Ataque | Defesa | Motivo |
|---|---|---|---|
| Entre duas aprovações | solicitante altera o pedido depois da 1ª aprovação | `conteudo_alterado` zera as aprovações; envelope antigo não confere com o hash atual | `conteudo_divergente` |
| Na assinatura | servidor mostra uma coisa e pede assinatura de outra | CLI recalcula os hashes | `NÃO ASSINADO` |
| Antes da execução | insider troca o valor direto em `solicitacoes` | execução recalcula o hash do conteúdo armazenado | `conteudo_adulterado` |
| Antes da execução | ato muda por fora (outra operação, SQL direto) | decisão e execução recalculam o hash do ato | `alvo_alterado` |

E a execução acontece na mesma transação que a reverificação, com `FOR UPDATE` no conteúdo e no ato: entre o último cheque e a escrita não existe janela.

## 5.6 Defesas contra reutilização

| Tentativa | Defesa |
|---|---|
| Reenviar a mesma decisão assinada | o nonce já está no ledger (`Ledger.nonce_usado`; há índice em `payload->'envelope'->>'nonce'`) → `replay` |
| Usar a aprovação da operação A na operação B | `id_operacao` do envelope → `envelope_de_outra_operacao` |
| Usar a aprovação em outra implantação do gateway | `audiencia` → `audiencia_incorreta` |
| Usar uma aprovação velha guardada | `expira_em` (e máximo de 24 h) → `envelope_expirado` |
| Aprovar sob uma política e executar sob outra | `versao_politica` → `versao_politica_divergente` |
| O mesmo aprovador contar duas vezes | `aprovador_repetido` e vagas distintas |
| Assinar com a chave de outra pessoa | a chave que verifica é a do `aprovador_id` → `assinatura_invalida` |

## 5.7 O que fica registrado

`aprovacao_registrada` e `recusa_registrada` guardam o envelope completo e a assinatura. Como o ledger também guarda a chave pública de cada aprovador (em `aprovador_registrado`), **qualquer pessoa** pode, só com a exportação, conferir que o aprovador X assinou exatamente aquele hash de conteúdo, naquele momento, para aquela operação. É o que o verificador independente faz (documento 6).
