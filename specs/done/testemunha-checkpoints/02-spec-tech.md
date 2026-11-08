# Spec Técnica: Testemunha de checkpoints
**Versão:** 1.0
**Status:** done
**Spec funcional:** specs/done/testemunha-checkpoints/01-spec-functional.md

## Decisões de Arquitetura

### D1. Um repositório composto, com a mesma interface do atual
`checkpoints.RepositorioComTestemunha(principal, testemunha)` envolve dois `Repositorio` e expõe a mesma interface: `gravar`, `gravar_se_novo`, `listar`, `ultimo` e `caminho`. O `Servico`, o agendador periódico, a demo e os scripts não mudam de lógica: recebem um repositório ou outro.

- **`gravar(cp)`:** tenta gravar no principal e depois na testemunha, sempre nas duas.
  - Uma falha na testemunha vai para o log (`log.exception`, com o diretório) e não interrompe a gravação.
  - Uma falha no principal é relançada depois da tentativa na testemunha. Assim, o comportamento visível de hoje se mantém, e a testemunha ainda recebe a cópia.
- **`gravar_se_novo(cp)`:** decide pelo último checkpoint do principal e, se for novo, chama `gravar`.
- **`listar()`, `ultimo()` e `caminho`:** só do principal. O serviço nunca lê a testemunha.

O mesmo `json.dumps` produz a linha nos dois arquivos, então as cópias são idênticas byte a byte.

### D2. Configuração por ambiente, numa função testável
`api.repositorio_de_checkpoints(env)` monta o repositório a partir de `REF04_DIR_CHECKPOINTS` e `REF04_DIR_TESTEMUNHA`:
- sem testemunha, ou com o valor vazio, devolve o `Repositorio` atual;
- se as duas variáveis apontarem para o mesmo diretório (comparado com `Path.resolve()`), registra um aviso e devolve o repositório sem testemunha;
- nos demais casos, devolve o composto.

`criar_app_env` passa a usar essa função. O mesmo objeto vai para o serviço e para o agendador, como hoje.

### D3. O verificador compara as fontes e ganha avisos
- `Relatorio` ganha `avisos: list[str]`. A propriedade `integro` continua olhando só os `problemas`.
- `verificar_cadeia(eventos, chave, checkpoints=None, testemunha=None)`:
  - as checagens de assinatura e truncamento rodam sobre a união das duas fontes, sem repetir mensagens;
  - em seguida, `comparar_testemunha(servidor, testemunha)` compara as fontes pelos pares (tamanho, raiz).

| Situação | Tipo | Mensagem |
|---|---|---|
| Na testemunha e ausente no servidor | problema | `checkpoint de N eventos presente na testemunha e ausente no servidor` |
| Mesmo tamanho com raízes diferentes | problema | `checkpoint de N eventos com raiz diferente no servidor e na testemunha` |
| No servidor e ausente na testemunha | aviso | `checkpoint de N eventos ausente na testemunha` |

- A prova de inclusão é aceita com um checkpoint autêntico de qualquer das duas fontes.
- Na CLI, a nova opção `--testemunha ARQUIVO` faz a linha de resumo informar quantos checkpoints vieram de cada fonte; os avisos são impressos com o prefixo `aviso:`. O código de saída continua dependendo só de `integro` e da prova.

### D4. Implantação com volume separado
- `docker-compose.yml`:
  - volume `./testemunha:/app/testemunha`;
  - `REF04_DIR_TESTEMUNHA: ${REF04_DIR_TESTEMUNHA:-testemunha}`, ou seja, a testemunha fica ligada por padrão na implantação.
- `.env.example` documenta a variável.
- `.gitignore` inclui `testemunha/`.
- Em produção, esse volume seria outro servidor ou outra organização; isso fica dito na documentação.

### D5. Demo automática
- A demo passa a usar o repositório composto, com a testemunha em `exportado/testemunha_demo/`, recriada a cada execução.
- Na cena 9, depois do truncamento pelo superusuário:
  1. o arquivo de checkpoints do servidor é apagado;
  2. a verificação só com o servidor passa como íntegra;
  3. a verificação com a testemunha aponta o truncamento.
- A exportação para a página continua sendo feita antes do truncamento.

### D6. Demo ao vivo
Em `scripts/ao_vivo.sh`:
- `reiniciar` apaga também `/app/testemunha/checkpoints.jsonl` pelo container, que é o dono da pasta;
- o novo atalho `insider_apaga_checkpoints` apaga, pelo container, o arquivo de checkpoints do servidor;
- `verificar` acrescenta `--testemunha testemunha/checkpoints.jsonl` quando o arquivo existe; o novo atalho `verificar_sem_testemunha` mostra o contraste.

A cena 8 do guia e da colinha ganha a sequência: truncar, apagar os checkpoints do servidor, exportar, verificar sem a testemunha e com ela.

### D7. Avaliação e documentação
- **Catálogo:**
  - **A-23:** o superusuário trunca o ledger e apaga o arquivo de checkpoints do servidor; o resultado é a detecção pela testemunha;
  - **F-22:** a testemunha está indisponível na emissão; o resultado é que a operação conclui e o checkpoint fica no servidor.
- **Documentação:**
  - documento 06: testemunha e verificador;
  - documento 10: o risco residual muda para "na PoC, as duas cópias ficam na mesma máquina; quem tem a chave do serviço ainda forja checkpoints";
  - documento 09: contagens;
  - também guia, colinha, README, `specs/CONTEXT.md` e `handoff.md`.
- **Relatório:** seções 7, 11, 12.2, 12.3, 14, 16 e 18; o PDF é gerado de novo.

## Stack e Dependências
Sem dependências novas. Python 3.12, pytest, Docker Compose.

## Estrutura de Arquivos

**Código**
- `src/ref04/checkpoints.py`: `RepositorioComTestemunha` e um logger do módulo.
- `src/ref04/api.py`: `repositorio_de_checkpoints(env)` e uso em `criar_app_env`.
- `src/ref04/servico.py`: só a anotação de tipo do parâmetro `repositorio_checkpoints`.
- `src/ref04/verificador.py`: `avisos`, `comparar_testemunha`, parâmetro `testemunha` e opção `--testemunha`.

**Testes**
- `tests/test_testemunha.py` (novo):
  - unidade do repositório composto (cópias idênticas, falha da testemunha, falha do principal, deduplicação);
  - integração com o serviço (fim de operação e periódico);
  - verificador (truncamento com o arquivo do servidor apagado, divergências, aviso, prova com checkpoint da testemunha, CLI);
  - configuração por ambiente.
- `tests/test_falhas.py`, `tests/test_adversarial.py`, ou o próprio arquivo novo, para os nodeids citados no catálogo.
- `tests/test_demo.py`: se conferir textos da cena 9, é ajustado.

**Demo e implantação**
- `scripts/demo.py`, `scripts/ao_vivo.sh`, `docker-compose.yml`, `.env.example`, `.gitignore`.

**Documentação e evidências**
- `docs/funcionamento/06-ledger-e-verificacao.md`, `09-implantacao-e-avaliacao.md`, `10-garantias-e-limites.md`.
- `docs/metodologia-avaliacao.md`, `docs/guia-da-demo.md`, `docs/comandos-da-demo.md`, `README.md`.
- `specs/CONTEXT.md`, `handoff.md`.
- `relatorio/relatorio.html` e o PDF.
- Evidências geradas de novo: `testes_ep4.txt`, `avaliacao_ep4.*`, `demo_ep4.txt`, `cadeia.html`.

## Modelos e Schemas
- **Checkpoint:** sem mudança.
- **Arquivo da testemunha:** o mesmo formato JSON Lines de `checkpoints.jsonl`, com o mesmo nome, dentro de `REF04_DIR_TESTEMUNHA`.
- **`Relatorio` do verificador:** `{eventos: int, problemas: list[str], avisos: list[str]}`.

## Contrato de API
Nenhuma rota muda. `GET /ledger/exportacao`, `GET /ledger/checkpoints` e `GET /ledger/verificacao` continuam usando só a cópia do servidor. Pelo desenho, o auditor obtém a testemunha fora do serviço.

## Riscos Técnicos
- **Testemunha criada como root pelo container**, como `checkpoints/`. Mitigação: `reiniciar` apaga pelo container; o verificador só precisa ler, e o arquivo criado pelo container é legível.
- **Concorrência entre o agendador e o checkpoint de término.** Mitigação: cada `Repositorio` já tem sua trava, e o composto usa uma trava própria em volta das duas gravações, para que a ordem seja a mesma nas duas cópias.
- **Aviso confundido com problema na apresentação.** Mitigação: o texto da CLI e da documentação explica por que a ausência só na testemunha é aviso.
- **Relatório passar de 10 páginas.** Mitigação: substituir trechos sobre o limite atual em vez de acrescentar.
- **Saída da demo mudar.** Mitigação: gerar de novo `demo_ep4.txt` e conferir se a prova do evento 48 continua válida em `cadeia.html`.

## Dúvidas Técnicas em Aberto
Nenhuma que bloqueie. A testemunha fica ligada por padrão no `docker-compose`, e não só quando configurada à mão, para a demo ao vivo e a implantação já mostrarem o desenho. Se preferir desligada por padrão, basta mudar o valor padrão da variável.
