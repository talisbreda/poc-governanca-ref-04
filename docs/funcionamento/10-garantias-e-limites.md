# 10. Garantias, ameaças e limites

Este documento junta os anteriores numa visão de segurança: o que o sistema garante, contra quem, com qual mecanismo, e o que continua exposto.

## 10.1 O que o sistema garante

| Garantia | Mecanismo | Onde |
|---|---|---|
| toda solicitação é classificada, e a classificação, a versão da política e as regras aplicadas ficam gravadas | catálogo, `classificar`, `operacao_criada` | documento 3 |
| os aprovadores são válidos, distintos entre si e independentes na medida do nível; o solicitante só ocupa a vaga do próprio papel quando ninguém mais na serventia pode ocupá-la | vagas, serventia titular, registrador externo no nível 3, exceção de quórum fixada na criação | documento 3 |
| nenhuma operação é executada pela decisão de uma pessoa só | nível 1 sem exceção; nos níveis 2 e 3 o solicitante ocupa no máximo uma vaga; checagem `aprovacao_externa_ausente` na execução | documentos 3 e 4 |
| cada aprovação está presa ao conteúdo, ao estado do ato, à política, ao gateway de destino e a um prazo | envelope assinado em Ed25519 | documento 5 |
| a operação só é executada com todas as aprovações ainda válidas, reconferidas na mesma transação da escrita | `executar`, `_aprovacoes_vigentes`, `FOR UPDATE` | documento 4 |
| todo evento é registrado, e a raiz da trilha é assinada e guardada fora do banco, com uma cópia numa testemunha | `Ledger.anexar`, checkpoints de término, sob demanda e periódicos; `RepositorioComTestemunha` | documento 6 |
| qualquer pessoa verifica a trilha, os checkpoints e as provas sem depender do serviço | `verificador.py` | documento 6 |
| há uma visão para quem opera, uma para quem audita e uma visualização da cadeia | visões da API, `scripts/visualizar.py` | documentos 4 e 6 |
| alterar o pedido depois de uma aprovação invalida as aprovações anteriores | `conteudo_alterado` zera as aprovações; o envelope assina o hash atual | documento 5 |
| uma aprovação não pode ser reenviada nem reaproveitada | nonce, `id_operacao`, audiência, janela de validade | documento 5 |
| edição, remoção, reordenação e truncamento da trilha são detectados | hash chain assinada, checkpoints fora do banco | documento 6 |
| o nível final nunca fica abaixo do mínimo exigido pelas regras | `max(piso, sugestão)`; campos imutáveis na alteração | documentos 4 e 7 |
| a chave privada do aprovador nunca passa pelo serviço | assinatura na CLI | documento 5 |
| a trilha pública guarda só hashes e metadados, sem os valores dos dados pessoais | `ref_alvo` com HMAC, sem valores | documento 6 |

## 10.2 Ameaças e onde são barradas

| Adversário | Tentativa | Onde é barrado | Evidência |
|---|---|---|---|
| Solicitante | aprovar o próprio pedido sem a exceção de quórum | decisão (`solicitante_nao_pode_aprovar`) | `tentativa_bloqueada` |
| Solicitante com a exceção | ocupar também outra vaga | decisão (`aprovador_repetido`, `vaga_fora_da_excecao`) | `tentativa_bloqueada` |
| Solicitante | trocar o conteúdo depois de aprovado | alteração zera aprovações; envelope velho recusado (`conteudo_divergente`) | `conteudo_alterado` e bloqueio |
| Solicitante | criar uma operação de nível baixo e trocar os campos por outros de nível maior | alteração com campos diferentes (`alteracao_muda_campos`) | bloqueio |
| Solicitante de outra serventia | pedir operação em ato alheio | criação (`solicitante_fora_da_serventia`) | bloqueio |
| Insider sozinho (oficial) | fechar um nível 2 ou 3 | vagas (`papel_ja_representado`, `aprovador_repetido`, `registrador_externo_exigido`); com a exceção, ocupa só a vaga de oficial e ainda depende do substituto | bloqueios |
| Insider com acesso ao banco | desativar o outro aprovador do seu papel para ganhar a exceção | não é barrado; a exceção fica gravada na criação e visível no ledger | campo `excecao` de `operacao_criada` |
| Serviço comprometido | aceitar decisão do solicitante fora da exceção, ou executar só com ele | verificador independente | relatório do verificador |
| Insider sozinho (oficial) | cadastrar um aprovador fictício | cadastro governado (`endossos_insuficientes`) | bloqueio |
| Aprovador | reenviar ou reaproveitar uma aprovação | nonce, id da operação, audiência, janela | bloqueio |
| Aprovador de outra serventia | ocupar vaga titular | `serventia_nao_titular` | bloqueio |
| Servidor comprometido | pedir assinatura de um conteúdo diferente do exibido | CLI recalcula os hashes (`NÃO ASSINADO`) | nenhuma assinatura é produzida |
| Insider com acesso ao banco | trocar o valor aprovado em `solicitacoes` | execução (`conteudo_adulterado`) | bloqueio |
| Insider com acesso ao banco | mudar o ato em `registros` | decisão e execução (`alvo_alterado`) | bloqueio |
| Aplicação comprometida | apagar ou editar eventos | privilégios do papel `ref04_app` | erro do banco |
| Administrador do banco | apagar eventos | trigger | erro do banco |
| Superusuário | desligar o trigger e editar, remover ou reordenar eventos | verificador (hash, encadeamento, lacuna, assinatura) | relatório do verificador |
| Superusuário | apagar os últimos eventos | verificador com checkpoints (`truncamento`) | relatório do verificador |
| Quem controla o servidor | apagar os últimos eventos e o arquivo de checkpoints do servidor | verificador com a cópia da testemunha (`truncamento` e `presente na testemunha e ausente no servidor`) | relatório do verificador |
| Operador com escrita em `modelos/` | trocar o modelo | assinatura dos metadados e sha256 | modelo recusado, só o piso |
| Insider que conhece a IA | evitar a elevação mexendo em horário e volume | não é barrado; o nível nunca cai abaixo do piso | o efeito é medido no documento 7, seção 7.7 |
| Solicitante | manipular a finalidade ou a justificativa para baixar o nível | nem piso nem IA usam esses textos | efeito nulo por construção |

## 10.3 Riscos aceitos e limites declarados

**Riscos aceitos** (com teste que prova o comportamento atual):
- **Conluio com quórum completo.** Se todos os aprovadores exigidos agirem juntos, a operação é executada. O sistema garante que o processo foi cumprido, não que a decisão foi correta. O registrador externo no nível 3 aumenta o custo do conluio, mas não o elimina.
- **A mesma pessoa com dois cadastros.** O sistema distingue chaves, não pessoas.
- **Independência menor nas serventias pequenas.** Com a exceção de quórum, numa serventia que só tem oficial e substituto, o nível 2 é fechado por quem pede e por mais uma pessoa, e o nível 3 por quem pede, mais uma pessoa da serventia e o registrador externo. A regra "ninguém executa sozinho" continua valendo; o que se perde é uma aprovação independente de quem pede.
- **Elevação da IA nas serventias pequenas.** Quando a IA eleva do nível 1 para o 2 uma operação pedida pelo oficial numa serventia de duas pessoas, a exceção se aplica: entra a assinatura do próprio oficial, mas nenhuma pessoa a mais. A elevação para o nível 3 continua acrescentando o registrador externo.

**Limites da implementação:**
- **Janela de truncamento:** eventos depois do último checkpoint não estão protegidos contra truncamento. O checkpoint de término e o periódico reduzem a janela, mas não a zeram.
- **Onde ficam os checkpoints:** no servidor e numa testemunha, que representa outro domínio de confiança. Na PoC, a testemunha é um volume da mesma máquina, então o root do host ainda apaga as duas cópias; em produção, ela ficaria em outro servidor ou organização, sem mudar o código. A testemunha só guarda cópias: quem tem a chave privada do serviço ainda pode reescrever o ledger e assinar checkpoints novos para as duas. Uma testemunha com chave própria, que confere e coassina cada checkpoint (como os monitores do Certificate Transparency), é o próximo passo.
- **Chave do serviço em arquivo:** quem a obtém pode assinar eventos falsos. Sem HSM na PoC.
- **Carimbo de tempo do próprio serviço:** `registrado_em` vem do relógio do serviço; uma TSA RFC 3161 ficou como extensão.
- **Provas de consistência entre checkpoints** (RFC 6962) não foram implementadas: o verificador recalcula a árvore inteira.
- **Verificador e endossos:** as assinaturas dos endossos de cadastro não são conferidas pelo verificador independente.
- **Composição das serventias:** a exceção de quórum depende de quem está ativo na tabela de aprovadores, e a desativação de um aprovador não tem rota governada nem evento no ledger (é feita direto no banco). Por isso o verificador independente confere que o serviço respeitou a exceção registrada, mas não consegue refazer a elegibilidade. Uma serventia sem substituto, ou sem oficial, continua sem conseguir fechar o nível 2.
- **Expiração preguiçosa:** uma operação vencida só vira `expirada` na próxima tentativa de decidir ou executar.
- **Privacidade no ledger público:** caminhos indexados carregam o `id_pessoa` do REF; a finalidade é texto livre e vai no envelope (documento 6, seção 6.4).
- **Identidade:** JWT local, HS256, sem expiração; em produção, um provedor de identidade.
- **Federação simulada:** as serventias e os registradores externos são atributos e chaves dentro de um único serviço, sem consenso distribuído.
- **Escrita no REF:** só no registro local; o `ExecutorApiRef` não é atômico com o ledger e foi testado só com mock.
- **IA:** dados sintéticos de 3 atos; rótulo latente conhecido (circularidade); o desempenho medido não se transfere para operações reais.
- **Concorrência:** um advisory lock global serializa as escritas; adequado à PoC, gargalo numa implantação real.

## 10.4 Achado corrigido: alteração que mudava a classificação

Encontrado e corrigido em 07/11/2026, ao preparar esta documentação.

**O problema.** A alteração de conteúdo permitia trocar os campos de uma retificação sem recalcular a classificação, o nível nem as vagas. Uma OP-01 (naturalidade, nível 1) podia ser alterada para mudar `registrado.nome` (identidade, nível 2) e era executada com **uma** aprovação, quando o catálogo exige oficial e substituto. A alteração já zerava as aprovações e o aprovador via o novo conteúdo antes de assinar, mas a composição exigida pelo catálogo era contornada.

**A correção.** A alteração passou a exigir o mesmo conjunto de campos da criação (`alteracao_muda_campos`). Ela continua servindo para corrigir valores; mudar a natureza do pedido exige uma nova operação, classificada de novo.

**Por que campos fixos, e não "mesmo nível".** Comparar só o nível ainda deixaria trocar `naturalidade` por `hora_nascimento` (ambos dados não identificadores, de nível 1): o ledger ficaria com uma justificativa do quórum citando o campo errado, e os atributos da IA calculados na criação (`n_campos`, `tem_identidade`, `tem_filiacao`) não descreveriam mais o pedido. Fixar os campos mantém tudo o que `operacao_criada` registrou coerente com o que será executado.

**Cobertura.** Três testes em `tests/test_adversarial.py` (troca para nível maior, troca no mesmo nível, mesmos campos em outra ordem) e um item do catálogo de avaliação (`docs/metodologia-avaliacao.md`).
