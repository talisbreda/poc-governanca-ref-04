# Spec Funcional: Painel web
**Versão:** 1.0
**Status:** em avaliação (implementada sem aprovação prévia, a pedido do Talis, que avalia as decisões no fim)
**Discovery:** specs/wip/painel-web/discovery.md

## Contexto
Interface web local para operar a PoC pelos papéis da serventia, atacar como insider, auditar o ledger e rodar a demo, passo a passo ou inteira.

## Usuários e Benefício
Ver discovery: apresentação e uso manual da PoC sem terminal.

## Comportamento Esperado

**Fluxo: pedir como escrevente**
DADO o painel aberto na tela da Carla
QUANDO ela escolhe ato, campo e valor novo e clica em "Criar solicitação"
ENTÃO a operação é criada pela rota `POST /operacoes` com o token da Carla, o registro de atividades mostra a requisição, a resposta e o evento `operacao_criada`, e o detalhe da operação abre com nível, vagas e regras.

**Fluxo: aprovar como oficial, substituto ou corregedor**
DADO uma operação pendente para a pessoa (ela cabe numa vaga livre)
QUANDO a pessoa clica em "Aprovar"
ENTÃO o painel baixa a operação com o token dela, confere os hashes localmente, assina o envelope com a chave dela e envia a decisão; se os hashes não conferem, nada é assinado nem enviado.

**Fluxo: tentar o que o gateway proíbe**
DADO qualquer pessoa em qualquer operação
QUANDO ela tenta uma ação que a regra barra (aprovar o próprio pedido, executar antes do quórum, aprovar uma versão antiga)
ENTÃO o painel envia mesmo assim e mostra o bloqueio do gateway e o evento `tentativa_bloqueada`. Os botões não filtram nada.

**Fluxo: roteiro da demo**
DADO a tela "Roteiro da demo"
QUANDO o usuário executa um passo, o próximo passo ou a demo completa em modo automático
ENTÃO cada passo chama a mesma ação de um botão das outras telas, mostra onde fazê-lo à mão e compara o resultado com o esperado; o modo automático reinicia o ambiente, roda os 66 passos com o intervalo escolhido e pode ser pausado, retomado ou parado.

**Fluxo: insider e auditoria**
DADO as telas "Insider" e "Auditoria pública"
QUANDO o usuário troca um valor no banco, reenvia uma aprovação, tenta DELETE, trunca o ledger ou apaga o arquivo de checkpoints do servidor, e depois verifica
ENTÃO o efeito aparece na execução ou nas verificações (API, verificador independente com e sem a testemunha), e a página da cadeia pode ser aberta.

## Contrato de Interface
- Página única em `/`, rotas JSON em `/api/*` (estado, catálogo, operações por pessoa, ledger, visualização, ações, roteiro, preparo do modelo).
- Ação: `POST /api/acoes/{nome}` com os parâmetros em JSON; devolve a linha do registro de atividades (`resultado`: ok, bloqueado, erro ou info; `desfecho`: estado ou motivo; requisição, resposta, eventos novos).
- Erros tratados: ação ou parâmetro desconhecido (400); ação manual com a demo automática rodando (409); pessoa sem acesso à operação (linha "NEGADO", sem chamar mais nada); modelo ausente (a cena de IA fica "pulada").

## Casos de Borda
- [x] Passo do roteiro que depende de operação de passo anterior não executado: erro que indica o passo de origem.
- [x] Resultado diferente do esperado (por ação manual no meio): passo marcado como "divergente", com o obtido.
- [x] Reiniciar o ambiente no meio: navegador descarta o registro antigo (versão do ambiente).
- [x] Pessoa cadastrada pelo painel passa a existir como persona, com a chave que gerou.
- [x] Modelo ausente: botão de preparo; cena de IA pulada no automático.

## Critérios de Aceite
- [x] AC-01: a escrevente pede retificação ou cancelamento pela tela dela, com o token dela.
- [x] AC-02: oficial, substituto e corregedor veem as pendências e aprovam ou recusam com assinatura feita depois da conferência local dos hashes.
- [x] AC-03: o detalhe da operação mostra estado, níveis, vagas e ocupantes, regras, IA, hashes, conferência local e a linha do tempo do ledger.
- [x] AC-04: cada um dos 66 passos da demo pode ser executado individualmente, e cada passo indica a ação manual equivalente nas telas.
- [x] AC-05: o modo automático roda a demo inteira na interface, com intervalo ajustável, pausa, retomada e parada, e bloqueia ações manuais enquanto roda sem pausa.
- [x] AC-06: as ações de insider e de auditoria da cena 9 existem como botões, e a testemunha revela o truncamento quando o arquivo do servidor some.
- [x] AC-07: o registro de atividades mostra, para cada ação, quem agiu, a requisição, a resposta e os eventos que entraram no ledger.

## Fora do Escopo
Ver discovery.

## Dúvidas em Aberto
Nenhuma bloqueante; as decisões tomadas sem consulta estão em `02-spec-tech.md`, seção "Decisões para avaliação".
