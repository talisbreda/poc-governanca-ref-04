# Discovery: Testemunha de checkpoints
**Data:** 08/11/2026

## Problema
Os checkpoints assinados ficam num único arquivo (`checkpoints/checkpoints.jsonl`), no mesmo servidor que o banco e a chave do serviço. Um atacante com controle do servidor pode apagar os últimos eventos do ledger e também o arquivo de checkpoints, e o truncamento passa sem ser detectado. No feedback da EP3, o tutor pediu para reduzir as limitações dos checkpoints.

A feature acrescenta uma **testemunha**: um segundo destino, só de acréscimo, num volume separado, que simula outro domínio de confiança e recebe uma cópia de cada checkpoint emitido. O verificador independente passa a aceitar as duas fontes e aponta quando uma cópia tem checkpoints que a outra perdeu.

## Usuários e Benefício
- **Auditor externo** (principal): detecta o truncamento do ledger mesmo que o arquivo de checkpoints do servidor tenha sido apagado ou reescrito. Também vê quando as duas cópias divergem, o que já é sinal de adulteração.
- **Operador da implantação:** configura onde fica a testemunha. Na PoC é uma pasta num volume separado; em produção seria outro servidor ou outra organização, sem mudar o código.
- **Avaliação da disciplina:** responde ao feedback do tutor e transforma o risco residual "checkpoints no mesmo servidor" numa arquitetura demonstrada. O que resta passa a ser uma questão de implantação, não de desenho.

Aprovadores e solicitantes não percebem mudança: o fluxo de aprovação e execução continua igual.

## Critério de Sucesso
1. **Gravação dupla:** cada checkpoint emitido vai para os dois destinos, seja ao fim de uma operação, a cada 300 segundos ou sob demanda. As duas cópias são idênticas, byte a byte.
2. **Ataque coberto:** um superusuário apaga os últimos eventos do ledger e também o arquivo de checkpoints do servidor; o verificador, usando a cópia da testemunha, aponta o truncamento.
3. **Divergência apontada:** se uma cópia tem checkpoints que a outra não tem, ou se um checkpoint de mesmo tamanho tem raiz diferente nas duas, o verificador indica a divergência.
4. **Disponibilidade preservada:** se a testemunha estiver indisponível, a operação conclui do mesmo jeito, como já acontece quando falha o checkpoint principal. O serviço registra a falha em log, sem travar.
5. **Configuração opcional:** sem testemunha configurada, tudo funciona como antes, e a suíte atual continua passando.
6. **Evidência:** o catálogo de avaliação ganha o ataque novo, com status "passou". A demo automática e a demo ao vivo mostram a testemunha detectando o truncamento. O relatório e a documentação descrevem o novo limite: na PoC, as duas pastas ficam na mesma máquina.

## Fora do Escopo
- Testemunha como serviço próprio, com chave própria que confere e coassina os checkpoints, no estilo das testemunhas do Certificate Transparency. Fica como próximo passo no relatório.
- Testemunha em outro servidor ou rede de verdade. Na PoC ela é um volume separado na mesma máquina, e o root do host ainda apaga as duas cópias; esse limite fica declarado.
- Mais de uma testemunha, com consenso ou quórum entre elas.
- Proteção contra quem tem a chave do serviço, que pode assinar checkpoints falsos e gravá-los nas duas cópias. A testemunha simples só guarda as cópias, sem assinar nada.
- Mudança no fluxo de aprovação, no ledger ou na API, a não ser que seja necessária para listar ou exportar os checkpoints.
- Carimbo de tempo externo (TSA) e HSM.

## Riscos e Dependências
- **Origem da cópia da testemunha:** o auditor a obtém direto do volume da testemunha, nunca pela API do serviço; um servidor comprometido poderia mentir nas duas. A exportação pública continua trazendo só os checkpoints do servidor, e o verificador recebe a testemunha como segunda fonte, à parte.
- **Permissões no host:** o container cria a pasta da testemunha como root, como já acontece com `checkpoints/`. O `reiniciar` da demo ao vivo precisa apagar as duas pastas pelo container; senão, volta o falso truncamento corrigido em 08/11.
- **Gravação em dois destinos sem transação comum:** o checkpoint pode chegar a um destino e falhar no outro. Isso é tratado como divergência legítima, apontada pelo verificador, e não trava a operação. O agendador periódico e a deduplicação (`gravar_se_novo`) precisam valer para os dois destinos.
- **Compatibilidade:** sem `REF04_DIR_TESTEMUNHA`, o comportamento é o atual. Isso evita mexer em testes e na demo que não usam a testemunha.
- **Evidências e relatório:** suíte, avaliação, demo, página da cadeia e PDF precisam ser gerados de novo. O relatório tem 10 páginas, e a mudança precisa caber sem estourar muito.
- **Prazo:** a entrega da EP4 é em 15/11, e o commit final (TASK-48 da EP4) espera esta feature.
- **Sem dependência nova:** só Python, como hoje.
