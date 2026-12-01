# Discovery: Painel web
**Data:** 2026-11-14

## Problema
Tudo o que a PoC faz hoje passa pelo terminal: a CLI do aprovador, os atalhos de `scripts/ao_vivo.sh`, o verificador e a demo automática, que só imprime texto. Para usar e apresentar o projeto, falta uma interface em que cada papel da serventia apareça numa tela própria e em que as etapas fiquem visíveis.

## Usuários e Benefício
O aluno, na apresentação e nos testes manuais, e quem avalia a PoC. Com o painel, a pessoa pede uma operação como escrevente, aprova como oficial, substituto ou corregedor, vê vagas, hashes, IA e ledger de cada operação, e roda a demo passo a passo ou inteira, sem montar comandos.

## Critério de Sucesso
- Toda funcionalidade hoje feita pela CLI e pelos atalhos ao vivo tem um botão: pedir, revisar, aprovar, recusar, alterar, executar, endossar, cadastrar, checkpoint, exportar, verificar, prova, visualizar.
- Os 66 passos das 9 cenas da demo podem ser executados um a um, e cada um tem o equivalente manual nas telas.
- O modo automático executa a demo inteira dentro da interface e chega aos mesmos resultados de `evidencias/demo_ep4.txt` (48 eventos, 5 checkpoints, truncamento detectado pela testemunha).

## Fora do Escopo
- Login real e uso multiusuário: o painel simula todas as pessoas numa máquina só.
- Substituir a CLI, a API ou a demo automática, que continuam como estão.
- Publicar o painel em rede ou no Compose.

## Riscos e Dependências
- O painel precisa guardar as chaves privadas de todas as pessoas simuladas e usar a credencial de administrador do banco (insider). Isso contradiz o desenho real, em que a chave fica na máquina do aprovador; o painel deixa isso explícito e escuta só em 127.0.0.1.
- A cena de IA depende do modelo preparado (`scripts/preparar_modelo.py`).
- Requer o Postgres do Compose no ar.
