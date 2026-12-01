# Contexto do Projeto: ref04-governanca
**Inicializado em:** 2026-10-25

PoC individual REF-04 (INE5448, UFSC, 2026-2): gateway de governança para operações sensíveis do Registro Eletrônico Federado (REF). Exige quórum M-de-N com aprovações assinadas (Ed25519) vinculadas ao hash canônico do conteúdo e mantém um ledger de evidências encadeado e verificável de forma independente. O funcionamento completo, com o contexto do REF e as decisões de desenho, está em `docs/funcionamento/`; os requisitos (RF, RS, RIA, RNF) e os resultados, em `relatorio/relatorio.html`.

## Stack
- Python 3.12: linguagem de todo o serviço, CLI e verificador
- FastAPI 0.143 + Pydantic 2: API HTTP e validação de entrada
- transitions 0.9: máquina de estados da operação
- PostgreSQL 16 + psycopg 3: registro local, solicitações, aprovadores e ledger
- cryptography (Ed25519) + SHA-256: assinaturas e hashes; nenhuma primitiva própria
- PyJWT (HS256): identidade de desenvolvimento
- httpx: cliente da API do REF (leitura) e da API do gateway (CLI)
- pytest 9: testes contra Postgres real
- Docker Compose: banco, migração, carga e API em um comando

## Estrutura de Diretórios
- `src/ref04/`: código do gateway, CLI do aprovador e verificador
- `sql/`: papéis e esquema (ledger com privilégios e triggers append-only)
- `tests/`: suíte normal e adversarial (conftest com relógio controlável)
- `src/ref04/painel/`: painel web (ambiente simulado, roteiro da demo, rotas JSON e página estática)
- `scripts/`: `demo.py` (demo automática), `ao_vivo.sh` (atalhos da demo ao vivo), `snapshot_ref.py` (captura da API)
- `dados/`: `snapshot_exemplo.json` (3 atos fictícios no formato AtoNoDetalhe)
- `evidencias/`: saídas de testes e demo usadas no relatório
- `docs/`: funcionamento completo (`docs/funcionamento/`), catálogo de operações críticas, metodologia de avaliação, fluxo do código, guia e colinha da demo
- `relatorio/`: relatório cumulativo (HTML → PDF via Chrome headless)
- `specs/`: specs do framework BRY

## Features Implementadas
- Política `piso-v3`: vagas de aprovação por tipo de operação e campos afetados (atributos verificados); o nível final é o máximo entre o piso e a sugestão do modelo de risco
- Exceção de quórum: quando o solicitante é o único aprovador ativo do seu papel na serventia (níveis 2 e 3), ele ocupa a vaga desse papel com aprovação assinada; decidida e gravada na criação, conferida na execução e pelo verificador
- Criação e alteração de operação; alteração invalida aprovações anteriores
- Envelope assinado no cliente (11 campos) e validação em 14 checagens na decisão
- Execução atômica no registro local com reverificação de conteúdo, aprovações e alvo
- Ledger com hash chain assinada pelo serviço; tentativas bloqueadas registradas
- Estado da operação reconstruído a partir dos eventos
- Verificador independente sobre ledger exportado (JSON Lines), com checkpoints do servidor e a cópia da testemunha (`--testemunha`), que aponta divergência entre as fontes
- Checkpoints assinados da raiz de Merkle fora do banco (término, periódico e sob demanda), com cópia numa testemunha (`REF04_DIR_TESTEMUNHA`) que o serviço nunca lê
- Visões operacional e de auditoria (JSON)
- Executor plugável: `ExecutorLocal` (padrão) e `ExecutorApiRef` (extensão)
- Carga de atos por snapshot ou API do REF (somente leitura)
- Painel web local (`python -m ref04.painel`, banco `ref04_painel`): papéis da serventia, cadastro, insider, auditoria e roteiro da demo passo a passo ou automático, sobre as rotas reais da API

## Convenções e Padrões
- Código, nomes e mensagens em português, sem acentos em identificadores (`registrar_decisao`, `hash_alvo`)
- Regras de governança violadas levantam `Bloqueio(motivo)`; a API devolve 409 e o motivo vai para o ledger
- Tudo que vai para hash passa por `canonico.py` (chaves ordenadas, sem floats)
- Relógio injetável nos serviços; testes controlam o tempo
- Testes contra Postgres real; mocks só para a API externa (`httpx.MockTransport`)
- Dados pessoais fora do ledger; ledger só com hashes e metadados
- Textos para o aluno sem travessões

## Arquivos Chave
- `src/ref04/servico.py`: criar, alterar, decidir, executar; visões
- `src/ref04/ledger.py`: anexar eventos encadeados e assinados
- `src/ref04/verificador.py`: verificação independente do ledger
- `src/ref04/operacao.py`: máquina de estados derivada dos eventos
- `src/ref04/politica.py`: piso de regras versionado
- `src/ref04/cli.py`: CLI do aprovador (confere hashes e assina)
- `src/ref04/api.py`: rotas FastAPI e autenticação JWT
- `src/ref04/painel/ambiente.py`, `roteiro.py`: ações do painel e cenas da demo em passos
- `sql/001_esquema.sql`: tabelas, triggers e privilégios
- `docs/funcionamento/`: explicação completa do sistema, do contexto do REF às garantias e limites
