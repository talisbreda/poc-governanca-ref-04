"""Testemunha de checkpoints: segunda cópia fora do servidor, comparada pelo verificador independente."""
import copy
import json
import logging

import pytest

from ref04 import checkpoints, cripto, verificador
from ref04.api import repositorio_de_checkpoints
from ref04.checkpoints import Repositorio, RepositorioComTestemunha
from ref04.tempo import agora_utc


def _checkpoint(tamanho=3, chave=None):
    chave = chave or cripto.gerar_chave()
    eventos = [{"hash_evento": f"{i:064x}"} for i in range(1, tamanho + 1)]
    return checkpoints.emitir(eventos, chave, agora_utc())


def _composto(tmp_path, testemunha=None):
    principal = Repositorio(tmp_path / "servidor")
    return RepositorioComTestemunha(principal, testemunha or Repositorio(tmp_path / "testemunha"))


def _bytes(repositorio):
    return repositorio.caminho.read_bytes()


# ---------- repositório composto ----------

def test_deve_gravar_copias_identicas_quando_ha_testemunha(tmp_path):
    repo = _composto(tmp_path)

    repo.gravar(_checkpoint(3))
    repo.gravar(_checkpoint(5))

    assert _bytes(repo.principal) == _bytes(repo.testemunha)
    assert len(repo.testemunha.listar()) == 2


def test_deve_gravar_no_servidor_e_registrar_log_quando_a_testemunha_esta_indisponivel(tmp_path, caplog):
    ocupado = tmp_path / "ocupado"
    ocupado.write_text("não é diretório")
    repo = _composto(tmp_path, testemunha=Repositorio(ocupado))

    with caplog.at_level(logging.ERROR, logger="ref04.checkpoints"):
        repo.gravar(_checkpoint(3))

    assert len(repo.principal.listar()) == 1
    assert "testemunha" in caplog.text and str(ocupado) in caplog.text


def test_deve_entregar_a_copia_a_testemunha_e_relancar_o_erro_quando_o_servidor_falha(tmp_path):
    ocupado = tmp_path / "ocupado"
    ocupado.write_text("não é diretório")
    repo = RepositorioComTestemunha(Repositorio(ocupado), Repositorio(tmp_path / "testemunha"))

    with pytest.raises(OSError):
        repo.gravar(_checkpoint(3))

    assert len(repo.testemunha.listar()) == 1


def test_deve_evitar_duplicado_nas_duas_copias_quando_o_ultimo_do_servidor_e_igual(tmp_path):
    repo = _composto(tmp_path)
    cp = _checkpoint(3)

    assert repo.gravar_se_novo(cp) is True
    assert repo.gravar_se_novo(cp) is False

    assert len(repo.principal.listar()) == 1 and len(repo.testemunha.listar()) == 1


def test_deve_ler_so_o_servidor_quando_lista_ou_pede_o_ultimo(tmp_path):
    repo = _composto(tmp_path)
    repo.testemunha.gravar(_checkpoint(7))

    assert repo.listar() == [] and repo.ultimo() is None
    assert repo.caminho == repo.principal.caminho


# ---------- configuração por ambiente ----------

def test_deve_usar_so_o_servidor_quando_a_testemunha_nao_esta_configurada(tmp_path):
    for env in ({"REF04_DIR_CHECKPOINTS": str(tmp_path / "cps")},
                {"REF04_DIR_CHECKPOINTS": str(tmp_path / "cps"), "REF04_DIR_TESTEMUNHA": "  "}):
        assert type(repositorio_de_checkpoints(env)) is Repositorio


def test_deve_montar_o_repositorio_composto_quando_a_testemunha_esta_configurada(tmp_path):
    env = {"REF04_DIR_CHECKPOINTS": str(tmp_path / "cps"), "REF04_DIR_TESTEMUNHA": str(tmp_path / "test")}

    repo = repositorio_de_checkpoints(env)

    assert isinstance(repo, RepositorioComTestemunha)
    assert repo.testemunha.caminho.parent == tmp_path / "test"


def test_deve_subir_sem_testemunha_e_avisar_quando_o_diretorio_e_o_mesmo(tmp_path, caplog):
    env = {"REF04_DIR_CHECKPOINTS": str(tmp_path / "cps"), "REF04_DIR_TESTEMUNHA": str(tmp_path / "x" / ".." / "cps")}

    with caplog.at_level(logging.WARNING, logger="ref04.api"):
        repo = repositorio_de_checkpoints(env)

    assert type(repo) is Repositorio
    assert "mesmo diretório" in caplog.text


# ---------- integração com o serviço ----------

def _ligar_testemunha(amb, diretorio):
    repo = RepositorioComTestemunha(amb.repositorio, Repositorio(diretorio))
    amb.servico.repositorio_checkpoints = repo
    return repo


def _executar_nivel_1(amb):
    op = amb.criar()
    amb.decidir(op["id_operacao"], "ana")
    return amb.executar(op["id_operacao"])


def test_deve_copiar_para_a_testemunha_os_checkpoints_de_termino_e_periodico(amb, tmp_path):
    repo = _ligar_testemunha(amb, tmp_path / "testemunha")

    _executar_nivel_1(amb)
    amb.criar()
    amb.relogio.avancar(seconds=600)
    periodico = amb.servico.emitir_checkpoint_se_necessario(300)

    assert periodico is not None
    assert len(repo.testemunha.listar()) == 2
    assert _bytes(repo.principal) == _bytes(repo.testemunha)


def test_deve_concluir_a_operacao_quando_a_testemunha_esta_indisponivel(amb, tmp_path, caplog):
    ocupado = tmp_path / "ocupado"
    ocupado.write_text("não é diretório")
    _ligar_testemunha(amb, ocupado)

    with caplog.at_level(logging.ERROR, logger="ref04.checkpoints"):
        r = _executar_nivel_1(amb)

    assert r.status_code == 200 and r.json()["estado"] == "executada"
    assert len(amb.repositorio.listar()) == 1
    assert "testemunha" in caplog.text


# ---------- verificador independente ----------

def _ledger_com_testemunha(amb, tmp_path):
    repo = _ligar_testemunha(amb, tmp_path / "testemunha")
    _executar_nivel_1(amb)
    _executar_nivel_1(amb)
    return (amb.servico.exportar_ledger(), repo.principal.listar(), repo.testemunha.listar(),
            amb.servico.chave_publica_servico)


def test_deve_detectar_o_truncamento_pela_testemunha_quando_o_arquivo_do_servidor_foi_apagado(amb, tmp_path):
    eventos, _, testemunha, chave = _ledger_com_testemunha(amb, tmp_path)
    truncado = eventos[:-2]

    so_servidor = verificador.verificar_cadeia(truncado, chave, [])
    com_testemunha = verificador.verificar_cadeia(truncado, chave, [], testemunha)

    assert so_servidor.integro
    assert not com_testemunha.integro
    assert any(p.startswith("truncamento") for p in com_testemunha.problemas)
    assert any("presente na testemunha e ausente no servidor" in p for p in com_testemunha.problemas)


def test_deve_apontar_problema_quando_um_checkpoint_da_testemunha_falta_no_servidor(amb, tmp_path):
    eventos, servidor, testemunha, chave = _ledger_com_testemunha(amb, tmp_path)

    rel = verificador.verificar_cadeia(eventos, chave, servidor[:-1], testemunha)

    n = testemunha[-1]["tamanho"]
    assert rel.problemas == [f"checkpoint de {n} eventos presente na testemunha e ausente no servidor"]


def test_deve_apontar_problema_quando_a_raiz_difere_entre_as_copias(amb, tmp_path):
    eventos, servidor, testemunha, chave = _ledger_com_testemunha(amb, tmp_path)
    adulterada = copy.deepcopy(testemunha)
    adulterada[-1]["raiz"] = "00" * 32

    rel = verificador.verificar_cadeia(eventos, chave, servidor, adulterada)

    n = testemunha[-1]["tamanho"]
    assert f"checkpoint de {n} eventos com raiz diferente no servidor e na testemunha" in rel.problemas
    assert f"assinatura do checkpoint de {n} eventos inválida" in rel.problemas


def test_deve_avisar_sem_comprometer_a_integridade_quando_falta_checkpoint_so_na_testemunha(amb, tmp_path):
    eventos, servidor, testemunha, chave = _ledger_com_testemunha(amb, tmp_path)

    rel = verificador.verificar_cadeia(eventos, chave, servidor, testemunha[:-1])

    assert rel.integro
    assert rel.avisos == [f"checkpoint de {servidor[-1]['tamanho']} eventos ausente na testemunha"]


def test_nao_deve_apontar_divergencia_quando_um_checkpoint_se_repete_numa_copia(amb, tmp_path):
    eventos, servidor, testemunha, chave = _ledger_com_testemunha(amb, tmp_path)

    rel = verificador.verificar_cadeia(eventos, chave, servidor, testemunha + [testemunha[-1]])

    assert rel.integro and rel.avisos == []


def test_deve_apontar_assinatura_invalida_quando_o_checkpoint_esta_so_na_testemunha(amb, tmp_path):
    eventos, servidor, testemunha, chave = _ledger_com_testemunha(amb, tmp_path)
    forjado = checkpoints.emitir(eventos, cripto.gerar_chave(), agora_utc())

    rel = verificador.verificar_cadeia(eventos, chave, servidor, testemunha + [forjado])

    assert f"assinatura do checkpoint de {forjado['tamanho']} eventos inválida" in rel.problemas


def test_deve_validar_a_prova_com_um_checkpoint_que_so_a_testemunha_guarda(amb, tmp_path):
    eventos, _, testemunha, chave = _ledger_com_testemunha(amb, tmp_path)
    tamanho = testemunha[-1]["tamanho"]

    prova = checkpoints.prova(eventos, 2, tamanho)

    assert verificador.verificar_prova(prova, verificador.unir_fontes([], testemunha), chave)


# ---------- CLI do verificador ----------

def _jsonl(caminho, linhas):
    caminho.write_text("".join(json.dumps(x) + "\n" for x in linhas), encoding="utf-8")
    return str(caminho)


def test_deve_mostrar_as_duas_fontes_e_o_aviso_quando_a_cli_recebe_a_testemunha(amb, tmp_path, capsys):
    eventos, servidor, testemunha, chave = _ledger_com_testemunha(amb, tmp_path)
    args = [_jsonl(tmp_path / "l.jsonl", eventos), "--chave-servico", chave,
            "--checkpoints", _jsonl(tmp_path / "s.jsonl", servidor),
            "--testemunha", _jsonl(tmp_path / "t.jsonl", testemunha[:-1])]

    with pytest.raises(SystemExit) as saida:
        verificador.main(args)

    texto = capsys.readouterr().out
    assert saida.value.code == 0
    resumo = f"{len(servidor)} checkpoints do servidor e {len(testemunha) - 1} da testemunha verificados: ÍNTEGRO"
    assert resumo in texto
    assert " aviso: checkpoint de" in texto


def test_deve_sair_com_erro_quando_a_testemunha_revela_o_truncamento_na_cli(amb, tmp_path, capsys):
    eventos, _, testemunha, chave = _ledger_com_testemunha(amb, tmp_path)
    args = [_jsonl(tmp_path / "l.jsonl", eventos[:-2]), "--chave-servico", chave,
            "--checkpoints", _jsonl(tmp_path / "s.jsonl", []),
            "--testemunha", _jsonl(tmp_path / "t.jsonl", testemunha)]

    with pytest.raises(SystemExit) as saida:
        verificador.main(args)

    assert saida.value.code == 1
    assert "truncamento" in capsys.readouterr().out
