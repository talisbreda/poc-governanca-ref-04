"""AC-49: a demo não pula a cena de IA em silêncio. Sem modelo válido, encerra com a instrução de
preparo antes de tocar no banco; só --sem-modelo dispensa o modelo."""
import importlib.util
import json

import pytest

from conftest import RAIZ
from ref04 import cripto

_spec = importlib.util.spec_from_file_location("demo", RAIZ / "scripts" / "demo.py")
demo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(demo)


def _encerrar(argv, capsys):
    with pytest.raises(SystemExit) as saida:
        demo.main(argv)
    return saida.value.code, capsys.readouterr().err


def test_deve_encerrar_com_a_instrucao_de_preparo_quando_o_modelo_esta_ausente(tmp_path, capsys):
    argv = ["--modelo", str(tmp_path / "modelos"), "--chave-modelo", str(tmp_path / "modelo.pub")]

    codigo, erro = _encerrar(argv, capsys)

    assert codigo == 2
    assert "python scripts/preparar_modelo.py --n 10000 --seed 42" in erro
    assert "--preparar" in erro and "--sem-modelo" in erro


def test_deve_encerrar_quando_os_metadados_do_modelo_nao_estao_assinados(tmp_path, capsys):
    modelos = tmp_path / "modelos"
    modelos.mkdir()
    (modelos / "modelo.joblib").write_bytes(b"nao e um modelo")
    (modelos / "metadados.json").write_text(json.dumps({"sha256": "0" * 64}), encoding="utf-8")
    cripto.salvar_publica(cripto.gerar_chave(), tmp_path / "modelo.pub")
    argv = ["--modelo", str(modelos), "--chave-modelo", str(tmp_path / "modelo.pub")]

    codigo, erro = _encerrar(argv, capsys)

    assert codigo == 2 and "Modelo de risco ausente ou inválido" in erro


def test_nao_deve_aceitar_preparar_e_sem_modelo_quando_usados_juntos(capsys):
    codigo, erro = _encerrar(["--preparar", "--sem-modelo"], capsys)

    assert codigo == 2 and "not allowed with" in erro


def test_deve_dispensar_o_modelo_somente_quando_sem_modelo_e_informado():
    padrao, opt_out = demo.argumentos([]), demo.argumentos(["--sem-modelo"])

    assert (padrao.sem_modelo, opt_out.sem_modelo) == (False, True)
