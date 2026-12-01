"""Demonstração da PoC REF-04 (EP4): política por catálogo, independência entre aprovadores, quórum 3,
cadastro governado, vínculo ao conteúdo, cena adversarial, cena de IA e ledger com checkpoints de Merkle.

Recria o banco da demo (padrão: ref04_demo, separado do banco da API), carrega o snapshot e
executa os cenários em processo, com relógio fixo para que a transcrição seja reproduzível.

A cena de IA usa o mesmo modelo do relatório (10.000 solicitações, seed 42), preparado por
scripts/preparar_modelo.py. Sem modelo válido, a demo encerra com a instrução de preparo; a cena só é
pulada com --sem-modelo. O modelo é ligado apenas na cena de IA, para que as demais cenas mostrem o
piso de forma previsível.

    python scripts/demo.py | tee evidencias/demo_ep4.txt
    python scripts/demo.py --preparar          # treina o modelo completo antes, se ainda não existir
    python scripts/demo.py --sem-modelo        # opt-out explícito da cena de IA
"""
import argparse
import json
import os
import shutil
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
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
from ref04.ia.modelo import ModeloRisco  # noqa: E402
from ref04.modelos import AprovadorEntrada  # noqa: E402
from ref04.servico import Servico  # noqa: E402
from ref04.verificador import verificar_cadeia  # noqa: E402

DSN_ADMIN = os.environ.get("REF04_DSN_ADMIN", "postgresql://postgres:postgres@localhost/ref04_demo")
DSN = os.environ.get("REF04_DSN", "postgresql://ref04_app:ref04@localhost/ref04_demo")
SEGREDO = "segredo-demo"
NASC = "11111101552026100001200000000011"
NASC_2 = "11111101552026100001200000000022"
SERVENTIA = "6ebd7bfa-0bbf-43a8-831e-7d8eb37915e1"
GENITOR = "genitor[b1000000-0000-4000-8000-000000000002].nome"
EQUIPE = {"ana": ("oficial", SERVENTIA), "bruno": ("substituto", SERVENTIA),
          "carla": ("escrevente", SERVENTIA), "rui": ("registrador_externo", "externa")}

INICIO_DEMO = datetime(2026, 11, 6, 13, 0, tzinfo=timezone.utc)   # 10:00 em Brasília
CENA_IA = datetime(2026, 11, 7, 1, 0, tzinfo=timezone.utc)        # 22:00 em Brasília, fora do expediente
VOLUME_MINIMO, VOLUME_MAXIMO = 6, 10
INSTRUCAO_MODELO = ("Prepare o modelo com:\n"
                    "    python scripts/preparar_modelo.py --n 10000 --seed 42\n"
                    "ou rode a demo com --preparar. Para rodar sem a cena de IA, use --sem-modelo.")


class Relogio:
    """Relógio da demo: fixo, avançado explicitamente entre as cenas."""

    def __init__(self, inicio: datetime):
        self.t = inicio

    def __call__(self):
        return self.t

    def avancar(self, **kw):
        self.t += timedelta(**kw)

    def ajustar(self, t: datetime):
        if t < self.t:
            raise ValueError("o relógio da demo só avança")
        self.t = t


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


def carregar_modelo(diretorio: Path, chave_publica: Path) -> ModeloRisco | None:
    """Modelo assinado, ou None se faltar o modelo, a chave pública ou a assinatura não conferir."""
    publica = cripto.carregar_publica_b64(chave_publica) if Path(chave_publica).exists() else None
    return ModeloRisco.carregar(diretorio, publica)


def modelo_ou_encerrar(diretorio: Path, chave_publica: Path) -> ModeloRisco:
    modelo = carregar_modelo(diretorio, chave_publica)
    if modelo is None:
        print(f"Modelo de risco ausente ou inválido em {diretorio} (chave pública: {chave_publica}).\n"
              f"{INSTRUCAO_MODELO}", file=sys.stderr)
        raise SystemExit(2)
    return modelo


def _garantir_banco():
    nome = DSN_ADMIN.rsplit("/", 1)[1]
    with psycopg.connect(DSN_ADMIN.rsplit("/", 1)[0] + "/postgres", autocommit=True) as c:
        if not c.execute("SELECT 1 FROM pg_database WHERE datname = %s", (nome,)).fetchone():
            c.execute(f'CREATE DATABASE "{nome}"')


def argumentos(argv=None):
    ap = argparse.ArgumentParser(description="Demonstração automática da PoC REF-04.")
    ap.add_argument("--modelo", type=Path, default=RAIZ / "modelos", help="diretório do modelo (padrão: modelos)")
    ap.add_argument("--chave-modelo", type=Path, default=RAIZ / "chaves" / "modelo.pub",
                    help="chave pública que assina os metadados do modelo (padrão: chaves/modelo.pub)")
    modo = ap.add_mutually_exclusive_group()
    modo.add_argument("--preparar", action="store_true",
                      help="prepara o modelo completo (10.000 solicitações, seed 42) antes da demo, se preciso")
    modo.add_argument("--sem-modelo", action="store_true", help="pula a cena de IA (opt-out explícito)")
    return ap.parse_args(argv)


def main(argv=None):
    a = argumentos(argv)
    modelo = None
    if not a.sem_modelo:
        if a.preparar:
            import preparar_modelo   # scripts/preparar_modelo.py, no mesmo diretório desta demo
            preparar_modelo.executar(n=10000, seed=42, modelos=a.modelo, chave_publica=a.chave_modelo)
        modelo = modelo_ou_encerrar(a.modelo, a.chave_modelo)

    _garantir_banco()
    db.aplicar_esquema(DSN_ADMIN, recriar=True)
    conn = db.conectar(DSN)
    carregar(conn, FonteSnapshot(RAIZ / "dados" / "snapshot_exemplo.json"))
    dir_checkpoints = RAIZ / "exportado" / "checkpoints_demo"   # fora do banco; recriado a cada execução
    dir_testemunha = RAIZ / "exportado" / "testemunha_demo"     # cópia em outro domínio de confiança (simulado)
    for d in (dir_checkpoints, dir_testemunha):
        shutil.rmtree(d, ignore_errors=True)
    repositorio = checkpoints.RepositorioComTestemunha(checkpoints.Repositorio(dir_checkpoints),
                                                       checkpoints.Repositorio(dir_testemunha))
    rel = Relogio(INICIO_DEMO)
    servico = Servico(conn, cripto.gerar_chave(), ExecutorLocal(), chave_hmac=os.urandom(32),
                      repositorio_checkpoints=repositorio, relogio=rel)
    http = TestClient(criar_app(servico, SEGREDO))
    chaves = {u: cripto.gerar_chave() for u in EQUIPE}
    bootstrap(conn, servico.ledger, [AprovadorEntrada(id=u, nome=u.title(), papel=p, serventia=s,
                                                      chave_publica=cripto.publica_b64(chaves[u]))
                                     for u, (p, s) in EQUIPE.items()])

    def cena(t):
        rel.avancar(minutes=5)
        print(f"\n{'=' * 76}\n{t}\n{'=' * 76}")

    def tok(u):
        papel, serventia = EQUIPE.get(u, ("oficial", SERVENTIA))
        return {"Authorization": f"Bearer {emitir_token(u, papel, SEGREDO, None if papel == 'registrador_externo' else serventia)}"}

    def aprovar(op, u, decisao="aprova"):
        return decidir(http, op, u, chaves[u], decisao, headers=tok("ana"), agora=rel())

    def envelope_assinado(visao, u):
        return assinar_envelope(construir_envelope(visao, u, agora=rel()), chaves[u])

    def pedido(campo, valor, matricula=NASC):
        return {"tipo_operacao": "retificacao", "matricula": matricula,
                "alteracoes": [{"campo": campo, "valor_novo": valor}],
                "finalidade": "corrigir erro material", "justificativa": "documento de origem diverge do assento"}

    def criar(campo, valor, solicitante="carla", matricula=NASC):
        r = http.post("/operacoes", headers=tok(solicitante), json=pedido(campo, valor, matricula))
        return r, r.json().get("id_operacao")

    def executar(op, u="carla"):
        return http.post(f"/operacoes/{op}/execucao", headers=tok(u))

    print("Bootstrap: ana (oficial) e bruno (substituto) da serventia titular, rui (registrador externo), "
          "carla (escrevente, solicitante).")
    print(f"Relógio da demo: início em {INICIO_DEMO.isoformat()} (10:00 em Brasília).")

    cena("1. Caminho feliz: retificação de naturalidade (OP-01, nível 1)")
    r, op1 = criar("registrado.naturalidade", "Florianopolis/SC")
    passo("carla cria a operação", r)
    passo("regras: " + " | ".join(r.json()["justificativa_quorum"]))
    passo("ana aprova (assina o envelope com sua chave local)", aprovar(op1, "ana"))
    passo("carla executa", executar(op1))

    cena("2. Alteração do conteúdo entre as duas aprovações (OP-02, nível 2)")
    r, op2 = criar("registrado.nome", "Helena Ficticia Sorensen Silva")
    passo("carla pede retificação do NOME", r)
    passo("ana aprova", aprovar(op2, "ana"))
    visao_antiga = http.get(f"/operacoes/{op2}", headers=tok("ana")).json()
    r = http.put(f"/operacoes/{op2}", headers=tok("carla"),
                 json=pedido("registrado.nome", "Nome Totalmente Diferente"))
    passo("carla troca o nome depois da 1a aprovação", r)
    passo("bruno aprova a versão que tinha visto antes",
          http.post(f"/operacoes/{op2}/decisoes", json=envelope_assinado(visao_antiga, "bruno")))
    passo("tentativa de executar", executar(op2))
    passo("ana aprova a versão nova", aprovar(op2, "ana"))
    passo("bruno aprova a versão nova", aprovar(op2, "bruno"))
    passo("execução", executar(op2))

    cena("3. Replay, reutilização, autoaprovação e papel fora da vaga")
    r, op3 = criar("dados_nascimento.hora_nascimento", "08:45:00")
    corpo = envelope_assinado(http.get(f"/operacoes/{op3}", headers=tok("ana")).json(), "ana")
    passo("ana aprova", http.post(f"/operacoes/{op3}/decisoes", json=corpo))
    passo("a mesma aprovação é reenviada", http.post(f"/operacoes/{op3}/decisoes", json=corpo))
    passo("a aprovação é usada em outra operação", http.post(f"/operacoes/{op1}/decisoes", json=corpo))
    passo("carla tenta aprovar o próprio pedido", aprovar(op3, "carla"))

    cena("4. Retificação de filiação exige o registrador externo (OP-03, nível 3)")
    r, op4 = criar(GENITOR, "Marta Ficticia Sorensen Lima")
    passo("carla pede retificação do nome do genitor", r)
    passo("vagas pendentes: " + ", ".join(r.json()["vagas_pendentes"]))
    passo("ana (oficial) aprova", aprovar(op4, "ana"))
    passo("bruno (substituto) aprova", aprovar(op4, "bruno"))
    passo("tentativa de executar sem o registrador externo", executar(op4))
    passo("rui (registrador externo) aprova", aprovar(op4, "rui"))
    passo("execução", executar(op4))

    cena("5. Cadastro governado de aprovador (OP-05, nível 3)")
    eva = {"id": "eva", "nome": "Eva", "papel": "substituto", "serventia": SERVENTIA,
           "chave_publica": cripto.publica_b64(cripto.gerar_chave())}
    endosso = lambda u: assinar_envelope(construir_endosso(eva, u, "ref04-gateway", agora=rel()), chaves[u])  # noqa: E731
    passo("ana (oficial) tenta cadastrar eva só com o próprio endosso", cadastrar(http, eva, [endosso("ana")], tok("ana")))
    passo("cadastro com endossos de ana, bruno e rui",
          cadastrar(http, eva, [endosso(u) for u in ("ana", "bruno", "rui")], tok("ana")))

    cena("6. Insider com acesso ao banco altera o conteúdo já aprovado")
    r, op6 = criar("dados_nascimento.tipo_parto", "cesareo")
    passo("ana aprova", aprovar(op6, "ana"))
    with db.conectar(DSN_ADMIN) as c:
        c.execute("UPDATE solicitacoes SET conteudo = jsonb_set(conteudo, '{alteracoes,0,valor_novo}', "
                  "'\"forceps\"') WHERE id_operacao = %s", (op6,))
    passo("UPDATE direto em solicitacoes (valor aprovado trocado)")
    passo("tentativa de executar", executar(op6))

    cena("7. Cena adversarial: insider tenta fechar sozinho uma operação de nível 2")
    r, op7a = criar("registrado.nome", "Helena Sorensen Alterada", solicitante="ana")
    passo("ana (oficial) pede a retificação do NOME (OP-02, nível 2)", r)
    passo("regra registrada: " + r.json()["justificativa_quorum"][-1])
    passo("vagas pendentes: " + ", ".join(r.json()["vagas_pendentes"]))
    passo("ana aprova o próprio pedido (aceito só na vaga de oficial)", aprovar(op7a, "ana"))
    passo("ana aprova de novo, tentando ocupar também a vaga do substituto", aprovar(op7a, "ana"))
    passo("ana tenta executar só com a própria aprovação", executar(op7a, "ana"))
    r, op7b = criar("registrado.nome", "Helena Sorensen Alterada")
    passo("carla pede a mesma retificação; ana é a única aprovadora", r)
    passo("ana aprova", aprovar(op7b, "ana"))
    passo("ana aprova de novo, tentando ocupar a vaga do substituto", aprovar(op7b, "ana"))
    passo("ana tenta executar com uma só aprovação", executar(op7b, "ana"))
    passo("carla troca o nome depois da aprovação de ana",
          http.put(f"/operacoes/{op7b}", headers=tok("carla"), json=pedido("registrado.nome", "Outro Nome Qualquer")))
    passo("bruno aprova a versão nova", aprovar(op7b, "bruno"))
    passo("tentativa de executar: a aprovação de ana não vale mais", executar(op7b))
    for op in (op7a, op7b):
        eventos = http.get(f"/operacoes/{op}/auditoria", headers=tok("rui")).json()["eventos"]
        motivos = [e["payload"]["motivo"] for e in eventos if e["tipo"] == "tentativa_bloqueada"]
        passo(f"ledger da operação {op[:8]}: tentativa_bloqueada registrada para {', '.join(motivos)}")

    if modelo is None:
        cena("8. Cena de IA: PULADA (--sem-modelo, opt-out explícito)")
    else:
        cena("8. Cena de IA: o classificador eleva uma OP-01 para o nível 3")
        meta = modelo.metadados
        passo(f"modelo {modelo.versao} ({meta.get('modelo')}, calibração {meta.get('calibracao')}, "
              f"seed dos dados {meta.get('seed_dados')})")
        passo(f"sha256 do modelo: {meta['sha256']}")
        servico.modelo_risco = modelo
        rel.ajustar(CENA_IA)
        passo(f"relógio em {CENA_IA.isoformat()} (22:00 em Brasília, fora do expediente)")
        carla = {"id": "carla", "papel": "escrevente", "serventia": SERVENTIA}
        retificacao = {"tipo_operacao": "retificacao",
                       "alteracoes": [{"campo": "registrado.naturalidade", "valor_novo": "Sao Jose/SC"}]}

        def sinais():
            return servico.sinais(retificacao, carla, servico.executor.estado_alvo(conn, NASC), 1)

        extras = 0
        while True:
            s = sinais()
            if s["volume_24h"] >= VOLUME_MINIMO:
                previa = modelo.sugerir(s)
                if previa["sugestao"] == 3:
                    break
                if s["volume_24h"] >= VOLUME_MAXIMO:
                    print(f"A cena de IA falhou: com volume {s['volume_24h']} o modelo {modelo.versao} sugere "
                          f"nível {previa['sugestao']}, não 3. Confira o modelo preparado.", file=sys.stderr)
                    raise SystemExit(3)
            criar("registrado.naturalidade", f"Cidade {extras + 1}", matricula=NASC_2)
            extras += 1
        passo(f"carla soma {s['volume_24h']} pedidos nas últimas 24 h"
              + (f" ({extras} criados agora, em outro ato)" if extras else ", contando as cenas anteriores"))
        passo(f"sinais: hora {s['hora']}, volume_24h {s['volume_24h']}, rejeicoes_30d {s['rejeicoes_30d']}, "
              f"conflitos {s['conflitos']} (genitor do ato)")
        passo(f"pré-verificação: sugestão {previa['sugestao']}, probabilidades {previa['probabilidades']}")
        r, op8 = criar("registrado.naturalidade", "Sao Jose/SC")
        v = r.json()
        passo("carla pede retificação de naturalidade (OP-01)", r)
        passo(f"{v['codigo_operacao']}: nível do piso {v['nivel_piso']} -> nível final {v['nivel_final']}")
        passo("vagas pendentes: " + ", ".join(v["vagas_pendentes"]))
        passo("justificativa: " + " | ".join(v["justificativa_quorum"]))
        ia = http.get(f"/operacoes/{op8}/auditoria", headers=tok("rui")).json()["eventos"][0]["payload"]["ia"]
        passo("explicação no ledger: " + ", ".join(f"{c['atributo']} (+{c['contribuicao']})" for c in ia["explicacao"]))
        passo("ana (oficial) aprova", aprovar(op8, "ana"))
        passo("bruno (substituto) aprova", aprovar(op8, "bruno"))
        passo("tentativa de executar sem o registrador externo", executar(op8))
        passo("rui (registrador externo) aprova", aprovar(op8, "rui"))
        passo("execução", executar(op8))

    cena("9. Integridade do ledger com checkpoints de Merkle")
    cp = http.post("/ledger/checkpoints", headers=tok("ana")).json()
    passo(f"ana emite checkpoint sob demanda: {cp['tamanho']} eventos, raiz {cp['raiz'][:16]}...")
    eventos_antes = servico.exportar_ledger()
    v = http.get("/ledger/verificacao").json()
    passo(f"verificação: {v['eventos']} eventos, {len(servico.listar_checkpoints())} checkpoints, "
          f"íntegro={v['integro']}")
    exportacao = RAIZ / "exportado" / "ledger_demo.json"
    exportacao.parent.mkdir(parents=True, exist_ok=True)
    exportacao.write_text(json.dumps(http.get("/ledger/exportacao").json(), ensure_ascii=False, default=str),
                          encoding="utf-8")
    passo(f"exportação íntegra gravada em {exportacao.relative_to(RAIZ)} (entrada de scripts/visualizar.py)")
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
    n_checkpoints = len(servico.listar_checkpoints())
    repositorio.principal.caminho.unlink()
    passo("superusuário apaga também o arquivo de checkpoints do servidor")
    v = http.get("/ledger/verificacao").json()
    passo(f"verificação pela API, só com o servidor: íntegro={v['integro']} (o truncamento passa)")
    rel = verificar_cadeia(servico.exportar_ledger(), servico.chave_publica_servico, servico.listar_checkpoints(),
                           repositorio.testemunha.listar())
    passo(f"verificador com a cópia da testemunha: íntegro={rel.integro}")
    for p in rel.problemas:
        passo(f"  - {p}")

    print(f"\n{'=' * 76}\nResumo (antes do truncamento)\n{'=' * 76}")
    bloqueios = Counter(e["payload"]["motivo"] for e in eventos_antes if e["tipo"] == "tentativa_bloqueada")
    passo(f"{len(eventos_antes)} eventos no ledger; {sum(bloqueios.values())} tentativas bloqueadas registradas:")
    for motivo, n in sorted(bloqueios.items()):
        passo(f"  {motivo}: {n}")
    passo(f"checkpoints gravados fora do banco: {n_checkpoints}, com cópia idêntica na testemunha "
          f"({dir_testemunha.relative_to(RAIZ)}/checkpoints.jsonl)")
    passo("cena de IA: " + ("pulada (--sem-modelo)" if modelo is None else f"modelo {modelo.versao}"))
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
