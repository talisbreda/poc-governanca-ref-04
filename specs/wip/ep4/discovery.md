# Discovery: EP4, Consolidação e Avaliação
**Data:** 2026-11-06

## Problema
A EP3 entregou o núcleo funcionando: quórum por criticidade, aprovações Ed25519 vinculadas ao conteúdo, execução atômica, ledger com hash chain, Merkle, checkpoints assinados, verificador independente e classificador calibrado que só eleva o nível. Falta a **consolidação** exigida pela EP4: demonstrar que o conjunto funciona de ponta a ponta, medir o comportamento sob falha e sob ataque, analisar as métricas com método, comparar o planejado com o realizado e assumir as limitações em discussão crítica.

Lacunas concretas ao fim da EP3:
- os testes adversariais existem, mas não estão organizados como **metodologia de avaliação** com ameaça, controle esperado, teste e resultado;
- o RIA02 está definido de forma trivial (atributos declarados fora do vetor, efeito zero por construção) e não mede o ataque relevante, que é burlar os sinais calculados pelo sistema;
- o RF07 está parcial: as visões são JSON, sem visualização da cadeia, dos checkpoints e das provas;
- o relatório tem erros apontados na revisão (subconfiança do modelo, "gate de aprovação existente", `openapi.json` disponível) e ainda não cobre os itens obrigatórios da EP4;
- dívidas técnicas declaradas: compatibilidade com a política `piso-v1`, janela de truncamento após o último checkpoint, metadados do modelo sem assinatura;
- o snapshot real da API do REF continua bloqueado pela ausência do token no `.env`.

## Usuários e Benefício
- **Banca e professores:** evidência de que os controles resistem a ataques e falhas, não só ao caminho feliz. É o que separa um protótipo de uma avaliação.
- **Auditor:** visualização da cadeia, dos checkpoints e das provas de inclusão, com verificação independente do serviço.
- **Aprovadores e serventia:** confirmação de que um insider sozinho, um pedido replayado, um conteúdo alterado ou um banco adulterado não produzem execução indevida.
- **Aluno:** relatório final cumulativo com metodologia, resultados, comparação planejado versus realizado e discussão crítica, além de uma demo que mostra os controles em ação.

## Critério de Sucesso
| Bloco | Critério |
|---|---|
| Metodologia de avaliação | Documento com modelo de ameaça, catálogo de ataques e falhas, controle esperado, teste que cobre cada item e resultado observado |
| Testes de falha | 100% dos cenários injetados produzem o resultado esperado: bloqueio, detecção ou degradação declarada. Inclui adulteração direta no banco, truncamento, assinatura forjada, replay, expiração, concorrência, checkpoint corrompido, modelo corrompido e diretório de checkpoints indisponível |
| Testes adversariais | 0 execuções indevidas nos cenários de insider, conluio, autoaprovação, troca de conteúdo, troca de alvo, endosso forjado e cadastro fictício. Cada ataque com resultado e risco residual registrados |
| RIA02 | Cenários de manipulação dos sinais calculados (horário comercial, volume dividido entre colegas, submissão por outro escrevente) medidos quanto ao efeito na taxa de elevação e no nível final; 0 casos abaixo do piso; resultado e limitações em `evidencias/` |
| RIA03 | Análise completa do ganho sobre o piso para o modelo calibrado atual: acurácia, F1, Brier, ECE, precisão e recall das elevações, custo em aprovações e taxa de elevação; comparação com gradient boosting fica fora desta entrega |
| RF07 | Página HTML/SVG gerada por script a partir da exportação do ledger, mostrando a cadeia de eventos, os checkpoints, a raiz de Merkle, uma prova de inclusão e a visão de auditoria; nenhuma nova superfície de escrita na API |
| Robustez e limpeza | Checkpoints periódicos por tempo; `metadados.json` do modelo assinado pela chave do serviço; compatibilidade com `piso-v1` removida; suíte completa passando |
| Relatório e demo | Relatório cumulativo da EP4 em PDF, sem travessões, com solução e arquitetura finais, funcionamento completo, metodologia, testes e resultados, análise das métricas, falhas e ataques, limitações, discussão crítica, comparação planejado versus realizado e pendências. Demo com cena de IA e cena adversarial |
| Snapshot real | Tentativa documentada em `evidencias/`; se o token for disponibilizado durante a EP4, snapshot gerado e usado como evidência |

## Fora do Escopo
- **Comparação com gradient boosting (RIA03):** fica de fora nesta rodada, por decisão do aluno em 06/11. O RIA03 é fechado com a análise completa do modelo calibrado atual.
- **Verificador conferir assinaturas de endosso:** não entra nesta rodada. Fica declarado como limitação conhecida.
- **Ancorar OP-06 a OP-09 nos tipos reais do `openapi.json`:** não entra nesta rodada. O catálogo atual é mantido.
- **Interface web completa:** a visualização do RF07 é estática, gerada por script, sem frontend servido pela API.
- **Implementar OP-06 a OP-09:** continuam só no catálogo.
- **Mudar o desenho do corregedor antes da validação com o tutor:** a decisão fica registrada no relatório como controle proposto, com as alternativas.
- **Escrita na API real do REF, TSA RFC 3161, HSM, Keycloak, OPA, Temporal, federação real e consenso distribuído.**
- **Validade jurídica, conclusão de fraude ou substituição da supervisão humana.**

## Riscos e Dependências
- **Prazo curto:** 15/11 é o vencimento derivado (confirmar no Moodle) e 17/11 é a apresentação de consolidação. O relatório e a demo são os últimos blocos e não podem cair. A ordem é: avaliação, RIA02, RF07, limpeza técnica, relatório e demo.
- **Token do REF ausente:** o snapshot real depende de `REF_API_TOKEN` e `REF_API_URL` no `.env`. Sem eles, a tentativa é documentada e a pendência segue declarada. O aluno informou que fornece o token quando necessário.
- **RIA02 pode mostrar efeito pequeno:** como o classificador só eleva e nunca reduz abaixo do piso, o atacante consegue no máximo evitar elevações, não violar o piso. O resultado precisa ser escrito nesses termos, sem prometer detecção que o desenho não tem.
- **Remoção da compatibilidade com `piso-v1`:** mexe em `operacao.py`, `servico.py` e no teste de ledger misto. Nenhum dado real foi produzido sob a v1, então a remoção é segura, mas precisa de um commit isolado e da suíte inteira passando.
- **Checkpoints periódicos:** podem aumentar o custo por operação e criar arquivos com dono root no host. A emissão deve ser barata e não bloquear a operação.
- **Assinatura dos metadados do modelo:** exige mudar o formato de `metadados.json` e o carregamento no serviço, com compatibilidade de leitura do formato antigo ou regeneração do modelo.
- **Template do Moodle ainda desconhecido:** o relatório segue o formato da EP1 até o template ser obtido. Confirmar antes de gerar o PDF final.
- **Validação do corregedor com o tutor:** pendente. Se o tutor recusar o controle, a mudança fica em `vagas_do_nivel()`, no bootstrap e nos testes de independência. Não é bloqueante para a EP4, mas precisa estar declarada.
- **Dados sintéticos:** os resultados de IA e de custo não generalizam para produção. A discussão crítica precisa separar "o mecanismo funciona" de "o risco é real".
- **Relógio e ambiente:** a latência é medida em processo, sem rede. O carimbo de tempo é do próprio serviço. As duas limitações continuam declaradas.

## Decisões desta rodada (06/11)
1. **RIA02:** medir a manipulação dos sinais calculados, com cenários de horário comercial, divisão de volume entre colegas e submissão por outro escrevente. O efeito dos atributos declarados continua documentado como zero por construção.
2. **RF07:** página HTML/SVG estática gerada por script a partir da exportação do ledger.
3. **Pendências técnicas incluídas:** checkpoints periódicos, assinatura dos metadados do modelo e remoção da compatibilidade com `piso-v1`.
4. **Snapshot real:** fazer o que for possível sem o token e documentar a tentativa. O aluno fornece o token quando necessário.
5. **Fora desta rodada:** gradient boosting, verificação de assinaturas de endosso pelo verificador e ancoragem do catálogo no `openapi.json`.

## Notas para relatório e apresentações
- A EP4 não é uma feature nova: é a **consolidação e a avaliação** do que já existe. O texto do relatório deve tratar o sistema como uma versão final, sem narrativa de versões antigas da política.
- O ponto mais forte para a banca é a avaliação adversarial organizada por ameaça: para cada ataque, qual controle deveria responder, qual teste prova isso e qual é o risco residual.
- O ponto mais frágil continua sendo a circularidade da IA: o classificador aprende uma função latente que nós mesmos definimos. O F1 alto prova que o mecanismo é treinável, calibrado e explicável, não que horário ou volume indiquem risco no mundo real.
- O corregedor de nível 3 é um controle proposto, mais forte que o mínimo legal (art. 110 da Lei 6.015/73) e sem exigir mudança no REF. A ressalva precisa aparecer no relatório e nos slides.
- A visualização do RF07 deve ser útil para o auditor, não apenas decorativa: mostrar o encadeamento, o checkpoint que ancora o trecho e a prova que liga um evento à raiz.
