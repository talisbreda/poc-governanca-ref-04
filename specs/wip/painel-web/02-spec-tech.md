# Spec Técnica: Painel web
**Versão:** 1.0
**Status:** em avaliação (implementada sem aprovação prévia, a pedido do Talis)
**Spec funcional:** specs/wip/painel-web/01-spec-functional.md

## Decisões de Arquitetura
- Pacote `ref04.painel` com três camadas: `ambiente.py` (o gateway real em processo, pessoas, chaves, relógio e todas as ações), `roteiro.py` (as cenas da demo como passos que chamam essas ações, mais o modo automático numa thread) e `app.py` (FastAPI com a página e as rotas JSON).
- Toda ação de pessoa passa por `TestClient(criar_app(servico, segredo))`, ou seja, pelas mesmas rotas, validações e tratamento de erro da API, com o JWT de quem age. Assinaturas reaproveitam `cli.construir_envelope`, `cli.assinar_envelope` e `cli.construir_endosso`.
- Uma trava (`RLock`) serializa todas as ações e consultas, porque a conexão psycopg não é segura entre threads.
- Frontend: HTML, CSS e JavaScript puros em `painel/estatico/`, sem build e sem recursos de rede. O navegador consulta `/api/estado` a cada segundo e recebe só as linhas novas do registro de atividades.

## Stack e Dependências
- Nenhuma dependência nova: FastAPI, uvicorn, psycopg e o próprio pacote.
- `scripts/visualizar.py` e `scripts/preparar_modelo.py` carregados por caminho, sem duplicar código.

## Estrutura de Arquivos
- `src/ref04/painel/__init__.py`, `__main__.py` (`python -m ref04.painel`), `ambiente.py`, `roteiro.py`, `app.py`
- `src/ref04/painel/estatico/index.html`, `painel.css`, `painel.js`
- `tests/test_painel.py`
- `pyproject.toml` (comando `ref04-painel`, arquivos estáticos no pacote), `scripts/ao_vivo.sh` (atalho `painel`)
- Documentação: `README.md`, `docs/guia-da-demo.md`, `docs/comandos-da-demo.md`, `docs/funcionamento/09-implantacao-e-avaliacao.md`

## Modelos e Schemas
Linha do registro de atividades: `n`, `momento`, `hora_local`, `ator`, `acao`, `params`, `titulo`, `resultado` (ok, bloqueado, erro, info), `desfecho` (estado ou motivo do bloqueio), `resumo`, `detalhes`, `requisicao` (método, caminho, token de quem, corpo), `status`, `resposta`, `operacao`, `eventos_novos` (seq, tipo, operação, motivo). Nenhuma tabela nova.

## Contrato de API
| Rota | Uso |
|---|---|
| `GET /` | página |
| `GET /api/estado?desde=N&versao=V` | relógio, IA, pessoas, propostas, ledger, registro novo, roteiro |
| `GET /api/catalogo` | atos com campos e níveis, catálogo de operações, ações |
| `GET /api/operacoes?como=` / `GET /api/operacoes/{id}?como=` | lista e detalhe vistos com o token da pessoa |
| `GET /api/ledger`, `GET /api/visualizacao` | exportação, checkpoints das duas fontes; página da cadeia |
| `POST /api/acoes/{nome}` | ação manual (409 com a demo automática rodando) |
| `POST /api/roteiro/passos/{k}`, `/proximo`, `/automatico`, `/pausar`, `/continuar`, `/parar` | roteiro |
| `POST /api/modelo/preparar` | treina e assina o modelo em segundo plano |

## Riscos Técnicos
- Chaves privadas de todas as pessoas no mesmo processo: aceitável para demonstração; escuta em 127.0.0.1 e o texto da interface diz que é simulação.
- Credencial de administrador do banco no painel (insider): banco próprio `ref04_painel`, separado do da API e do da demo.
- Relógio simulado anda com o tempo real: transcrição do modo automático não é idêntica byte a byte à da demo, mas os desfechos são.

## Decisões para avaliação
Tomadas sem consulta, como pedido. Cada uma pode ser revista.

1. **Painel local em processo, não cliente da API do Compose.** O painel sobe o gateway real (mesmas rotas, via `TestClient`) num banco próprio, como `scripts/demo.py`. Alternativa descartada: falar com a API em :8000, que exigiria bootstrap por stdin, acesso de administrador ao banco do container e arquivos de checkpoint do container para as cenas de insider.
2. **Banco `ref04_painel`, recriado ao iniciar e em "Reiniciar ambiente".** Não interfere na API nem na demo automática (`ref04_demo`). Checkpoints e testemunha em `exportado/painel/`.
3. **Chaves privadas na memória do painel.** O painel faz o papel da máquina de cada pessoa, inclusive a conferência local dos hashes antes de assinar, como a CLI. Por isso escuta só em 127.0.0.1 e não tem login.
4. **Os botões não filtram nada.** Qualquer pessoa pode tentar qualquer ação; quem decide é o gateway. É o que mostra as regras funcionando (autoaprovação, execução antes do quórum, versão antiga).
5. **Roteiro declarativo reaproveitando as ações dos botões.** Cada passo é uma chamada de ação com parâmetros, e "@op2" se refere à operação criada antes. Isso garante que todo passo tem o equivalente manual (há teste para isso). A demo automática em `scripts/demo.py` ficou intocada, porque gera a evidência do relatório.
6. **Dois passos a mais que a transcrição da demo**, para a mecânica ficar visível: "bruno guarda a versão que está vendo" (cena 2) e "proposta de cadastro de eva" mais um passo por endosso (cena 5). Na cena 9, a exportação também é um passo. Ao todo, 66 passos.
7. **Relógio simulado que anda junto com o real**, começando em 06/11/2026 10:00 de Brasília (o início da demo), só para a frente, com +5 min, +1 h, +1 dia e "22:00". O roteiro avança 5 minutos por cena, como a demo. Isso permite mostrar envelope vencido (+1 dia) e a cena de IA fora do expediente.
8. **IA começa desligada**, como na demo, e liga por botão; o roteiro liga na cena 8. Sem modelo válido, o botão oferece o preparo (o mesmo `preparar_modelo.py`, que reaproveita um modelo válido) e a cena de IA fica "pulada".
9. **Checkpoint periódico por botão**, sem a thread de 300 s, porque o relógio é simulado e a emissão por tempo confundiria os passos da demo.
10. **Lista de operações** montada a partir das operações pedidas pelo painel e dos eventos `operacao_criada` do ledger, sem criar rota nova na API do gateway (que não tem listagem).
11. **Insider e atacante como telas próprias**, não como pessoas: ações por SQL de administrador e pelo sistema de arquivos, e replay a partir da exportação pública do ledger.
12. **Modo automático bloqueia ações manuais enquanto roda**; pausado, libera, para permitir intervir no meio. "Rodar a demo completa" sempre reinicia o ambiente.
13. **Frontend sem framework e sem build**, para rodar sem rede e sem mudar o Dockerfile. Tema claro e escuro conforme o sistema.
14. **Navegação por endereço**: `#pessoa/ana`, `#auditoria`, `#insider`, `#cadastro`, e `?operacao=ID` abre o detalhe, útil para preparar a apresentação.
15. **Fora do Compose.** O painel roda no host, como a demo automática; só precisa do Postgres (`docker compose up -d db`).
