"""AC-51: snapshot real ou tentativa documentada, sempre sem vazar o token."""
import importlib.util
import json

import httpx

from conftest import RAIZ

_spec = importlib.util.spec_from_file_location("snapshot_ref", RAIZ / "scripts" / "snapshot_ref.py")
snapshot_ref = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(snapshot_ref)

URL = "https://ref.exemplo/api/v1"
TOKEN = "segredo-do-ref-123"


def _cliente(transport) -> httpx.Client:
    return httpx.Client(base_url=URL, transport=transport)


def _executar(tmp_path, monkeypatch, cliente=None):
    return snapshot_ref.main(["--saida", str(tmp_path / "snapshot_ref.json"),
                              "--evidencias", str(tmp_path / "evidencias"),
                              "--limite", "2"], cliente=cliente)


def test_deve_exibir_url_sem_credenciais_query_ou_fragmento():
    assert snapshot_ref.url_segura("https://user:senha@ref.exemplo/api?token=x#topo") == \
        "https://ref.exemplo/api"
    assert snapshot_ref.url_segura("") == "ausente"
    assert snapshot_ref.url_segura("sem-url") == "invalida"


def test_deve_gravar_evidencia_e_sair_dois_sem_configuracao(tmp_path, monkeypatch):
    monkeypatch.delenv("REF_API_URL", raising=False)
    monkeypatch.delenv("REF_API_TOKEN", raising=False)

    codigo = _executar(tmp_path, monkeypatch)

    texto = (tmp_path / "evidencias" / "snapshot_ref.txt").read_text(encoding="utf-8")
    assert codigo == 2
    assert "resultado: configuracao ausente" in texto
    assert "url: ausente" in texto and "token: ausente" in texto
    assert "REF_API_URL" in texto and "REF_API_TOKEN" in texto
    assert not (tmp_path / "snapshot_ref.json").exists()


def test_deve_gravar_evidencia_quando_falta_o_token(tmp_path, monkeypatch):
    monkeypatch.setenv("REF_API_URL", URL)
    monkeypatch.delenv("REF_API_TOKEN", raising=False)

    codigo = _executar(tmp_path, monkeypatch)

    texto = (tmp_path / "evidencias" / "snapshot_ref.txt").read_text(encoding="utf-8")
    assert codigo == 2
    assert "url: https://ref.exemplo/api/v1" in texto
    assert "token: ausente" in texto


def test_deve_gravar_o_status_http_sem_vazar_o_token(tmp_path, monkeypatch):
    monkeypatch.setenv("REF_API_URL", URL)
    monkeypatch.setenv("REF_API_TOKEN", TOKEN)
    transporte = httpx.MockTransport(lambda req: httpx.Response(401, json={"detail": "não autorizado"}))

    codigo = _executar(tmp_path, monkeypatch, _cliente(transporte))

    texto = (tmp_path / "evidencias" / "snapshot_ref.txt").read_text(encoding="utf-8")
    assert codigo == 2
    assert "resultado: falha" in texto and "status_http: 401" in texto
    assert TOKEN not in texto
    assert not (tmp_path / "snapshot_ref.json").exists()


def test_deve_limpar_o_token_de_mensagens_de_erro(tmp_path, monkeypatch):
    monkeypatch.setenv("REF_API_URL", URL)
    monkeypatch.setenv("REF_API_TOKEN", TOKEN)

    def falhar(req):
        raise httpx.ConnectError(f"falha com o token {TOKEN}", request=req)

    codigo = _executar(tmp_path, monkeypatch, _cliente(httpx.MockTransport(falhar)))

    texto = (tmp_path / "evidencias" / "snapshot_ref.txt").read_text(encoding="utf-8")
    assert codigo == 2
    assert "ConnectError" in texto and "<oculto>" in texto
    assert TOKEN not in texto


def test_deve_gravar_snapshot_e_resumo_quando_a_api_responde(tmp_path, monkeypatch):
    monkeypatch.setenv("REF_API_URL", URL)
    monkeypatch.setenv("REF_API_TOKEN", TOKEN)

    def responder(req):
        if req.url.path.endswith("/atos") and req.url.params.get("limit") == "2":
            return httpx.Response(200, json=[{"matricula": "A1"}, {"matricula": "A2"}])
        return httpx.Response(200, json={"matricula": req.url.path.rsplit("/", 1)[-1], "campos": {}})

    codigo = _executar(tmp_path, monkeypatch, _cliente(httpx.MockTransport(responder)))

    dados = json.loads((tmp_path / "snapshot_ref.json").read_text(encoding="utf-8"))
    texto = (tmp_path / "evidencias" / "snapshot_ref.txt").read_text(encoding="utf-8")
    assert codigo == 0
    assert [a["matricula"] for a in dados["atos"]] == ["A1", "A2"]
    assert dados["meta"]["url"] == URL
    assert "resultado: sucesso" in texto and "atos: 2" in texto
    assert "token: presente" in texto and TOKEN not in texto


def test_deve_gravar_evidencia_com_limite_invalido(tmp_path, monkeypatch):
    monkeypatch.setenv("REF_API_URL", URL)
    monkeypatch.setenv("REF_API_TOKEN", TOKEN)

    codigo = snapshot_ref.main(["--saida", str(tmp_path / "snapshot_ref.json"),
                                "--evidencias", str(tmp_path / "evidencias"),
                                "--limite", "0"])

    texto = (tmp_path / "evidencias" / "snapshot_ref.txt").read_text(encoding="utf-8")
    assert codigo == 2
    assert "resultado: configuracao invalida" in texto and "limite: 0" in texto


def test_deve_registrar_snapshot_vazio_sem_esconder_o_resultado(tmp_path, monkeypatch):
    monkeypatch.setenv("REF_API_URL", URL)
    monkeypatch.setenv("REF_API_TOKEN", TOKEN)
    transporte = httpx.MockTransport(lambda req: httpx.Response(200, json=[]))

    codigo = _executar(tmp_path, monkeypatch, _cliente(transporte))

    dados = json.loads((tmp_path / "snapshot_ref.json").read_text(encoding="utf-8"))
    texto = (tmp_path / "evidencias" / "snapshot_ref.txt").read_text(encoding="utf-8")
    assert codigo == 0
    assert dados["atos"] == []
    assert "resultado: sucesso" in texto and "atos: 0" in texto
    assert "observacao: a API respondeu sem atos para este token" in texto
