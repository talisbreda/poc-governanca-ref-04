# Spec Funcional: Testemunha de checkpoints
**Versão:** 1.0
**Status:** done
**Discovery:** specs/done/testemunha-checkpoints/discovery.md

## Contexto
Os checkpoints assinados da raiz de Merkle são a única defesa contra o truncamento do ledger, ou seja, a remoção dos últimos eventos. Hoje eles ficam num único arquivo, no mesmo servidor que o banco e a chave do serviço. Quem controla o servidor pode apagar os últimos eventos e também o arquivo de checkpoints, e a verificação não percebe nada. O tutor pediu, no feedback da EP3, para reduzir as limitações dos checkpoints.

A feature acrescenta uma **testemunha**: um segundo destino, configurável e separado do servidor, que recebe uma cópia de cada checkpoint emitido. O auditor obtém essa cópia direto da testemunha, não pela API, e o verificador a usa como segunda fonte.

## Usuários e Benefício
- **Auditor externo:** detecta o truncamento mesmo quando o arquivo de checkpoints do servidor foi apagado ou reescrito, e vê quando as duas cópias divergem.
- **Operador da implantação:** liga a testemunha com uma variável de ambiente e escolhe onde ela fica. Na PoC, é um volume separado; em produção, seria outro servidor ou organização.
- **Aprovadores e solicitantes:** nenhuma mudança.

## Comportamento Esperado

**Fluxo 1: emissão com testemunha**
DADO o serviço com a testemunha configurada
QUANDO um checkpoint é emitido, seja ao fim de uma operação, pelo agendador periódico ou sob demanda
ENTÃO o mesmo checkpoint, com os mesmos bytes, é acrescentado ao arquivo do servidor e ao arquivo da testemunha

**Fluxo 2: truncamento com o arquivo do servidor apagado**
DADO um ledger com checkpoints emitidos nos dois destinos
QUANDO um superusuário apaga os últimos eventos do ledger e também o arquivo de checkpoints do servidor
ENTÃO a verificação só com o ledger e o arquivo do servidor não detecta nada (é o limite atual)
E a verificação com a cópia da testemunha aponta o truncamento

**Fluxo 3: checkpoint sumido do servidor**
DADO as duas cópias de checkpoints
QUANDO a cópia do servidor não tem um checkpoint que a testemunha tem, ou tem uma raiz diferente para o mesmo tamanho
ENTÃO o verificador aponta um problema de divergência, e a verificação não é íntegra

**Fluxo 4: testemunha atrasada ou indisponível**
DADO a testemunha indisponível no momento da emissão (pasta sem permissão, disco cheio)
QUANDO um checkpoint é emitido
ENTÃO a operação conclui normalmente, o checkpoint é gravado no servidor e a falha da testemunha fica no log com o diretório
E, na verificação, os checkpoints que faltam na testemunha aparecem como **aviso**, sem tornar a verificação não íntegra, porque a cópia do servidor continua válida

**Fluxo 5: sem testemunha configurada**
DADO o serviço sem a testemunha configurada
QUANDO checkpoints são emitidos e verificados
ENTÃO tudo funciona como antes desta feature

**Fluxo 6: demonstração**
DADO a demo automática ou a demo ao vivo
QUANDO a cena do ledger chega ao truncamento
ENTÃO o superusuário apaga os últimos eventos e o arquivo de checkpoints do servidor, a verificação com o servidor passa como íntegra e a verificação com a testemunha aponta o truncamento

## Contrato de Interface
- **Configuração do serviço:** `REF04_DIR_TESTEMUNHA`, um diretório. Se a variável não estiver definida ou estiver vazia, não há testemunha.
- **Verificador (CLI):** a nova opção `--testemunha ARQUIVO` recebe os checkpoints da testemunha (JSON Lines), além das opções atuais `--checkpoints` e `--prova`.
- **Saída do verificador:**
  - a linha de resumo informa quantos checkpoints vieram de cada fonte;
  - os **problemas** incluem os já existentes e:
    - `checkpoint de N eventos presente na testemunha e ausente no servidor`;
    - `checkpoint de N eventos com raiz diferente no servidor e na testemunha`;
  - os **avisos**, que não alteram o resultado, incluem `checkpoint de N eventos ausente na testemunha`.
- **API:** nenhuma mudança. A exportação pública e `GET /ledger/checkpoints` continuam trazendo só a cópia do servidor.
- **Erros tratados:**
  - falha ao gravar na testemunha: log de erro e a operação segue;
  - falha ao gravar no servidor: o comportamento atual (log no checkpoint de término, erro no checkpoint sob demanda), com a testemunha ainda recebendo a cópia.

## Casos de Borda
- [ ] Testemunha vazia (configurada depois de o ledger já ter checkpoints): os checkpoints antigos aparecem como aviso, não como problema.
- [ ] Mesmo checkpoint gravado duas vezes numa das cópias: não é divergência.
- [ ] Checkpoint presente só na testemunha, mas com assinatura inválida: aparece como problema de assinatura, como já acontece com os do servidor.
- [ ] Prova de inclusão: vale com um checkpoint autêntico de qualquer das duas fontes.
- [ ] Checkpoint periódico: a decisão de emitir continua baseada na cópia do servidor; a testemunha recebe o que for emitido.
- [ ] Testemunha e servidor apontando para o mesmo diretório: configuração inválida; o serviço registra um aviso no log e sobe sem testemunha.

## Critérios de Aceite
- [ ] AC-01: Com a testemunha configurada, todo checkpoint emitido (ao fim de operação, periódico ou sob demanda) aparece idêntico nos dois arquivos.
- [ ] AC-02: Com o arquivo de checkpoints do servidor apagado e os últimos eventos removidos, o verificador com `--testemunha` aponta o truncamento; sem `--testemunha`, a mesma verificação passa.
- [ ] AC-03: Um checkpoint que está na testemunha e falta no servidor, ou que tem raiz diferente nas duas cópias, torna a verificação não íntegra, com a mensagem de divergência.
- [ ] AC-04: Checkpoints que faltam só na testemunha aparecem como aviso, e a verificação continua íntegra.
- [ ] AC-05: Com a testemunha indisponível, a operação conclui, o checkpoint fica no servidor e a falha é registrada em log.
- [ ] AC-06: Sem `REF04_DIR_TESTEMUNHA`, o comportamento é o atual, e a suíte existente passa sem alterações de expectativa.
- [ ] AC-07: A demo automática e os atalhos da demo ao vivo mostram o truncamento passando com o arquivo do servidor e sendo detectado com a testemunha. O `reiniciar` apaga também a testemunha.
- [ ] AC-08: O catálogo de avaliação ganha os itens da testemunha (ataque com o arquivo do servidor apagado e falha de testemunha indisponível). A documentação, o relatório e as evidências descrevem a testemunha e o novo limite: na PoC, as duas cópias ficam na mesma máquina.

## Fora do Escopo
- Testemunha como serviço próprio, com chave que confere e coassina os checkpoints.
- Testemunha em outro servidor ou rede de verdade (na PoC, um volume na mesma máquina).
- Mais de uma testemunha, consenso entre testemunhas.
- Proteção contra quem tem a chave do serviço.
- Mudanças no fluxo de aprovação, no ledger, na API e na página de visualização.
- TSA e HSM.

## Dúvidas em Aberto
Nenhuma que bloqueie. Duas decisões estão propostas acima e podem ser revistas:
1. **Aviso, e não problema, para checkpoint ausente só na testemunha.** O motivo é que a testemunha indisponível não deve fazer um ledger íntegro parecer adulterado. Já o checkpoint ausente no servidor é problema, porque é o rastro do ataque.
2. **Checkpoint periódico decidido pela cópia do servidor.** A testemunha não é consultada pelo serviço, só recebe as cópias. Assim, o serviço nunca depende de ler a testemunha.

## Como foi implementado
Implementado em 08/11/2026, seguindo as decisões D1 a D7 da spec técnica, sem commit (entra no commit final da EP4).

- **Repositório composto:** `checkpoints.RepositorioComTestemunha` grava cada checkpoint no servidor e na testemunha, com os mesmos bytes e sob uma trava própria. Uma falha na testemunha vai para o log; uma falha no servidor é relançada depois da cópia na testemunha. A deduplicação e as leituras usam só o servidor.
- **Configuração:** `api.repositorio_de_checkpoints(env)` liga a testemunha por `REF04_DIR_TESTEMUNHA` e a ignora, com aviso no log, se ela apontar para o diretório do servidor. No Compose, o volume é `./testemunha`, ligado por padrão; a variável usa `${REF04_DIR_TESTEMUNHA-testemunha}`, sem os dois-pontos, para que o valor vazio desligue a testemunha.
- **Verificador:** `Relatorio.avisos`, `unir_fontes`, `comparar_testemunha` e a opção `--testemunha`. Checkpoint presente só na testemunha ou com outra raiz é problema; ausente só na testemunha é aviso.
- **Demos:**
  - automática: na cena 9, o superusuário apaga o arquivo de checkpoints do servidor, a API passa a dizer íntegro, e a testemunha revela o truncamento;
  - ao vivo: atalhos `insider_apaga_checkpoints` e `verificar_sem_testemunha`, e o `reiniciar` apaga também a testemunha.
- **Avaliação:** itens A-23 e F-22 no catálogo, que passou a ter 48 itens (45 passaram, 3 riscos aceitos). A suíte tem 313 testes.

Desvios e acréscimos em relação às specs:
- A página da cadeia da demo e o atalho `visualizar_demo` passaram a ler a cópia da testemunha, porque a cena 9 apaga o arquivo do servidor. As duas cópias são idênticas.
- Para o relatório continuar com 10 páginas, alguns trechos foram encurtados, e a linha de próximas etapas saiu da seção 18.
- O AC-07 (demos) foi verificado à mão, de ponta a ponta, sem teste automatizado da cena 9. O checkpoint sob demanda usa o mesmo caminho do checkpoint de término, que é testado, mas não tem teste próprio.
