"""Ferramenta do aprovador.

A chave privada nunca sai da máquina do aprovador. A CLI baixa a operação, RECALCULA
localmente o hash do conteúdo e do ato-alvo e só assina se conferirem com o que o
servidor declara. Assim, um servidor comprometido não consegue fazer o aprovador
assinar uma versão diferente da que ele está vendo.
"""
import argparse
import json
import os
import secrets
import sys
from datetime import timedelta

import httpx

from . import cripto
from .canonico import canonico, hash_canonico
from .modelos import AprovadorEntrada, Envelope, EnvelopeEndosso
from .tempo import agora_utc, iso


class ConteudoNaoConfere(Exception):
    pass


def construir_envelope(visao: dict, aprovador_id: str, decisao: str = "aprova",
                       validade_min: int = 60, agora=None) -> dict:
    if hash_canonico(visao["conteudo"]) != visao["hash_solicitacao"]:
        raise ConteudoNaoConfere("o hash declarado pelo servidor não confere com o conteúdo exibido")
    if hash_canonico(visao["alvo"]) != visao["hash_alvo"]:
        raise ConteudoNaoConfere("o hash do ato-alvo não confere com o estado exibido")
    agora = agora or agora_utc()
    return Envelope(id_operacao=visao["id_operacao"], decisao=decisao,
                    hash_solicitacao=visao["hash_solicitacao"], hash_alvo=visao["hash_alvo"],
                    versao_politica=visao["versao_politica"], finalidade=visao["conteudo"]["finalidade"],
                    audiencia=visao["audiencia"], aprovador_id=aprovador_id, nonce=secrets.token_hex(16),
                    emitido_em=iso(agora), expira_em=iso(agora + timedelta(minutes=validade_min))).model_dump()


def assinar_envelope(envelope: dict, chave) -> dict:
    return {"envelope": envelope, "assinatura": cripto.assinar(chave, canonico(envelope))}


def decidir(cliente: httpx.Client, id_op: str, aprovador_id: str, chave, decisao="aprova",
            validade_min=60, agora=None, headers: dict | None = None) -> httpx.Response:
    """A leitura da operação exige token; o envio da decisão é autenticado pela assinatura."""
    visao = cliente.get(f"/operacoes/{id_op}", headers=headers).raise_for_status().json()
    corpo = assinar_envelope(construir_envelope(visao, aprovador_id, decisao, validade_min, agora), chave)
    return cliente.post(f"/operacoes/{id_op}/decisoes", json=corpo)


def construir_endosso(dados: dict, endossante_id: str, audiencia: str, validade_min: int = 60,
                      agora=None) -> dict:
    """Endosso de cadastro (OP-05): o endossante assina o hash dos dados exatos do novo aprovador."""
    AprovadorEntrada(**dados)   # recusa endossar dados malformados
    agora = agora or agora_utc()
    return EnvelopeEndosso(hash_aprovador=hash_canonico(dados), audiencia=audiencia, endossante_id=endossante_id,
                           nonce=secrets.token_hex(16), emitido_em=iso(agora),
                           expira_em=iso(agora + timedelta(minutes=validade_min))).model_dump()


def cadastrar(cliente: httpx.Client, dados: dict, endossos: list[dict], headers: dict) -> httpx.Response:
    return cliente.post("/aprovadores", json={"aprovador": dados, "endossos": endossos}, headers=headers)


def _resumo_cadastro(dados: dict) -> str:
    return (f"Cadastro de aprovador: {dados['id']} ({dados['nome']}), papel {dados['papel']}, "
            f"serventia {dados['serventia']}\nChave pública: {dados['chave_publica']}\n"
            f"Hash dos dados: {hash_canonico(dados)}")


def _resumo(v: dict) -> str:
    linhas = [f"Operação {v['id_operacao']} ({v['tipo_operacao']}), estado: {v['estado']}",
              f"Ato: {v['conteudo']['matricula']}   Solicitante: {v['conteudo']['solicitante_id']}",
              f"Finalidade: {v['conteudo']['finalidade']}", f"Justificativa: {v['conteudo']['justificativa']}"]
    for a in v["conteudo"]["alteracoes"]:
        linhas.append(f"  {a['campo']}: -> {a['valor_novo']!r}")
    linhas.append(f"Quórum: {len(v['aprovacoes'])}/{v['quorum_exigido']}  ({'; '.join(v['justificativa_quorum'])})")
    if v.get("excecao"):
        linhas.append(f"Exceção: o próprio solicitante ocupa a vaga de {v['excecao']['papel']}, porque ninguém mais "
                      "na serventia tem esse papel; as demais vagas exigem outras pessoas")
    linhas.append(f"Hash da solicitação: {v['hash_solicitacao']}")
    return "\n".join(linhas)


def _cliente(url: str, token: str | None) -> httpx.Client:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return httpx.Client(base_url=url, timeout=20, headers=headers)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ref04-aprovador")
    ap.add_argument("--url", default=os.environ.get("REF04_URL", "http://localhost:8000"))
    ap.add_argument("--token", default=os.environ.get("REF04_TOKEN"), help="JWT do usuário (ou REF04_TOKEN)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("chaves", help="gera o par de chaves do aprovador")
    c.add_argument("--id", required=True)
    c.add_argument("--dir", default="chaves")
    r = sub.add_parser("revisar", help="mostra a operação e confere os hashes localmente")
    r.add_argument("operacao")
    for nome in ("aprovar", "recusar"):
        d = sub.add_parser(nome)
        d.add_argument("operacao")
        d.add_argument("--id", required=True)
        d.add_argument("--chave", required=True)
        d.add_argument("--validade-min", type=int, default=60)
    e = sub.add_parser("endossar", help="assina o endosso de cadastro de um novo aprovador")
    e.add_argument("--id", required=True, help="id do endossante")
    e.add_argument("--chave", required=True)
    e.add_argument("--dados", required=True, help="JSON com id, nome, papel, serventia e chave_publica")
    e.add_argument("--audiencia", default=os.environ.get("REF04_AUDIENCIA", "ref04-gateway"))
    e.add_argument("--validade-min", type=int, default=60)
    e.add_argument("--saida", help="arquivo do endosso (padrão: saída padrão)")
    ca = sub.add_parser("cadastrar-aprovador", help="envia os dados do novo aprovador com os endossos")
    ca.add_argument("--dados", required=True)
    ca.add_argument("--endossos", nargs="+", required=True, help="arquivos gerados por 'endossar'")
    t = sub.add_parser("token", help="emite JWT de desenvolvimento")
    t.add_argument("--usuario", required=True)
    t.add_argument("--papel", required=True)
    t.add_argument("--serventia")
    a = ap.parse_args(argv)

    if a.cmd == "chaves":
        caminho = os.path.join(a.dir, f"{a.id}.key")
        chave = cripto.gerar_chave()
        cripto.salvar_privada(chave, caminho)
        print(json.dumps({"chave_privada": caminho, "chave_publica": cripto.publica_b64(chave)}, indent=2))
        return
    if a.cmd == "token":
        from .api import emitir_token
        print(emitir_token(a.usuario, a.papel, os.environ["REF04_JWT_SECRET"], a.serventia))
        return
    if a.cmd == "endossar":
        dados = json.loads(open(a.dados, encoding="utf-8").read())
        print(_resumo_cadastro(dados), file=sys.stderr)
        endosso = assinar_envelope(construir_endosso(dados, a.id, a.audiencia, a.validade_min),
                                   cripto.carregar_privada(a.chave))
        texto = json.dumps(endosso, indent=2, ensure_ascii=False)
        if a.saida:
            open(a.saida, "w", encoding="utf-8").write(texto)
        else:
            print(texto)
        return
    with _cliente(a.url, a.token) as cli:
        if a.cmd == "cadastrar-aprovador":
            dados = json.loads(open(a.dados, encoding="utf-8").read())
            endossos = [json.loads(open(f, encoding="utf-8").read()) for f in a.endossos]
            resp = cadastrar(cli, dados, endossos, {})
            print(json.dumps(resp.json(), indent=2, ensure_ascii=False))
            sys.exit(0 if resp.is_success else 1)
        try:
            if a.cmd == "revisar":
                v = cli.get(f"/operacoes/{a.operacao}").raise_for_status().json()
                print(_resumo(v))
                construir_envelope(v, "conferencia")  # levanta erro se os hashes não conferirem
                print("Hashes conferidos localmente: OK")
                return
            decisao = "aprova" if a.cmd == "aprovar" else "recusa"
            resp = decidir(cli, a.operacao, a.id, cripto.carregar_privada(a.chave), decisao, a.validade_min)
        except ConteudoNaoConfere as ex:
            print(f"NÃO ASSINADO: {ex}", file=sys.stderr)
            sys.exit(2)
        except httpx.HTTPStatusError as ex:
            print(f"ERRO HTTP {ex.response.status_code}: {ex.response.text}", file=sys.stderr)
            sys.exit(1)
        print(json.dumps(resp.json(), indent=2, ensure_ascii=False))
        sys.exit(0 if resp.is_success else 1)


if __name__ == "__main__":
    main()
