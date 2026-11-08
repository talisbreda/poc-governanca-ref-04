# Plano: Testemunha de checkpoints
**Spec funcional:** specs/done/testemunha-checkpoints/01-spec-functional.md
**Spec técnica:** specs/done/testemunha-checkpoints/02-spec-tech.md
**Status:** ready

> Sem commits durante o build, a pedido do Talis: tudo entra no commit final da EP4 (TASK-48 do plano da EP4).

## Tarefas

### Checkpoints e configuração

- [x] TASK-01: Criar `checkpoints.RepositorioComTestemunha` (gravar nos dois destinos, falha da testemunha em log, falha do principal relançada depois da tentativa na testemunha, `gravar_se_novo` decidido pelo principal, leituras só do principal, trava própria)
  - Spec ref: AC-01, AC-05; D1
  - Done quando: testes de unidade em `tests/test_testemunha.py` cobrem os casos abaixo:
    - cópias idênticas byte a byte;
    - testemunha indisponível: o principal é gravado e há log;
    - principal indisponível: a testemunha recebe a cópia e o erro sobe;
    - deduplicação;
    - `listar` e `ultimo` vêm do principal.

- [x] TASK-02: Criar `api.repositorio_de_checkpoints(env)` e usá-la em `criar_app_env`; ajustar a anotação de tipo em `Servico`
  - Spec ref: AC-06; D2
  - Done quando: há testes para três configurações:
    - sem a variável ou com valor vazio: `Repositorio` simples;
    - com testemunha: repositório composto;
    - com o mesmo diretório nas duas variáveis: aviso no log e repositório simples.

- [x] TASK-03: Testes de integração com o serviço: checkpoint de término e periódico com testemunha; operação concluída com a testemunha indisponível
  - Spec ref: AC-01, AC-05, AC-06
  - Done quando:
    - uma execução e uma emissão periódica deixam os dois arquivos iguais;
    - com a testemunha apontando para um arquivo (diretório impossível), a operação chega a `executada` e o checkpoint fica no servidor;
    - a suíte completa passa.

### Verificador independente

- [x] TASK-04: Acrescentar `avisos` ao `Relatorio`, `comparar_testemunha` e o parâmetro `testemunha` em `verificar_cadeia`; truncamento, assinatura e prova sobre a união das fontes
  - Spec ref: AC-02, AC-03, AC-04; D3
  - Done quando: há testes para:
    - truncamento com o arquivo do servidor apagado: detectado só com a testemunha;
    - checkpoint ausente no servidor: problema;
    - raiz diferente: problema;
    - ausente só na testemunha: aviso, com a verificação íntegra;
    - checkpoint repetido numa cópia: sem divergência;
    - assinatura inválida só na testemunha: problema;
    - prova validada por um checkpoint da testemunha.

- [x] TASK-05: Opção `--testemunha` na CLI do verificador, com o resumo por fonte e os avisos impressos
  - Spec ref: AC-02, AC-04; D3
  - Done quando: um teste da CLI confere a linha de resumo, a impressão de `aviso:` e o código de saída (0 com aviso, 1 com truncamento).

### Implantação e demos

- [x] TASK-06: `docker-compose.yml` (volume e variável), `.env.example` e `.gitignore`
  - Spec ref: AC-07; D4
  - Done quando:
    - `docker compose config` mostra o volume e a variável;
    - `testemunha/` está ignorada;
    - depois de `reiniciar`, uma operação ao vivo grava checkpoints nos dois arquivos.
  - Nota: o Compose usa `${REF04_DIR_TESTEMUNHA-testemunha}`, sem os dois-pontos, para que o valor vazio desligue a testemunha, como diz o `.env.example`

- [x] TASK-07: Demo automática: testemunha em `exportado/testemunha_demo/` e cena 9 com o arquivo do servidor apagado e a verificação com e sem a testemunha
  - Spec ref: AC-07; D5
  - Done quando:
    - a saída mostra a verificação íntegra só com o servidor e o truncamento detectado com a testemunha;
    - `tests/test_demo.py` passa;
    - `exportado/ledger_demo.json` continua sendo gravado antes do truncamento.
  - Nota: a página da cadeia e o atalho `visualizar_demo` passaram a ler a cópia da testemunha (`exportado/testemunha_demo/`), porque a cena 9 apaga o arquivo do servidor; as cópias são idênticas. A demo continua com 48 eventos

- [x] TASK-08: `scripts/ao_vivo.sh`: `reiniciar` limpa a testemunha; atalhos `insider_apaga_checkpoints` e `verificar_sem_testemunha`; `verificar` usa a testemunha quando existe
  - Spec ref: AC-07; D6
  - Done quando: o caminho ao vivo testado de ponta a ponta mostra:
    - o truncamento seguido de `insider_apaga_checkpoints`;
    - `exportar`;
    - `verificar_sem_testemunha` íntegro;
    - `verificar` com o truncamento detectado.
  - Nota: testado ao vivo de ponta a ponta (cópias idênticas, `verificar_sem_testemunha` íntegro depois do ataque, `verificar` com truncamento e checkpoints ausentes no servidor)

### Avaliação e documentação

- [x] TASK-09: Catálogo de avaliação com A-23 e F-22 apontando para testes existentes, e o risco residual de F-07 ajustado
  - Spec ref: AC-08; D7
  - Done quando: `scripts/avaliacao.py` lê o catálogo, e os itens novos aparecem como `passou`.

- [x] TASK-10: Documentação, sem travessões e sem jargão sem explicação:
  - documentos de funcionamento 06, 09 e 10;
  - guia e colinha da demo (cenas 8 e 9 e o mapa de requisitos);
  - README;
  - `specs/CONTEXT.md` e `handoff.md`
  - Spec ref: AC-08; D7
  - Done quando: todos descrevem a testemunha, o aviso e o novo limite (as duas cópias na mesma máquina, na PoC; a chave do serviço ainda forja checkpoints).

### Relatório e evidências

- [x] TASK-11: Gerar de novo as evidências afetadas
  - Spec ref: AC-08
  - Done quando:
    - `testes_ep4.txt` e `avaliacao_ep4.*` foram regerados, com todos os itens `passou` ou `risco_aceito`;
    - `demo_ep4.txt` foi regerado com o modelo oficial;
    - `cadeia.html` foi regerado com a prova da execução da cena de IA;
    - as contagens do documento 09 foram atualizadas.
  - Nota: suíte com 313 testes; avaliação com 48 itens (45 passaram, 3 riscos aceitos); demo com o modelo `f625f69cf2ea319c`, 48 eventos e 14 tentativas bloqueadas; `cadeia.html` com a prova válida do evento 48

- [x] TASK-12: Atualizar o relatório (seções 7, 11, 12.2, 12.3, 14, 16 e 18) e gerar o PDF de novo
  - Spec ref: AC-08; D7
  - Done quando:
    - o relatório descreve a testemunha e o novo limite;
    - os números batem com as evidências;
    - o PDF não tem travessões nem texto cortado e continua com cerca de 10 páginas.
  - Nota: PDF com 10 páginas; para caber, alguns trechos foram encurtados, e a linha de próximas etapas saiu da seção 18

## Ordem sugerida de implementação
1. TASK-01
2. TASK-02
3. TASK-03
4. TASK-04
5. TASK-05
6. TASK-06
7. TASK-07
8. TASK-08
9. TASK-09
10. TASK-10
11. TASK-11
12. TASK-12

Depois disso, o plano da EP4 retoma na TASK-48 (commit final), que inclui esta feature.

## Pontos de incerteza técnica
- **TASK-03, simular a testemunha indisponível:** apontar o diretório para um arquivo existente faz o `mkdir` falhar de forma portável. Mudar permissões não funciona se os testes rodarem como root.
- **TASK-06 e TASK-08:** a pasta `testemunha/` será criada pelo container como root. Se não for legível no host, `verificar` precisa ler pelo container, ou a pasta precisa de `chown`; o teste ao vivo decide.
- **TASK-07:** os números de eventos da demo não devem mudar, porque a testemunha não gera eventos. Se mudarem, a prova da página precisa apontar o novo número.
- **TASK-12:** o relatório está em 10 páginas. A testemunha deve substituir os textos sobre o limite atual, não ser acrescentada a eles.
