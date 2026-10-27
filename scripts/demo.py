"""Demonstração da PoC REF-04 (EP3): política por catálogo, independência entre aprovadores, quórum 3,
cadastro governado, vínculo ao conteúdo e ledger com checkpoints de Merkle.

Recria o banco da demo (padrão: ref04_demo, separado do banco da API), carrega o snapshot e
executa os cenários em processo.
    python scripts/demo.py
"""
import os
import shutil
import sys
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

import warnings  # noqa: E402

warnings.filterwarnings("ignore")
import psycopg  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from ref04 import checkpoints, cripto, db  # noqa: E402
from ref04.api import criar_app, emitir_token  # noqa: E402
from ref04.bootstrap import aplicar as bootstrap  # noqa: E402
from ref04.carga import carregar  # noqa: E402
from ref04.cli import assinar_envelope, cadastrar, construir_endosso, construir_envelope, decidir  # noqa: E402
from ref04.executores import ExecutorLocal  # noqa: E402
from ref04.fontes import FonteSnapshot  # noqa: E402
from ref04.modelos import AprovadorEntrada  # noqa: E402
from ref04.servico import Servico  # noqa: E402

DSN_ADMIN = os.environ.get("REF04_DSN_ADMIN", "postgresql://postgres:postgres@localhost/ref04_demo")
DSN = os.environ.get("REF04_DSN", "postgresql://ref04_app:ref04@localhost/ref04_demo")
SEGREDO = "segredo-demo"
NASC = "11111101552026100001200000000011"
SERVENTIA = "6ebd7bfa-0bbf-43a8-831e-7d8eb37915e1"
GENITOR = "genitor[b1000000-0000-4000-8000-000000000002].nome"
EQUIPE = {"ana": ("oficial", SERVENTIA), "bruno": ("substituto", SERVENTIA),
          "carla": ("escrevente", SERVENTIA), "rui": ("corregedor", "corregedoria")}


def titulo(t):
    print(f"\n{'=' * 76}\n{t}\n{'=' * 76}")


def passo(t, r=None):
    if r is None:
        print(f"  {t}")
        return
    corpo = r.json()
    if r.status_code == 409:
        res = f"BLOQUEADO ({corpo['bloqueado']})"
    elif "registrado" in corpo:
        res = f"cadastrado: {corpo['registrado']}"
    else:
        res = f"estado={corpo.get('estado')} aprovações={corpo.get('aprovacoes')}/{corpo.get('quorum_exigido')}"
    print(f"  {t:<60} -> {res}")


def _garantir_banco():
    nome = DSN_ADMIN.rsplit("/", 1)[1]
    with psycopg.connect(DSN_ADMIN.rsplit("/", 1)[0] + "/postgres", autocommit=True) as c:
        if not c.execute("SELECT 1 FROM pg_database WHERE datname = %s", (nome,)).fetchone():
            c.execute(f'CREATE DATABASE "{nome}"')


def main():
    _garantir_banco()
    db.aplicar_esquema(DSN_ADMIN, recriar=True)
    conn = db.conectar(DSN)
    carregar(conn, FonteSnapshot(RAIZ / "dados" / "snapshot_exemplo.json"))
    dir_checkpoints = RAIZ / "exportado" / "checkpoints_demo"   # fora do banco; recriado a cada execução
    shutil.rmtree(dir_checkpoints, ignore_errors=True)
    servico = Servico(conn, cripto.gerar_chave(), ExecutorLocal(), chave_hmac=os.urandom(32),
                      repositorio_checkpoints=checkpoints.Repositorio(dir_checkpoints))
    http = TestClient(criar_app(servico, SEGREDO))
    chaves = {u: cripto.gerar_chave() for u in EQUIPE}
    bootstrap(conn, servico.ledger, [AprovadorEntrada(id=u, nome=u.title(), papel=p, serventia=s,
                                                      chave_publica=cripto.publica_b64(chaves[u]))
                                     for u, (p, s) in EQUIPE.items()])

    def tok(u):
        papel, serventia = EQUIPE.get(u, ("oficial", SERVENTIA))
        return {"Authorization": f"Bearer {emitir_token(u, papel, SEGREDO, None if papel == 'corregedor' else serventia)}"}

    def aprovar(op, u, decisao="aprova"):
        return decidir(http, op, u, chaves[u], decisao, headers=tok("ana"))

    def criar(campo, valor):
        r = http.post("/operacoes", headers=tok("carla"), json={
            "tipo_operacao": "retificacao", "matricula": NASC, "alteracoes": [{"campo": campo, "valor_novo": valor}],
            "finalidade": "corrigir erro material", "justificativa": "documento de origem diverge do assento"})
        return r, r.json()["id_operacao"]

    print("Bootstrap: ana (oficial) e bruno (substituto) da serventia titular, rui (corregedor), "
          "carla (escrevente, solicitante).")

    titulo("1. Caminho feliz: retificação de naturalidade (OP-01, nível 1)")
    r, op1 = criar("registrado.naturalidade", "Florianopolis/SC")
    passo("carla cria a operação", r)
    passo("regras: " + " | ".join(r.json()["justificativa_quorum"]))
    passo("ana aprova (assina o envelope com sua chave local)", aprovar(op1, "ana"))
    passo("carla executa", http.post(f"/operacoes/{op1}/execucao", headers=tok("carla")))

    titulo("2. Alteração do conteúdo entre as duas aprovações (OP-02, nível 2)")
    r, op2 = criar("registrado.nome", "Helena Ficticia Sorensen Silva")
    passo("carla pede retificação do NOME", r)
    passo("ana aprova", aprovar(op2, "ana"))
    visao_antiga = http.get(f"/operacoes/{op2}", headers=tok("ana")).json()
    r = http.put(f"/operacoes/{op2}", headers=tok("carla"), json={
        "tipo_operacao": "retificacao", "matricula": NASC,
        "alteracoes": [{"campo": "registrado.nome", "valor_novo": "Nome Totalmente Diferente"}],
        "finalidade": "corrigir erro material", "justificativa": "documento de origem diverge do assento"})
    passo("carla troca o nome depois da 1a aprovação", r)
    passo("bruno aprova a versão que tinha visto antes",
          http.post(f"/operacoes/{op2}/decisoes", json=assinar_envelope(construir_envelope(visao_antiga, "bruno"),
                                                                         chaves["bruno"])))
    passo("tentativa de executar", http.post(f"/operacoes/{op2}/execucao", headers=tok("carla")))
    passo("ana aprova a versão nova", aprovar(op2, "ana"))
    passo("bruno aprova a versão nova", aprovar(op2, "bruno"))
    passo("execução", http.post(f"/operacoes/{op2}/execucao", headers=tok("carla")))

    titulo("3. Replay, reutilização, autoaprovação e papel fora da vaga")
    r, op3 = criar("dados_nascimento.hora_nascimento", "08:45:00")
    corpo = assinar_envelope(construir_envelope(http.get(f"/operacoes/{op3}", headers=tok("ana")).json(), "ana"),
                             chaves["ana"])
    passo("ana aprova", http.post(f"/operacoes/{op3}/decisoes", json=corpo))
    passo("a mesma aprovação é reenviada", http.post(f"/operacoes/{op3}/decisoes", json=corpo))
    passo("a aprovação é usada em outra operação", http.post(f"/operacoes/{op1}/decisoes", json=corpo))
    passo("carla tenta aprovar o próprio pedido", aprovar(op3, "carla"))

    titulo("4. Retificação de filiação exige o corregedor (OP-03, nível 3)")
    r, op4 = criar(GENITOR, "Marta Ficticia Sorensen Lima")
    passo("carla pede retificação do nome do genitor", r)
    passo("vagas pendentes: " + ", ".join(r.json()["vagas_pendentes"]))
    passo("ana (oficial) aprova", aprovar(op4, "ana"))
    passo("bruno (substituto) aprova", aprovar(op4, "bruno"))
    passo("tentativa de executar sem o corregedor", http.post(f"/operacoes/{op4}/execucao", headers=tok("carla")))
    passo("rui (corregedor) aprova", aprovar(op4, "rui"))
    passo("execução", http.post(f"/operacoes/{op4}/execucao", headers=tok("carla")))

    titulo("5. Cadastro governado de aprovador (OP-05, nível 3)")
    eva = {"id": "eva", "nome": "Eva", "papel": "substituto", "serventia": SERVENTIA,
           "chave_publica": cripto.publica_b64(cripto.gerar_chave())}
    endosso = lambda u: assinar_envelope(construir_endosso(eva, u, "ref04-gateway"), chaves[u])  # noqa: E731
    passo("ana (oficial) tenta cadastrar eva só com o próprio endosso", cadastrar(http, eva, [endosso("ana")], tok("ana")))
    passo("cadastro com endossos de ana, bruno e rui",
          cadastrar(http, eva, [endosso(u) for u in ("ana", "bruno", "rui")], tok("ana")))

    titulo("6. Insider com acesso ao banco altera o conteúdo já aprovado")
    r, op6 = criar("dados_nascimento.tipo_parto", "cesareo")
    passo("ana aprova", aprovar(op6, "ana"))
    with db.conectar(DSN_ADMIN) as c:
        c.execute("UPDATE solicitacoes SET conteudo = jsonb_set(conteudo, '{alteracoes,0,valor_novo}', "
                  "'\"forceps\"') WHERE id_operacao = %s", (op6,))
    passo("UPDATE direto em solicitacoes (valor aprovado trocado)")
    passo("tentativa de executar", http.post(f"/operacoes/{op6}/execucao", headers=tok("carla")))

    titulo("7. Integridade do ledger com checkpoints de Merkle")
    cp = http.post("/ledger/checkpoints", headers=tok("ana")).json()
    passo(f"ana emite checkpoint sob demanda: {cp['tamanho']} eventos, raiz {cp['raiz'][:16]}...")
    eventos_antes = servico.exportar_ledger()
    v = http.get("/ledger/verificacao").json()
    passo(f"verificação: {v['eventos']} eventos, {len(servico.listar_checkpoints())} checkpoints, "
          f"íntegro={v['integro']}")
    try:
        conn.execute("DELETE FROM eventos")
    except Exception as ex:
        passo(f"papel da aplicação tenta DELETE: {type(ex).__name__}")
    with db.conectar(DSN_ADMIN) as c:
        try:
            c.execute("DELETE FROM eventos")
        except Exception as ex:
            passo(f"administrador tenta DELETE: trigger bloqueia ({type(ex).__name__})")
        c.execute("ALTER TABLE eventos DISABLE TRIGGER eventos_sem_alteracao")
        c.execute("DELETE FROM eventos WHERE seq > (SELECT max(seq) - 3 FROM eventos)")
        c.execute("ALTER TABLE eventos ENABLE TRIGGER eventos_sem_alteracao")
    passo("superusuário desliga o trigger e apaga os 3 últimos eventos (truncamento)")
    v = http.get("/ledger/verificacao").json()
    passo(f"verificação: íntegro={v['integro']}")
    for p in v["problemas"]:
        passo(f"  - {p}")

    titulo("Resumo (antes do truncamento)")
    bloqueios = Counter(e["payload"]["motivo"] for e in eventos_antes if e["tipo"] == "tentativa_bloqueada")
    passo(f"{len(eventos_antes)} eventos no ledger; {sum(bloqueios.values())} tentativas bloqueadas registradas:")
    for motivo, n in sorted(bloqueios.items()):
        passo(f"  {motivo}: {n}")
    passo(f"checkpoints gravados fora do banco: {len(servico.listar_checkpoints())} "
          f"({dir_checkpoints.relative_to(RAIZ)}/checkpoints.jsonl)")
    conn.close()


if __name__ == "__main__":
    main()
