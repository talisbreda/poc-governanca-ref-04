# Discovery: Exceção de quórum para serventias pequenas
**Data:** 2026-11-08

> **Status:** o tutor ainda não respondeu. Em 08/11/2026 decidimos seguir com o critério recomendado, **por vaga impossível**, que ainda pode mudar depois da resposta dele.

## Problema
O catálogo de operações críticas exige aprovadores de papéis distintos da serventia dona do ato. O nível 2 exige o oficial e um substituto. O nível 3 exige o oficial, um substituto e o corregedor. Quem pede a operação nunca pode aprová-la.

Segundo o tutor, a grande maioria das serventias tem só duas pessoas: o oficial e o substituto. Nelas, quando um dos dois pede uma operação de nível 2 ou 3, a vaga do próprio papel fica sem ninguém que possa ocupá-la, e a operação nunca alcança o quórum. O mesmo acontece em qualquer serventia quando o pedido parte do oficial, porque cada serventia tem um único oficial.

A feature proposta é uma exceção controlada: o pedido, assinado pelo solicitante, passa a ocupar a vaga do próprio papel. Mesmo assim, continua obrigatória a aprovação de ao menos uma pessoa diferente do solicitante, e o nível 1 nunca pode ser autoaprovado.

**Critério de elegibilidade escolhido: vaga impossível.** A exceção vale quando, na criação da operação, a vaga do papel do solicitante não pode ser ocupada por mais ninguém, isto é, quando a serventia dona do ato não tem outro aprovador ativo com o mesmo papel. O critério não depende do tamanho da serventia. Ele cobre a serventia de 2 pessoas e também o oficial que pede numa serventia maior, porque cada serventia tem um único oficial.

## Usuários e Benefício
**Quem usa:**
- oficiais e substitutos de serventias pequenas, como solicitantes e como aprovadores;
- o corregedor, que continua sendo a terceira pessoa no nível 3;
- auditores, que precisam ver no ledger quando a exceção foi aplicada.

**Benefício:**
- a governança passa a funcionar na realidade da maioria das serventias, sem travar as operações de nível 2 e 3;
- a garantia central se mantém: nenhuma operação é executada pela decisão de uma pessoa só;
- a exceção é decidida na criação da operação, fica gravada no ledger e pode ser verificada, então não há como usá-la sem deixar rastro;
- na PoC, a exceção responde a uma objeção prática de viabilidade do desenho, levantada pelo próprio tutor.

## Critério de Sucesso
1. Numa serventia que só tem oficial e substituto:
   - uma operação de nível 2 pedida pelo oficial é executada com a aprovação do substituto;
   - uma de nível 3 é executada com a aprovação do substituto e do corregedor;
   - o mesmo vale, com os papéis trocados, quando quem pede é o substituto.
2. Quando existe outra pessoa ativa apta a ocupar a vaga do papel do solicitante (por exemplo, um segundo substituto quando o pedido parte de um substituto), as regras atuais continuam valendo e a exceção não se aplica.
3. Quando o pedido parte de um escrevente, a exceção nunca se aplica, porque nenhuma vaga aceita esse papel.
4. Nenhuma operação de nível 1 é executada só com o pedido do solicitante.
5. Nenhuma operação é executada sem a aprovação de ao menos uma pessoa diferente do solicitante.
6. O evento `operacao_criada` registra se a exceção foi aplicada e por qual motivo. Essa decisão fica fixa durante toda a vida da operação e não muda se a composição da serventia mudar depois.
7. O pedido que ocupa a vaga é assinado com a chave do solicitante, e o verificador independente confere essa assinatura.
8. Os testes adversariais cobrem, no mínimo:
   - o uso da exceção numa serventia que não se qualifica;
   - a autoaprovação no nível 1;
   - o cadastro ou a desativação de alguém para abrir ou fechar a exceção.
9. A suíte atual continua passando, e o catálogo de avaliação (`docs/metodologia-avaliacao.md`) ganha os itens novos.

## Fora do Escopo
- **Implementação antes da decisão do tutor.** Nesta etapa só se documenta; as specs e o plano ficam aguardando.
- **Mudança na composição das vagas do catálogo.** A exceção muda apenas quem pode ocupar uma vaga que já existe.
- **Mudança no papel do corregedor no nível 3.** Esse ponto também depende da validação com o tutor.
- **Autoaprovação no nível 1**, assim como qualquer forma de execução com uma pessoa só.
- **Rota governada para desativar aprovadores.** É uma lacuna relacionada, tratada como item separado; aqui só se registra o risco.
- **Composição real das serventias** obtida do REF ou do CNJ. Na PoC, o tamanho da serventia é o que está na tabela `aprovadores`.
- **Validade jurídica da exceção** perante as normas da corregedoria.
- **Serventia sem um dos dois papéis.** Se a serventia não tem substituto (ou não tem oficial), a vaga desse papel continua impossível. A exceção cobre só a vaga do papel do próprio solicitante.
- **Cadastro de aprovador.** O cadastro é autorizado por endossos, não por um pedido assinado, e a exceção não se aplica a ele. Repor o substituto de uma serventia que ficou só com o oficial continua travado e fica registrado como limitação.
- **Operações de reconhecimento de paternidade, prenome e gênero, divórcio e certidão com dados restritos.** Estão classificadas no catálogo, mas não foram implementadas.

## Riscos e Dependências
**Dependências**
- A confirmação do tutor. Seguimos com o critério **por vaga impossível**. Se ele preferir o critério **por tamanho** (só serventias de 2 pessoas) ou recusar a exceção, a spec e o plano mudam.

**Riscos**
- **Manipulação da composição da serventia.** Alguém pode ativar a exceção desativando o escrevente ou um segundo substituto antes de pedir. Hoje a desativação de aprovadores só se faz por SQL direto, sem governança e sem evento no ledger.
  - Mitigação: decidir a exceção na criação, gravar a composição considerada e documentar o risco.
- **Quórum efetivo menor.** No nível 2, sobra só uma aprovação além do solicitante, e a independência entre quem pede e quem aprova diminui. Isso precisa constar em `docs/funcionamento/10-garantias-e-limites.md`.
- **A assinatura do pedido vira prova.** Hoje o pedido é autenticado só pelo token JWT. Para ocupar uma vaga, o solicitante precisa assiná-lo com a própria chave Ed25519, o que muda a CLI, o envelope e o verificador.
- **Alteração de conteúdo.** Se o pedido assinado ocupa uma vaga, alterar o conteúdo precisa invalidar também essa assinatura; o solicitante assina de novo.
- **Coerência com a IA.** Quando o classificador eleva uma operação de nível 1 para 2, a exceção pode passar a se aplicar. Esse comportamento precisa ser definido.

**Restrições técnicas**
- O ledger é append-only e a política é versionada. A exceção exige uma nova versão da política, registrada em `operacao_criada`.
- O verificador precisa reconstruir a decisão da exceção só a partir do ledger, sem consultar o banco.
- Prazo: o template do relatório no Moodle sai até 12/11, e o relatório da etapa atual continua com prioridade.
