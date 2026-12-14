"""Testes das regras de negócio (caixa-preta).

Usamos partição de equivalência (valores válidos e inválidos) e valor-limite
(0 e 3 de açúcar, R$ 50,00, 30 preparos, reservatório cheio).
"""
from datetime import date

import pytest

from app.database import Repositorio
from app.servico import ErroMaquina, Maquina


def codigo_do_erro(funcao, *args):
    with pytest.raises(ErroMaquina) as erro:
        funcao(*args)
    return erro.value.status_http, erro.value.codigo


def fazer_pedido_concluido(maquina, relogio, produto_id=1):
    maquina.inserir_credito(10)
    maquina.criar_pedido(produto_id, 0)
    relogio.avancar(60)
    maquina.devolver_troco()  # evita acumular crédito acima de R$ 50


# ---------- RN01 - crédito ----------
@pytest.mark.parametrize("valor", [0.5, 1, 2, 5, 10, 20])
def test_credito_aceita_valores_validos(maquina, valor):
    assert maquina.inserir_credito(valor)["credito"] == valor


@pytest.mark.parametrize("valor", [0, 0.25, 3, 50, -1])
def test_credito_recusa_valores_invalidos(maquina, valor):
    assert codigo_do_erro(maquina.inserir_credito, valor) == (400, "VALOR_INVALIDO")


def test_credito_limite_exato_de_50_reais(maquina):
    maquina.inserir_credito(20)
    maquina.inserir_credito(20)
    maquina.inserir_credito(10)
    assert maquina.status()["credito"] == 50.0
    assert codigo_do_erro(maquina.inserir_credito, 0.5) == (400, "CREDITO_EXCEDIDO")


# ---------- RN02, RN03, RN04 - pedido ----------
def test_pedido_desconta_credito_e_estoque(maquina):
    maquina.inserir_credito(10)
    pedido = maquina.criar_pedido(4, 2)
    assert pedido["status"] == "EM_PREPARO"
    assert pedido["creditoRestante"] == 3.5
    estoque = {r["item"]: r["atual"] for r in maquina.estoque()["reservatorios"]}
    assert estoque == {"agua": 1960, "cafe": 492, "leite": 900,
                       "chocolate": 395, "acucar": 290, "copos": 49}


@pytest.mark.parametrize("acucar", [0, 3])
def test_acucar_nos_limites_validos(maquina, acucar):
    maquina.inserir_credito(10)
    assert maquina.criar_pedido(1, acucar)["acucar"] == acucar


@pytest.mark.parametrize("acucar", [-1, 4])
def test_acucar_fora_dos_limites(maquina, acucar):
    maquina.inserir_credito(10)
    assert codigo_do_erro(maquina.criar_pedido, 1, acucar) == (400, "ACUCAR_INVALIDO")


def test_bebida_inexistente(maquina):
    assert codigo_do_erro(maquina.criar_pedido, 99, 0) == (404, "PRODUTO_INEXISTENTE")


def test_credito_insuficiente(maquina):
    maquina.inserir_credito(2)
    assert codigo_do_erro(maquina.criar_pedido, 1, 0) == (402, "CREDITO_INSUFICIENTE")


def test_maquina_ocupada_durante_preparo(maquina):
    maquina.inserir_credito(20)
    maquina.criar_pedido(1, 0)
    assert codigo_do_erro(maquina.criar_pedido, 1, 0) == (409, "MAQUINA_OCUPADA")


def test_preparo_conclui_apos_o_tempo_da_receita(maquina, relogio):
    maquina.inserir_credito(10)
    pedido = maquina.criar_pedido(1, 0)  # expresso: 5 segundos
    relogio.avancar(4)
    assert maquina.consultar_pedido(pedido["id"])["status"] == "EM_PREPARO"
    relogio.avancar(1)
    assert maquina.consultar_pedido(pedido["id"])["status"] == "CONCLUIDO"
    assert maquina.status()["estado"] == "PRONTA"


def test_estoque_insuficiente_e_cardapio_indisponivel(relogio):
    repo = Repositorio(":memory:")
    repo.alterar_estoque({"copos": -50})
    maquina = Maquina(repo, relogio)
    assert all(not p["disponivel"] for p in maquina.cardapio())
    maquina.inserir_credito(10)
    assert codigo_do_erro(maquina.criar_pedido, 1, 0) == (409, "ESTOQUE_INSUFICIENTE")


def test_pedido_inexistente(maquina):
    assert codigo_do_erro(maquina.consultar_pedido, 42) == (404, "PEDIDO_INEXISTENTE")


# ---------- RN05 e RN06 - cancelamento e troco ----------
def test_cancelamento_devolve_credito_mas_nao_ingredientes(maquina):
    maquina.inserir_credito(10)
    pedido = maquina.criar_pedido(1, 0)
    resposta = maquina.cancelar_pedido(pedido["id"])
    assert resposta["credito"] == 10.0
    assert maquina.status()["estado"] == "PRONTA"
    copos = maquina.estoque()["reservatorios"][-1]["atual"]
    assert copos == 49


def test_nao_cancela_pedido_concluido(maquina, relogio):
    fazer_pedido_concluido(maquina, relogio)
    assert codigo_do_erro(maquina.cancelar_pedido, 1) == (409, "PEDIDO_NAO_CANCELAVEL")


def test_troco_zera_credito(maquina):
    maquina.inserir_credito(5)
    assert maquina.devolver_troco() == {"valorDevolvido": 5.0, "credito": 0.0}


# ---------- RN07 e RN08 - limpeza e manutenção ----------
def test_aguardando_limpeza_no_30o_preparo(maquina, relogio):
    for _ in range(29):
        fazer_pedido_concluido(maquina, relogio)
    assert maquina.status()["estado"] == "PRONTA"
    fazer_pedido_concluido(maquina, relogio)
    assert maquina.status()["estado"] == "AGUARDANDO_LIMPEZA"
    assert codigo_do_erro(maquina.criar_pedido, 1, 0) == (503, "MAQUINA_INDISPONIVEL")

    maquina.alterar_manutencao(True)
    maquina.registrar_limpeza()
    assert maquina.alterar_manutencao(False) == {"estado": "PRONTA"}


def test_sair_sem_limpar_volta_a_aguardar_limpeza(maquina, relogio):
    for _ in range(30):
        fazer_pedido_concluido(maquina, relogio)
    maquina.alterar_manutencao(True)
    assert maquina.alterar_manutencao(False) == {"estado": "AGUARDANDO_LIMPEZA"}


def test_nao_entra_em_manutencao_preparando(maquina):
    maquina.inserir_credito(10)
    maquina.criar_pedido(1, 0)
    assert codigo_do_erro(maquina.alterar_manutencao, True) == (409, "ESTADO_INVALIDO")


def test_limpeza_e_saida_exigem_manutencao(maquina):
    assert codigo_do_erro(maquina.registrar_limpeza) == (409, "FORA_DE_MANUTENCAO")
    assert codigo_do_erro(maquina.alterar_manutencao, False) == (409, "FORA_DE_MANUTENCAO")


def test_credito_bloqueado_em_manutencao(maquina):
    maquina.alterar_manutencao(True)
    assert codigo_do_erro(maquina.inserir_credito, 1) == (503, "MAQUINA_INDISPONIVEL")


# ---------- RN09 - reabastecimento ----------
def test_reabastecer_ate_a_capacidade_exata(maquina):
    maquina.inserir_credito(10)
    maquina.criar_pedido(1, 0)
    maquina.cancelar_pedido(1)
    maquina.alterar_manutencao(True)
    assert maquina.reabastecer("copos", 1)["atual"] == 50
    assert codigo_do_erro(maquina.reabastecer, "copos", 1) == (422, "CAPACIDADE_EXCEDIDA")


def test_reabastecer_validacoes(maquina):
    assert codigo_do_erro(maquina.reabastecer, "agua", 1) == (409, "FORA_DE_MANUTENCAO")
    maquina.alterar_manutencao(True)
    assert codigo_do_erro(maquina.reabastecer, "vinho", 1) == (404, "ITEM_INEXISTENTE")
    assert codigo_do_erro(maquina.reabastecer, "agua", 0) == (400, "QUANTIDADE_INVALIDA")


# ---------- RN10 - preço ----------
def test_alterar_preco(maquina):
    assert maquina.alterar_preco(1, 4.25)["preco"] == 4.25
    assert maquina.cardapio()[0]["preco"] == 4.25
    assert codigo_do_erro(maquina.alterar_preco, 1, 0) == (400, "PRECO_INVALIDO")
    assert codigo_do_erro(maquina.alterar_preco, 99, 5) == (404, "PRODUTO_INEXISTENTE")


# ---------- RN12 - relatório ----------
def test_relatorio_ignora_cancelados(maquina, relogio):
    fazer_pedido_concluido(maquina, relogio, 4)
    fazer_pedido_concluido(maquina, relogio, 4)
    maquina.inserir_credito(5)
    maquina.criar_pedido(1, 0)
    maquina.cancelar_pedido(3)
    rel = maquina.relatorio(date(2026, 3, 10), date(2026, 3, 10))
    assert rel["quantidadeTotal"] == 2
    assert rel["faturamentoTotal"] == 13.0
    assert rel["porBebida"] == [{"produto": "Cappuccino", "quantidade": 2, "faturamento": 13.0}]


def test_relatorio_fora_do_periodo_e_periodo_invalido(maquina, relogio):
    fazer_pedido_concluido(maquina, relogio)
    assert maquina.relatorio(date(2026, 4, 1), date(2026, 4, 30))["quantidadeTotal"] == 0
    assert codigo_do_erro(maquina.relatorio, date(2026, 4, 2), date(2026, 4, 1)) == \
        (400, "PERIODO_INVALIDO")


# ---------- persistência ----------
def test_dados_sobrevivem_a_reinicializacao(tmp_path, relogio):
    arquivo = str(tmp_path / "teste.db")
    Maquina(Repositorio(arquivo), relogio).inserir_credito(5)
    reiniciada = Maquina(Repositorio(arquivo), relogio)
    assert reiniciada.status()["credito"] == 5.0
