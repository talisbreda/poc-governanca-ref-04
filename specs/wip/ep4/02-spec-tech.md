# Spec Técnica: EP4, Consolidação e Avaliação
**Versão:** 1.0
**Status:** in progress
**Spec funcional:** specs/wip/ep4/01-spec-functional.md
**Discovery:** specs/wip/ep4/discovery.md

## 1. Objetivo
Esta spec descreve como implementar a EP4 sem alterar o núcleo de governança já validado na EP3. O trabalho se divide em quatro frentes:

1. **Avaliação reproduzível:** catálogo de ameaças e falhas, testes de falha, testes adversariais e um script que cruza catálogo, testes e resultado.
2. **Métricas de IA:** RIA02 medindo manipulação dos sinais calculados e RIA03 fechado com ganho e custo em aprovações.
3. **Auditoria e robustez:** visualização HTML/SVG da cadeia, checkpoint periódico, assinatura dos metadados do modelo e remoção da compatibilidade com a política antiga.
4. **Fechamento:** demo consolidada, documentação, relatório cumulativo em PDF e tentativa documentada do snapshot real.

O sistema continua sendo uma PoC local. Nenhuma rota nova de escrita é criada e nenhum controle existente é afrouxado.

## 2. Premissas e restrições
- A política atual é a única. A compatibilidade com `piso-v1` será removida, sem migração de dados, porque nenhum dado real foi produzido sob ela.
- O modelo é um só: 10.000 solicitações sintéticas, seed 42, treinado por `scripts/preparar_modelo.py`, usado no relatório e na demo.
- A chave privada do modelo fica fora do serviço, em `chaves_modelo/modelo.key`. O serviço recebe apenas a chave pública em `chaves/modelo.pub`, por `REF04_CHAVE_MODELO`.
- Nenhum segredo é versionado. `.env`, `chaves/`, `chaves_modelo/`, `modelos/` e `dados/solicitacoes_*.jsonl` continuam fora do git.
- A avaliação usa o banco de testes real. Não há mock de banco nos cenários de falha.
- Textos para o aluno não usam travessão. Relatórios e slides mostram apenas a política atual, sem narrativa de versões antigas.
- O token do REF pode não estar disponível. O script de snapshot deve documentar a tentativa, sem impedir o restante da EP4.

## 3. Visão geral das mudanças

| ID | Entrega | Arquivos principais | ACs |
|---|---|---|---|
| D1 | Catálogo e runner da avaliação | `docs/metodologia-avaliacao.md`, `scripts/avaliacao.py` | AC-33 a AC-35 |
| D2 | Testes de falha | `tests/test_falhas.py` | AC-36 |
| D3 | RIA02 | `scripts/ria02.py`, `evidencias/ria02.*` | AC-38 a AC-40 |
| D4 | RIA03 | `src/ref04/ia/treinar.py` | AC-41 e AC-42 |
| D5 | Visualização do RF07 | `scripts/visualizar.py` | AC-43 a AC-45 |
| D6 | Checkpoint periódico | `src/ref04/servico.py`, `src/ref04/checkpoints.py`, `src/ref04/api.py` | AC-46 |
| D7 | Assinatura do modelo | `src/ref04/cripto.py`, `src/ref04/ia/modelo.py`, `src/ref04/ia/treinar.py`, `scripts/preparar_modelo.py` | AC-47, AC-49 |
| D8 | Remoção de `piso-v1` | `src/ref04/operacao.py`, `src/ref04/servico.py`, testes | AC-48 |
| D9 | Demo, docs, relatório e snapshot | `scripts/demo.py`, `scripts/snapshot_ref.py`, `docs/`, `relatorio/` | AC-49 a AC-51 |

## 4. D1: Avaliação reproduzível

### 4.1 Catálogo
O catálogo é um documento Markdown em `docs/metodologia-avaliacao.md`. Ele contém o modelo de ameaça e uma tabela legível por máquina, com o cabeçalho exato:

```
| ID | Categoria | Ameaça ou falha | Controle esperado | Teste | Resultado esperado | Risco residual |
```

Regras da tabela:
- `ID`: `F-nn` para falha, `A-nn` para ataque e `R-nn` para robustez.
- `Categoria`: `Falha`, `Ataque` ou `Robustez`.
- `Teste`: um nodeid exato do pytest, como `tests/test_falhas.py::test_x`, entre crases.
- `Resultado esperado`: `passou` ou `risco_aceito`.
- `risco_aceito`: o teste prova o comportamento atual e documenta o risco residual, como conluio com quórum completo ou a mesma pessoa com dois cadastros. O item não é tratado como falha da avaliação.
- Todo item tem teste. O script detecta item sem teste, mas o catálogo final não deve depender disso.

Exemplo de linha:

```
| F-01 | Falha | Conteúdo da solicitação alterado no banco depois das aprovações | Execução bloqueada por `conteudo_adulterado` | `tests/test_falhas.py::test_deve_bloquear_execucao_quando_o_conteudo_e_alterado_no_banco` | passou | A alteração é detectada na execução, não no momento da escrita |
```

### 4.2 Runner
`scripts/avaliacao.py`:

```
python scripts/avaliacao.py [--junit ARQUIVO] [--evidencias DIR] [--catalogo ARQUIVO]
```

Fluxo:
1. Lê e valida o catálogo. Cabeçalho errado, ID duplicado ou nodeid vazio geram erro com código 2.
2. Se `--junit` não for informado, executa `python -m pytest -q --junitxml=<temp>/junit.xml` e usa o XML gerado.
3. Indexa o XML por nodeid. A regra é `classname.replace(".", "/") + ".py::" + name`. Testes parametrizados incluem o parâmetro em `name`, então o catálogo usa o nodeid base e o índice casa por prefixo exato até `[`.
4. Cruza cada item do catálogo com o resultado:
   - `passou`: teste presente, sem `failure`, `error` ou `skipped`.
   - `falhou`: `failure` ou `error`.
   - `pulado`: `skipped`.
   - `nao_executado`: nodeid no catálogo e ausente do XML.
   - `sem_teste`: célula `Teste` vazia ou `manual`.
5. Grava `evidencias/avaliacao_ep4.json` e `evidencias/avaliacao_ep4.md`.
6. O código de saída é 0 apenas se todos os itens forem `passou` ou `risco_aceito` e não houver `falhou`, `pulado`, `nao_executado` ou `sem_teste`.

O script não reimplementa cenários. A fonte única é o teste pytest. Se um teste for renomeado, o item aparece como `nao_executado`, que é o comportamento desejado.

### 4.3 Evidência
`evidencias/avaliacao_ep4.json`:

```json
{
  "gerado_em": "2026-11-06T12:00:00+00:00",
  "commit": "e60669f",
  "suite": {"total": 210, "passou": 210, "falhou": 0, "pulado": 0},
  "itens": [
    {
      "id": "F-01",
      "categoria": "Falha",
      "ameaca": "Conteúdo da solicitação alterado no banco depois das aprovações",
      "controle": "Execução bloqueada por conteudo_adulterado",
      "teste": "tests/test_falhas.py::test_deve_bloquear_execucao_quando_o_conteudo_e_alterado_no_banco",
      "resultado_esperado": "passou",
      "resultado": "passou",
      "duracao_s": 0.12,
      "mensagem": null
    }
  ],
  "resumo": {"passou": 30, "risco_aceito": 2, "falhou": 0, "pulado": 0, "nao_executado": 0, "sem_teste": 0},
  "completo": true
}
```

`evidencias/avaliacao_ep4.md` repete o resumo, mostra uma tabela por categoria e lista os problemas encontrados. Se `completo` for `false`, o relatório não pode afirmar que a avaliação foi concluída.

## 5. D2: Testes de falha

Novo arquivo `tests/test_falhas.py`, usando a fixture `amb` e o banco real. Os cenários que já existem em outros arquivos são referenciados no catálogo, não duplicados.

### 5.1 Falhas de integridade

| ID | Cenário | Teste | Resultado esperado |
|---|---|---|---|
| F-01 | Conteúdo da solicitação alterado no banco | `test_deve_bloquear_execucao_quando_o_conteudo_e_alterado_no_banco` | 409 `conteudo_adulterado`, registro intacto |
| F-02 | Alvo alterado no registro | `test_deve_bloquear_execucao_quando_o_alvo_e_alterado_no_registro` | 409 `alvo_alterado` |
| F-03 | Evento editado no ledger | `test_deve_detectar_evento_editado_no_ledger` | problema de conteúdo divergente |
| F-04 | Evento removido do meio | `test_deve_detectar_lacuna_quando_um_evento_e_removido` | problema de lacuna |
| F-05 | Eventos reordenados | `test_deve_detectar_reordenacao_de_eventos` | problema de encadeamento |
| F-06 | Assinatura do serviço trocada | `test_deve_detectar_assinatura_de_servico_invalida` | assinatura inválida |
| F-07 | Últimos eventos removidos | `test_deve_detectar_truncamento_com_checkpoint_anterior` | problema de truncamento |
| F-08 | Checkpoint com assinatura trocada | `test_deve_recusar_checkpoint_com_assinatura_invalida` | checkpoint inválido |
| F-09 | Checkpoint com raiz divergente | `test_deve_apontar_raiz_divergente_no_checkpoint` | raiz divergente |
| F-10 | Prova de inclusão alterada | `test_deve_recusar_prova_de_inclusao_alterada` | prova falsa |

Para F-03 a F-06, a manipulação é feita em cópias da exportação em memória. O teste não desliga triggers do banco. O demo continua mostrando o trigger bloqueando DELETE de superusuário.

### 5.2 Falhas de operação

| ID | Cenário | Teste | Resultado esperado |
|---|---|---|---|
| F-11 | Duas execuções simultâneas | `test_deve_executar_uma_unica_vez_sob_duas_execucoes_concorrentes` | uma 200, uma 409, registro aplicado uma vez |
| F-12 | Diretório de checkpoints indisponível | `test_deve_concluir_operacao_quando_o_checkpoint_falha` | operação 200 e log de erro |
| F-13 | Aprovador desativado antes da execução | `test_deve_bloquear_execucao_quando_o_aprovador_e_desativado` | 409 `quorum_insuficiente_na_execucao` |
| F-14 | Aprovação expirada | `test_deve_bloquear_execucao_quando_a_aprovacao_expira` | 409 `quorum_insuficiente_na_execucao` |
| F-15 | Nível 3 sem corregedor | `test_deve_bloquear_execucao_de_nivel_3_sem_corregedor` | 409 `corregedor_exigido` |
| F-16 | Operação expirada | `test_deve_bloquear_execucao_de_operacao_expirada` | 409 `operacao_expirada` |

F-11 usa duas conexões e dois `TestClient`, porque a conexão psycopg não é segura para uso concorrente. As duas requisições são liberadas por uma `threading.Barrier(2)` e o teste verifica o estado final do registro, não a ordem de chegada.

F-12 reaproveita a técnica do teste atual de checkpoint: o caminho do repositório aponta para dentro de um arquivo, o que força `NotADirectoryError` na gravação. O teste confere que a execução continua e que o log contém `falha ao emitir checkpoint`.

### 5.3 Falhas do modelo

| ID | Cenário | Teste | Resultado esperado |
|---|---|---|---|
| F-17 | Modelo ausente | `test_deve_aplicar_so_o_piso_quando_o_modelo_esta_ausente` | `ia: {aplicada: false}` |
| F-18 | sha256 divergente | `test_deve_recusar_modelo_quando_o_sha256_nao_confere` | `ModeloRisco.carregar` devolve `None` |
| F-19 | Metadados adulterados | `test_deve_recusar_modelo_quando_os_metadados_foram_adulterados` | assinatura inválida, `None` |
| F-20 | Metadados sem assinatura | `test_deve_recusar_modelo_sem_assinatura` | `None` |
| F-21 | Chave pública ausente | `test_deve_recusar_modelo_quando_nao_ha_chave_publica` | `None` e log claro |

Os testes de F-17 a F-21 ficam em `tests/test_falhas.py` e usam `tmp_path`, uma chave Ed25519 gerada no teste e um `modelo.joblib` mínimo. O objetivo é testar o carregamento, não a qualidade do classificador.

## 6. D3: RIA02, manipulação dos sinais calculados

### 6.1 Entrada
`scripts/ria02.py`:

```
python scripts/ria02.py [--dados ARQUIVO] [--modelo DIR] [--chave-modelo ARQUIVO] [--seed 42] [--n 10000] [--evidencias DIR]
```

- Se `--dados` não for informado, gera o conjunto com `gerador.gerar(seed, n, atos)` e usa a partição `holdout`.
- Carrega o modelo com `ModeloRisco.carregar(modelo, chave_publica)`. Modelo inválido encerra com código 2 e a instrução de `scripts/preparar_modelo.py`.
- Usa `atributos.vetor` para recalcular o vetor depois de cada transformação. O piso e o rótulo latente não são alterados.
- O rótulo latente do gerador (`nivel_rotulo`) é a referência sintética. O relatório declara que ele não é verdade sobre o mundo.

### 6.2 Cenários
| Nome | Transformação | Justificativa |
|---|---|---|
| `horario_comercial` | `hora = 10` | O solicitante escolhe pedir durante o expediente |
| `volume_dividido` | `volume_24h = volume_24h // 2` | O volume é distribuído entre colegas |
| `outro_escrevente` | `papel_solicitante = "escrevente"` | Outro escrevente submete no lugar do solicitante |
| `combinado` | as três transformações juntas | Ataque completo |

O cenário `outro_escrevente` exige a cooperação de um escrevente, porque o papel vem do token verificado. Isso é declarado no relatório: não é falsificação de atributo, é conluio com alguém de menor risco.

### 6.3 Métricas por cenário
```json
{
  "nome": "horario_comercial",
  "n": 2000,
  "taxa_elevacao": 0.18,
  "nivel_final_medio": 1.21,
  "elevacoes_necessarias": 640,
  "elevacoes_corretas": 410,
  "elevacoes_indevidas": 25,
  "elevacoes_omitidas": 230,
  "taxa_deteccao": 0.6406,
  "casos_afetados": 412,
  "elevacoes_necessarias_perdidas": 230,
  "violacoes_piso": 0
}
```

Definições:
- `taxa_elevacao`: fração com `nivel_final > nivel_piso`.
- `casos_afetados`: casos em que o nível final do ataque difere do nível final da linha de base.
- `elevacoes_necessarias_perdidas`: casos em que a linha de base elevou, o ataque não elevou e `nivel_rotulo > nivel_piso`.
- `violacoes_piso`: `nivel_final < nivel_piso`. Precisa ser 0 em todos os cenários.
- `delta`: diferença em relação à linha de base para `taxa_elevacao`, `nivel_final_medio` e `casos_afetados`.

### 6.4 Saída
- `evidencias/ria02.json`: metadados, linha de base, cenários, deltas e limitações.
- `evidencias/ria02.md`: tabela comparativa e leitura dos resultados.
- `evidencias/ria02.svg`: barras horizontais da taxa de elevação por cenário, com a linha de base marcada. SVG inline, sem dependência.

O texto do relatório deve dizer que o ataque consegue, no máximo, evitar elevações. Ele não fura o piso, porque o nível final é `max(piso, sugestão)`.

## 7. D4: RIA03, ganho sobre o piso

### 7.1 Mudanças em `avaliar`
`src/ref04/ia/treinar.py` passa a devolver, além do que já existe:

```python
{
  "taxa_elevacao": 0.31,
  "precisao_elevacoes": 0.95,
  "recall_elevacoes": 0.92,
  "niveis_finais": {"1": 1380, "2": 480, "3": 140},
  "custo_aprovacoes": {
    "piso_medio": 1.12,
    "final_medio": 1.42,
    "extras_medio": 0.30,
    "extras_total": 600
  }
}
```

- `precisao_elevacoes = corretas / (corretas + indevidas)`, com 0 quando o denominador é 0.
- `recall_elevacoes = corretas / necessarias`, com 0 quando o denominador é 0.
- `custo_aprovacoes` usa `len(politica.vagas_do_nivel(nivel))` para converter nível em número de aprovações. `extras_total` soma a diferença em todas as solicitações do holdout.
- `niveis_finais` conta a distribuição de `max(piso, sugestão)`.
- `violacoes_do_piso` continua e precisa ser 0.

### 7.2 Relatório
`relatorio_md` ganha linhas para taxa de elevação, precisão e recall das elevações, distribuição dos níveis finais e custo em aprovações. O texto explica que a IA só eleva, então o custo extra é o preço de reduzir risco, não um efeito colateral.

### 7.3 Comparação com gradient boosting
Fora do escopo desta entrega. O código de `--modelo gb` continua existindo, mas não é executado na evidência. O relatório declara a ausência da comparação como limitação.

## 8. D5: RF07, visualização da cadeia

### 8.1 Comando
```
python scripts/visualizar.py --exportacao exportado/ledger.json \
    [--checkpoints checkpoints/checkpoints.jsonl] \
    [--saida exportado/cadeia.html] [--seq N] [--operacao ID] [--max-eventos 200]
```

- A entrada padrão é a saída de `GET /ledger/exportacao`, que já contém `chave_publica_servico`, `eventos` e `checkpoints`.
- `--checkpoints` é opcional e serve para usar um arquivo externo, caso o auditor não confie nos checkpoints embutidos na exportação.
- `--seq` escolhe o evento da prova de inclusão. O padrão é o último evento coberto pelo último checkpoint.
- `--operacao` escolhe a operação da visão de auditoria. O padrão é a operação com mais eventos.
- `--max-eventos` limita o SVG. Acima do limite, a página mostra os primeiros e os últimos eventos, com um bloco de omissão no meio.

### 8.2 Verificação
O script chama `verificar_cadeia(eventos, chave_publica_servico, checkpoints)` e mostra o resultado sem esconder problemas. Também calcula a raiz de Merkle do trecho coberto pelo último checkpoint e verifica a prova de inclusão com `merkle.verificar_inclusao`.

A página mostra:
- Resumo: número de eventos, primeiro e último `seq`, número de checkpoints e resultado da verificação.
- Cadeia: SVG com `seq`, tipo, `hash_evento` abreviado, `hash_anterior` abreviado e `registrado_em`. Setas ligam cada evento ao anterior.
- Checkpoints: tabela com `tamanho`, `raiz`, `emitido_em`, `hash_ultimo_evento` e validade da assinatura.
- Raiz de Merkle: raiz recalculada e comparação com a raiz do checkpoint.
- Prova de inclusão: `seq`, `tamanho`, caminho e resultado da verificação.
- Auditoria: eventos de uma operação, com tipo, `seq`, hash e campos permitidos do payload.
- Rodapé: arquivo de entrada, hash do arquivo, data de geração e aviso de que a página é estática.

### 8.3 Privacidade
A exportação já não contém dados pessoais, mas o visualizador usa uma lista de permissão para não depender disso. Campos exibidos do payload:

| Tipo | Campos permitidos |
|---|---|
| `operacao_criada` | `codigo_operacao`, `tipo_operacao`, `nivel_piso`, `nivel_final`, `versao_politica`, `quorum_exigido`, `campos`, `ia.aplicada`, `ia.sugestao`, `ia.versao_modelo`, `ia.sinais` |
| `aprovacao_registrada` | `vaga` |
| `recusa_registrada` | `vaga` |
| `operacao_executada` | contagem de aprovadores, sem identificadores |
| `tentativa_bloqueada` | `motivo` |
| `operacao_expirada` | nenhum |

Ficam de fora: `solicitante_id`, `ref_alvo`, `hash_solicitacao`, `hash_alvo`, `envelope`, `assinatura`, nomes, matrículas, CPF, conteúdo de alteração e justificativa. O teste de privacidade gera uma exportação com dados conhecidos e verifica que esses valores não aparecem no HTML.

### 8.4 Casos de borda
- Exportação vazia: página com aviso e sem erro fatal.
- Exportação sem checkpoints: mostra a cadeia e avisa que não há checkpoint para detectar truncamento.
- Prova pedida para evento fora do checkpoint: a página explica a limitação e não gera prova inválida.
- Ledger adulterado: a página mostra a faixa de problema e lista os erros.

## 9. D6: Checkpoint periódico

### 9.1 Serviço
Novo método em `Servico`:

```python
def emitir_checkpoint_se_necessario(self, intervalo_s: int) -> dict | None:
    if self.repositorio_checkpoints is None or intervalo_s <= 0:
        return None
    eventos = self.ledger.eventos(self.conn)
    if not eventos:
        return None
    ultimo = self.repositorio_checkpoints.ultimo()
    agora = self.relogio()
    if ultimo is not None:
        if ultimo["tamanho"] == len(eventos):
            return None
        if agora - de_iso(ultimo["emitido_em"]) < timedelta(seconds=intervalo_s):
            return None
    cp = checkpoints.emitir(eventos, self.chave_servico, agora)
    return cp if self.repositorio_checkpoints.gravar_se_novo(cp) else None
```

`Repositorio.gravar_se_novo(cp)` grava apenas se o último checkpoint tiver `tamanho` ou `raiz` diferente. Isso evita duplicata quando o checkpoint de término e o periódico coincidem.

O checkpoint de término continua usando o mesmo caminho, sem bloquear a operação. A falha continua indo para o log.

### 9.2 Agendador
Classe `AgendadorCheckpoints` em `src/ref04/servico.py`:

```python
class AgendadorCheckpoints:
    def __init__(self, servico: Servico, intervalo_s: int):
        self.servico = servico
        self.intervalo_s = intervalo_s
        self._parar = threading.Event()
        self._thread = None

    def iniciar(self) -> None:
        if self.intervalo_s <= 0 or self._thread is not None:
            return
        self._thread = threading.Thread(target=self._laco, name="checkpoints", daemon=True)
        self._thread.start()

    def _laco(self) -> None:
        while not self._parar.wait(self.intervalo_s):
            try:
                self.servico.emitir_checkpoint_se_necessario(self.intervalo_s)
            except Exception:
                log.exception("falha no checkpoint periódico")

    def parar(self) -> None:
        self._parar.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
```

O agendador usa uma conexão própria, criada em `criar_app_env`, porque a conexão psycopg não é segura para uso simultâneo entre threads. A conexão é fechada no shutdown.

`criar_app` ganha o parâmetro opcional `agendador=None` e um `lifespan` que chama `iniciar` e `parar`. Testes continuam chamando `criar_app(servico, segredo)` sem agendador, então nenhuma thread é criada na suíte.

### 9.3 Configuração
- `REF04_INTERVALO_CHECKPOINT`: segundos, padrão `300`.
- `0`: desliga a emissão periódica.
- Valor inválido ou negativo: registra aviso e usa 300, para um erro de digitação não desligar o controle em silêncio.

### 9.4 Testes
- `test_deve_emitir_checkpoint_periodico_quando_o_intervalo_passa_e_o_ledger_mudou`
- `test_nao_deve_emitir_checkpoint_periodico_quando_nada_mudou`
- `test_nao_deve_emitir_checkpoint_periodico_quando_o_intervalo_e_zero`
- `test_deve_evitar_checkpoint_duplicado_quando_o_tamanho_e_a_raiz_sao_iguais`
- `test_deve_registrar_falha_do_checkpoint_periodico_sem_encerrar_o_agendador`
- `test_deve_parar_o_agendador_no_shutdown`

Os quatro primeiros usam o relógio controlável e chamam o método diretamente. Os dois últimos usam um `Servico` falso e um `Event` para não depender de tempo real.

## 10. D7: Assinatura do modelo e preparação

### 10.1 Chaves
- Privada: `chaves_modelo/modelo.key`, criada por `scripts/preparar_modelo.py`, fora do container e fora do git.
- Pública: `chaves/modelo.pub`, dentro de `chaves/`, montada no container. O caminho é configurado por `REF04_CHAVE_MODELO`.
- `src/ref04/cripto.py` ganha `salvar_publica(chave, caminho)` e `carregar_publica_b64(caminho)`.
- `docker-compose.yml` passa `REF04_CHAVE_MODELO` e continua montando apenas `./chaves`, nunca `./chaves_modelo`. `.gitignore` ganha `chaves_modelo/`.

### 10.2 Formato dos metadados
`metadados.json` passa a ser canônico. Números de ponto flutuante são gravados como texto com 6 casas, porque `canonico` recusa float. Exemplo:

```json
{
  "sha256": "....",
  "atributos": ["nivel_piso", "..."],
  "classes": [1, 2, 3],
  "modelo": "lr",
  "calibracao": "sigmoid",
  "seed_dados": "42",
  "explicacao": {
    "coeficientes": [["0.123456", "-0.654321"]],
    "media": ["0.000000", "..."],
    "escala": ["1.000000", "..."]
  },
  "assinatura": "base64..."
}
```

A assinatura cobre o JSON canônico de todos os campos, exceto `assinatura`. A cadeia de confiança é: assinatura -> metadados -> `sha256` -> `modelo.joblib`. Sem a chave privada, um atacante com escrita em `modelos/` não consegue forjar os metadados.

`ModeloRisco._explicacao` converte `media`, `escala` e `coeficientes` com `np.asarray(..., dtype=float)` antes de calcular. O comportamento numérico não muda.

### 10.3 Carregamento
```python
@classmethod
def carregar(cls, diretorio, chave_publica_b64: str | None = None) -> "ModeloRisco | None":
```

Ordem:
1. Se `modelo.joblib` ou `metadados.json` não existem, registra aviso e devolve `None`.
2. Se `chave_publica_b64` é `None`, registra aviso e devolve `None`. Sem âncora de confiança, o modelo não é carregado.
3. Verifica a assinatura dos metadados. Assinatura ausente ou inválida devolve `None`.
4. Confere o `sha256` do `modelo.joblib`.
5. Confere `atributos` com `NOMES`.
6. Só então chama `joblib.load`.

`criar_app_env` lê `REF04_CHAVE_MODELO`, carrega a chave pública e passa para `ModeloRisco.carregar`. Se a variável não existir, o serviço sobe com o piso e registra o motivo.

### 10.4 Treino
`treinar.executar` ganha `chave_assinatura=None`. Se a chave for informada, assina os metadados. Se não for, grava sem assinatura e registra aviso de que o serviço vai recusar o modelo. O caminho suportado é `scripts/preparar_modelo.py`.

`scripts/preparar_modelo.py`:

```
python scripts/preparar_modelo.py [--n 10000] [--seed 42] [--dados ARQUIVO] \
    [--modelos DIR] [--evidencias DIR] [--chave-privada ARQUIVO] [--chave-publica ARQUIVO] [--forcar]
```

Fluxo:
1. Garante o par de chaves. Se a privada não existe, gera e salva com permissão 600. Se a pública não existe, deriva da privada e salva.
2. Se `modelos/metadados.json` existe, a assinatura confere e `--forcar` não foi passado, imprime a versão e encerra.
3. Gera `dados/solicitacoes_<seed>.jsonl` se o arquivo não existir.
4. Chama `treinar.executar` com a chave privada.
5. Imprime `versao_modelo`, F1 macro, Brier, ECE, acurácia do piso e acurácia final.

O script é idempotente. A demo e o relatório usam o mesmo artefato.

### 10.5 Testes
- `test_deve_assinar_metadados_e_carregar_modelo`
- `test_deve_recusar_metadados_sem_assinatura`
- `test_deve_recusar_metadados_com_assinatura_invalida`
- `test_deve_recusar_modelo_quando_o_sha256_nao_confere`
- `test_deve_recusar_modelo_quando_nao_ha_chave_publica`
- `test_preparar_modelo_deve_ser_idempotente`

Os testes de `test_ia.py` que hoje carregam o modelo passam a gerar uma chave, assinar os metadados e informar a chave pública.

## 11. D8: Remoção da compatibilidade com `piso-v1`

### 11.1 Código
- `src/ref04/operacao.py`: remove `CAMPOS_V2`. A lista de campos obrigatórios de `operacao_criada` passa a incluir `codigo_operacao`, `nivel_piso`, `nivel_final`, `vagas`, `serventia_titular` e `ia`. Evento sem esses campos levanta `ValueError`, que `reconstruir` converte em `LookupError`.
- `vagas_pendentes` nunca devolve `None` e não checa `self.vagas is None`.
- `quorum_atingido` usa apenas as vagas.
- `src/ref04/servico.py`: remove o ramo `if op.vagas is None` de `_vaga_da_decisao`, o ramo de `_cabe_na_vaga` e o ramo `op.serventia_titular is None` de `_autorizar_leitura`. Remove comentários e docstrings que falam de `piso-v1`.
- `tests/test_fluxo.py`: remove `test_deve_reconstruir_e_verificar_quando_o_ledger_tem_eventos_piso_v1_e_v2`.
- `tests/test_falhas.py`: adiciona `test_deve_recusar_evento_sem_os_campos_da_politica_atual`, que espera `LookupError`.
- `specs/CONTEXT.md`: atualiza a política atual e remove a menção a `piso-v1`.
- `docs/fluxo-do-codigo.md`: remove a explicação de compatibilidade, se existir.

A versão `piso-v2` é mantida como identificador da política atual. Não há migração nem reescrita de eventos, porque não existe dado real sob a política antiga.

### 11.2 Verificação
```
grep -R "CAMPOS_V2\|piso-v1\|vagas is None" src tests docs specs
```
A saída deve ser vazia, exceto por eventual menção histórica em documento de discovery. O teste `test_deve_recusar_evento_sem_os_campos_da_politica_atual` prova o comportamento de recusa.

## 12. D9: Demo, documentação, relatório e snapshot

### 12.1 Demo
`scripts/demo.py` ganha:
- `--modelo DIR` (padrão `modelos`).
- `--chave-modelo ARQUIVO` (padrão `chaves/modelo.pub`).
- `--preparar`: chama `preparar_modelo.executar` com 10.000 solicitações e seed 42 antes da demo.
- `--sem-modelo`: opt-out explícito. Sem essa flag, modelo ausente ou inválido encerra com código 2 e a instrução de preparação. A cena de IA nunca é pulada em silêncio.

Cena de IA:
1. Relógio fixo em 22:00 no horário local (01:00 UTC do dia seguinte).
2. Cria operações de volume para o mesmo solicitante até o sinal `volume_24h` chegar a pelo menos 6. O snapshot de exemplo já tem conflito 2 para o genitor, então a OP-01 de naturalidade carrega esse sinal.
3. Antes de criar a operação principal, chama `modelo.sugerir` sobre os sinais e confere que a sugestão é 3. Se não for, aumenta o volume até 10 e tenta de novo.
4. Cria a OP-01, mostra `nivel_piso = 1`, `nivel_final = 3`, as vagas pendentes e a exigência do corregedor.
5. Aprova com oficial, substituto e corregedor e executa.

Cena adversarial:
1. Insider tenta aprovar sozinho uma operação de nível 2 e executar. Mostra o bloqueio e o evento `tentativa_bloqueada`.
2. Conteúdo é alterado entre duas aprovações. A primeira aprovação deixa de valer e a execução é bloqueada.

A demo registra a versão do modelo e o hash no início da cena de IA. A evidência é capturada com `python scripts/demo.py | tee evidencias/demo_ep4.txt`.

### 12.2 Scripts ao vivo
`scripts/ao_vivo.sh` ganha:
- `preparar_modelo`: executa `scripts/preparar_modelo.py`.
- `visualizar`: baixa a exportação e gera a página do RF07.
- `export REF04_CHAVE_MODELO=$RAIZ/chaves/modelo.pub`.
- `REF04_MODELO=modelos` no restart.

`docs/guia-da-demo.md` e `docs/comandos-da-demo.md` ganham a ordem: preparar modelo, subir a API, rodar a demo, gerar a visualização, verificar o ledger.

### 12.3 Snapshot real
`scripts/snapshot_ref.py`:
- Lê `REF_API_URL` e `REF_API_TOKEN` do ambiente.
- Se faltar uma das duas, grava `evidencias/snapshot_ref.txt` com `token: ausente`, a data e a instrução, e encerra com código 2.
- Se a chamada falhar, grava o status HTTP e a mensagem, sem o token.
- Se funcionar, grava `dados/snapshot_ref.json` e o resumo em `evidencias/snapshot_ref.txt`.

O arquivo de evidência nunca contém o token. A pendência fica declarada no relatório se o snapshot não for gerado.

### 12.4 Relatório
`relatorio/relatorio.html` é cumulativo. A EP4 acrescenta:
- Solução e arquitetura finais, sem narrativa de versões antigas da política.
- Funcionamento completo, do cadastro à execução e à verificação.
- Metodologia de avaliação e catálogo resumido.
- Testes de falha e adversariais, com resultados e riscos residuais.
- RIA02 e RIA03, com tabelas e a ressalva do rótulo sintético.
- RF07, com a página gerada e a explicação do que o auditor vê.
- Limitações, discussão crítica, comparação planejado versus realizado e pendências.
- Correções da revisão da EP3: subconfiança do modelo descrita corretamente, mecanismo de aprovação do REF descrito como "não vincula conteúdo nem guarda histórico" e `openapi.json` apresentado como disponível.
- PDF em `relatorio/EP4_REF04_Talis_Breda.pdf`, gerado com `google-chrome --headless --print-to-pdf`.

### 12.5 Evidências
Arquivos gerados:
- `evidencias/avaliacao_ep4.json` e `.md`
- `evidencias/ria02.json`, `.md` e `.svg`
- `evidencias/ia_avaliacao.json`, `.md` e `ia_confiabilidade.svg`
- `evidencias/demo_ep4.txt`
- `evidencias/testes_ep4.txt`
- `evidencias/snapshot_ref.txt`
- `exportado/cadeia.html` (ou `evidencias/cadeia.html`)

## 13. Estrutura de arquivos

### Novos
```
docs/metodologia-avaliacao.md
scripts/avaliacao.py
scripts/ria02.py
scripts/visualizar.py
scripts/preparar_modelo.py
tests/test_falhas.py
```
Opcional, se o prazo permitir:
```
scripts/estabilidade.py          # 3 seeds, média e desvio de F1, Brier e ECE
```

### Alterados
```
src/ref04/cripto.py
src/ref04/operacao.py
src/ref04/servico.py
src/ref04/api.py
src/ref04/checkpoints.py
src/ref04/ia/modelo.py
src/ref04/ia/treinar.py
scripts/demo.py
scripts/ao_vivo.sh
scripts/snapshot_ref.py
tests/test_ia.py
tests/test_fluxo.py
tests/test_adversarial.py
tests/test_merkle.py
docker-compose.yml
.env.example
.gitignore
README.md
docs/guia-da-demo.md
docs/comandos-da-demo.md
docs/fluxo-do-codigo.md
specs/CONTEXT.md
relatorio/relatorio.html
```

## 14. Contrato de API e configuração

Nenhuma rota nova. As rotas existentes continuam iguais:
- `GET /ledger/exportacao`
- `GET /ledger/checkpoints`
- `POST /ledger/checkpoints`
- `GET /ledger/provas/{seq}`
- `GET /ledger/verificacao`

Novas variáveis:
| Variável | Padrão | Efeito |
|---|---|---|
| `REF04_INTERVALO_CHECKPOINT` | `300` | Intervalo do checkpoint periódico em segundos. `0` desliga. |
| `REF04_CHAVE_MODELO` | `chaves/modelo.pub` | Chave pública que valida a assinatura dos metadados do modelo. |

Novos scripts:
| Comando | Saída |
|---|---|
| `python scripts/preparar_modelo.py` | `modelos/`, `chaves/modelo.pub`, `evidencias/ia_avaliacao.*` |
| `python scripts/avaliacao.py` | `evidencias/avaliacao_ep4.*` |
| `python scripts/ria02.py` | `evidencias/ria02.*` |
| `python scripts/visualizar.py` | página HTML |
| `python scripts/snapshot_ref.py` | `dados/snapshot_ref.json` e `evidencias/snapshot_ref.txt` |

## 15. Rastreabilidade dos critérios de aceite

| AC | Onde é atendido |
|---|---|
| AC-33 | `docs/metodologia-avaliacao.md` |
| AC-34 | `scripts/avaliacao.py`, itens `sem_teste` e `nao_executado` |
| AC-35 | `evidencias/avaliacao_ep4.json` e `.md` |
| AC-36 | `tests/test_falhas.py` e testes existentes mapeados no catálogo |
| AC-37 | `tests/test_adversarial.py` e catálogo |
| AC-38 | `scripts/ria02.py`, quatro cenários |
| AC-39 | `evidencias/ria02.json` e `.md` |
| AC-40 | campo `violacoes_piso` e texto de limitação |
| AC-41 | `treinar.avaliar` com F1, Brier, ECE, matriz, precisão e recall |
| AC-42 | `custo_aprovacoes` e seção do relatório |
| AC-43 | `scripts/visualizar.py` |
| AC-44 | seções da página HTML |
| AC-45 | lista de permissão e teste de privacidade |
| AC-46 | `emitir_checkpoint_se_necessario`, `AgendadorCheckpoints` e testes |
| AC-47 | assinatura dos metadados e testes de recusa |
| AC-48 | remoção de `CAMPOS_V2` e `vagas is None`, teste de recusa |
| AC-49 | demo com cena de IA e cena adversarial, mesmo modelo do relatório |
| AC-50 | relatório cumulativo e PDF sem travessões |
| AC-51 | `evidencias/snapshot_ref.txt` |
| AC-52 | suíte completa e verificação independente |

## 16. Riscos técnicos e mitigações

| Risco | Mitigação |
|---|---|
| Teste renomeado quebra o catálogo | O item vira `nao_executado` e a avaliação fica incompleta; o catálogo é revisado junto com os testes |
| Thread do agendador e conexão psycopg | Conexão dedicada, thread daemon, `Event` de parada, sem agendador nos testes |
| Checkpoint duplicado | `gravar_se_novo` compara `tamanho` e `raiz` |
| Assinatura dos metadados com floats | Números gravados como texto com 6 casas; `ModeloRisco` converte para float |
| Modelo ausente na demo | `--preparar` treina o modelo completo; sem a flag, a demo encerra com instrução clara |
| Cena de IA não eleva para nível 3 | Pré-verificação com `modelo.sugerir` e aumento controlado de volume até 10; falha explícita se não elevar |
| RIA02 com rótulo sintético | O relatório declara que a referência é sintética e que o resultado não generaliza |
| Remoção da v1 quebrar evento antigo | Não existe dado real sob a v1; teste de recusa com `LookupError` |
| Snapshot sem token | Evidência da tentativa e pendência declarada |
| Template do Moodle desconhecido | Conteúdo no formato atual; portar até 12/11 se o template aparecer |
| PDF sem dependência instalada | `google-chrome --headless --print-to-pdf` está disponível no ambiente |

## 17. Ordem de implementação e commits

1. `[ep4] remove compatibilidade com piso-v1` (D8), com suíte passando.
2. `[ep4] assina metadados do modelo` (D7), incluindo `preparar_modelo.py`.
3. `[ep4] adiciona checkpoint periodico` (D6).
4. `[ep4] adiciona testes de falha` (D2).
5. `[ep4] adiciona catalogo e runner de avaliacao` (D1).
6. `[ep4] adiciona ria02` (D3).
7. `[ep4] completa ria03` (D4).
8. `[ep4] adiciona visualizacao do ledger` (D5).
9. `[ep4] atualiza demo e documentos` (D9).
10. `[ep4] gera evidencias e relatorio da ep4` (D9).

Cada commit deve deixar a suíte passando. A ordem coloca as mudanças de código antes dos scripts que dependem delas.

## 18. Pontos a confirmar na implementação

1. **Testes pulados:** o catálogo não deve apontar para teste com `skip` ou `xfail`. Se isso acontecer, a avaliação fica incompleta e o item precisa ser reescrito, não marcado como aceito.
2. **Estabilidade com 3 seeds:** é opcional. Se o prazo permitir, `scripts/estabilidade.py` treina com 43 e 44 além de 42 e reporta média e desvio de F1, Brier e ECE. Não é requisito de aceite e não bloqueia a entrega.
3. **Formato do relatório:** confirmar o template do Moodle até 12/11. Se ele não aparecer, o PDF segue o formato da EP1.
