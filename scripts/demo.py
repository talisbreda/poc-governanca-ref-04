"""Demonstração da EP2: núcleo de aprovação, vínculo ao conteúdo e ledger verificável.

Recria o banco, carrega o snapshot e executa os cenários em processo.
    python scripts/demo.py
"""
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

import warnings  # noqa: E402

warnings.filterwarnings("ignore", category=DeprecationWarning)
from fastapi.testclient import TestClient  # noqa: E402

from ref04 import cripto, db  # noqa: E402
from ref04.api import criar_app, emitir_token  # noqa: E402
from ref04.carga import carregar  # noqa: E402
from ref04.cli import assinar_envelope, construir_envelope, decidir  # noqa: E402
from ref04.executores import ExecutorLocal  # noqa: E402
from ref04.fontes import FonteSnapshot  # noqa: E402
from ref04.servico import Servico  # noqa: E402

DSN_ADMIN = os.environ.get("REF04_DSN_ADMIN", "postgresql://postgres:postgres@localhost/ref04")
DSN = os.environ.get("REF04_DSN", "postgresql://ref04_app:ref04@localhost/ref04")
SEGREDO = "segredo-demo"
NASC = "11111101552026100001200000000011"


def titulo(t):
    print(f"\n{'=' * 72}\n{t}\n{'=' * 72}")


def passo(t, r=None):
    if r is None:
        print(f"  {t}")
        return
    corpo = r.json()
    res = (f"BLOQUEADO ({corpo['bloqueado']})" if r.status_code == 409 else
           f"estado={corpo.get('estado')} aprovações={corpo.get('aprovacoes')}/{corpo.get('quorum_exigido')}")
    print(f"  {t:<58} -> {res}")


def main():
    db.aplicar_esquema(DSN_ADMIN, recriar=True)
    conn = db.conectar(DSN)
    carregar(conn, FonteSnapshot(RAIZ / "dados" / "snapshot_exemplo.json"))
    servico = Servico(conn, cripto.gerar_chave(), ExecutorLocal(), chave_hmac=os.urandom(32))
    http = TestClient(criar_app(servico, SEGREDO))
    tok = lambda u, p: {"Authorization": f"Bearer {emitir_token(u, p, SEGREDO)}"}  # noqa: E731
    chaves = {}
    for uid, papel in [("ana", "oficial"), ("bruno", "substituto"), ("carla", "escrevente")]:
        chaves[uid] = cripto.gerar_chave()
        http.post("/aprovadores", headers=tok("ana", "oficial"), json={
            "id": uid, "nome": uid.title(), "papel": papel, "serventia": "serventia-demo",
            "chave_publica": cripto.publica_b64(chaves[uid])})
    print("Aprovadores: ana (oficial), bruno (substituto). Solicitante: carla (escrevente).")

    def criar(alteracoes):
        return http.post("/operacoes", headers=tok("carla", "escrevente"), json={
            "tipo_operacao": "retificacao", "matricula": NASC, "alteracoes": alteracoes,
            "finalidade": "corrigir erro material", "justificativa": "documento de origem diverge do assento"})

    titulo("1. Caminho feliz: retificação de atributo não identificador (quórum 1)")
    r = criar([{"campo": "registrado.naturalidade", "valor_novo": "Florianopolis/SC"}])
    op1 = r.json()["id_operacao"]
    passo("carla cria a operação", r)
    passo("regras: " + " | ".join(r.json()["justificativa_quorum"]))
    passo("ana aprova (assina o envelope com sua chave local)", decidir(http, op1, "ana", chaves["ana"]))
    passo("carla executa", http.post(f"/operacoes/{op1}/execucao", headers=tok("carla", "escrevente")))

    titulo("2. Alteração do conteúdo entre as duas aprovações (quórum 2)")
    r = criar([{"campo": "registrado.nome", "valor_novo": "Helena Ficticia Sorensen Silva"}])
    op2 = r.json()["id_operacao"]
    passo("carla pede retificação do NOME", r)
    passo("ana aprova", decidir(http, op2, "ana", chaves["ana"]))
    visao_antiga = http.get(f"/operacoes/{op2}").json()
    r = http.put(f"/operacoes/{op2}", headers=tok("carla", "escrevente"), json={
        "tipo_operacao": "retificacao", "matricula": NASC,
        "alteracoes": [{"campo": "registrado.nome", "valor_novo": "Nome Totalmente Diferente"}],
        "finalidade": "corrigir erro material", "justificativa": "documento de origem diverge do assento"})
    passo("carla troca o nome depois da 1a aprovação", r)
    env = construir_envelope(visao_antiga, "bruno")
    passo("bruno aprova a versão que tinha visto antes",
          http.post(f"/operacoes/{op2}/decisoes", json=assinar_envelope(env, chaves["bruno"])))
    passo("tentativa de executar", http.post(f"/operacoes/{op2}/execucao", headers=tok("carla", "escrevente")))
    passo("ana aprova a versão nova", decidir(http, op2, "ana", chaves["ana"]))
    passo("bruno aprova a versão nova", decidir(http, op2, "bruno", chaves["bruno"]))
    passo("execução", http.post(f"/operacoes/{op2}/execucao", headers=tok("carla", "escrevente")))

    titulo("3. Replay, reutilização em outra operação e autoaprovação")
    r = criar([{"campo": "dados_nascimento.hora_nascimento", "valor_novo": "08:45:00"}])
    op3 = r.json()["id_operacao"]
    corpo = assinar_envelope(construir_envelope(http.get(f"/operacoes/{op3}").json(), "ana"), chaves["ana"])
    passo("ana aprova", http.post(f"/operacoes/{op3}/decisoes", json=corpo))
    passo("a mesma aprovação é reenviada", http.post(f"/operacoes/{op3}/decisoes", json=corpo))
    passo("a aprovação é usada em outra operação", http.post(f"/operacoes/{op1}/decisoes", json=corpo))
    passo("carla tenta aprovar o próprio pedido", decidir(http, op3, "carla", chaves["carla"]))

    titulo("4. Insider com acesso ao banco altera o conteúdo já aprovado")
    r = criar([{"campo": "dados_nascimento.tipo_parto", "valor_novo": "cesareo"}])
    op4 = r.json()["id_operacao"]
    passo("ana aprova", decidir(http, op4, "ana", chaves["ana"]))
    with db.conectar(DSN_ADMIN) as c:
        c.execute("UPDATE solicitacoes SET conteudo = jsonb_set(conteudo, '{alteracoes,0,valor_novo}', "
                  "'\"forceps\"') WHERE id_operacao = %s", (op4,))
    passo("UPDATE direto em solicitacoes (valor aprovado trocado)")
    passo("tentativa de executar", http.post(f"/operacoes/{op4}/execucao", headers=tok("carla", "escrevente")))

    titulo("5. Integridade do ledger")
    v = http.get("/ledger/verificacao").json()
    passo(f"verificação: {v['eventos']} eventos, íntegro={v['integro']}")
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
        c.execute("UPDATE eventos SET payload = jsonb_set(payload, '{executado_por}', '\"ana\"') "
                  "WHERE tipo = 'operacao_executada' AND id_operacao = %s", (op1,))
        c.execute("ALTER TABLE eventos ENABLE TRIGGER eventos_sem_alteracao")
    passo("superusuário desliga o trigger e troca quem executou a operação 1")
    v = http.get("/ledger/verificacao").json()
    passo(f"verificação: íntegro={v['integro']}")
    for p in v["problemas"]:
        passo(f"  - {p}")

    titulo("Resumo")
    eventos = servico.exportar_ledger()
    bloqueios = [e["payload"]["motivo"] for e in eventos if e["tipo"] == "tentativa_bloqueada"]
    passo(f"{len(eventos)} eventos no ledger; {len(bloqueios)} tentativas bloqueadas e registradas:")
    for m in sorted(set(bloqueios)):
        passo(f"  {m}: {bloqueios.count(m)}")


if __name__ == "__main__":
    main()
