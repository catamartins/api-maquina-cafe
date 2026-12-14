"""Testes de integração: chamam as rotas HTTP de verdade."""
import pytest
from fastapi.testclient import TestClient

import app.main as main


@pytest.fixture
def cliente(maquina):
    main.maquina = maquina  # troca pela máquina de teste (banco em memória)
    return TestClient(main.app)


@pytest.fixture
def token(cliente):
    resposta = cliente.post("/operador/login",
                            json={"usuario": "admin", "senha": "admin123"})
    return {"Authorization": f"Bearer {resposta.json()['token']}"}


def test_fluxo_completo_do_enunciado(cliente, relogio):
    assert cliente.get("/produtos").json()[3]["nome"] == "Cappuccino"
    assert cliente.post("/credito", json={"valor": 10.00}).json() == {"credito": 10.0}

    resposta = cliente.post("/pedidos", json={"produtoId": 4, "acucar": 2})
    assert resposta.status_code == 201
    assert resposta.json()["creditoRestante"] == 3.5
    assert resposta.json()["previsaoTermino"] == "2026-03-10T14:30:12"

    ocupada = cliente.post("/pedidos", json={"produtoId": 1, "acucar": 0})
    assert ocupada.status_code == 409
    assert ocupada.json()["erro"] == "MAQUINA_OCUPADA"

    relogio.avancar(12)
    assert cliente.get("/pedidos/1").json()["status"] == "CONCLUIDO"

    sem_credito = cliente.post("/pedidos", json={"produtoId": 5, "acucar": 0})
    assert sem_credito.status_code == 402
    assert sem_credito.json()["mensagem"] == "Crédito de R$ 3,50 não cobre o preço de R$ 7,00."

    assert cliente.post("/troco").json() == {"valorDevolvido": 3.5, "credito": 0.0}


def test_cancelar_pelo_endpoint(cliente):
    cliente.post("/credito", json={"valor": 5})
    cliente.post("/pedidos", json={"produtoId": 1})
    resposta = cliente.post("/pedidos/1/cancelar")
    assert resposta.status_code == 200
    assert resposta.json()["status"] == "CANCELADO"
    assert cliente.get("/status").json()["credito"] == 5.0


@pytest.mark.parametrize("corpo", [{}, {"valor": "dez"}, {"produtoId": 1}])
def test_corpo_invalido_retorna_400(cliente, corpo):
    resposta = cliente.post("/credito", json=corpo)
    assert resposta.status_code == 400
    assert resposta.json()["erro"] == "DADOS_INVALIDOS"


def test_operador_sem_token_ou_com_token_falso(cliente):
    assert cliente.get("/operador/estoque").status_code == 401
    falso = {"Authorization": "Bearer abc"}
    assert cliente.get("/operador/estoque", headers=falso).json()["erro"] == "NAO_AUTORIZADO"


def test_login_com_senha_errada(cliente):
    resposta = cliente.post("/operador/login", json={"usuario": "admin", "senha": "x"})
    assert resposta.status_code == 401


def test_rotas_do_operador(cliente, token):
    estoque = cliente.get("/operador/estoque", headers=token).json()
    assert estoque["reservatorios"][0] == {"item": "agua", "atual": 2000,
                                           "capacidade": 2000, "nivelBaixo": False}

    manutencao = cliente.post("/operador/manutencao", json={"ativar": True}, headers=token)
    assert manutencao.json() == {"estado": "MANUTENCAO"}
    assert cliente.post("/pedidos", json={"produtoId": 1}).status_code == 503

    excesso = cliente.post("/operador/estoque/reabastecer",
                           json={"item": "agua", "quantidade": 1}, headers=token)
    assert excesso.status_code == 422

    assert cliente.post("/operador/limpeza", headers=token).status_code == 200
    cliente.post("/operador/manutencao", json={"ativar": False}, headers=token)

    preco = cliente.put("/operador/produtos/2/preco", json={"preco": 5}, headers=token)
    assert preco.json()["preco"] == 5.0

    rel = cliente.get("/operador/relatorio?inicio=2026-03-01&fim=2026-03-31", headers=token)
    assert rel.status_code == 200
    assert rel.json()["quantidadeTotal"] == 0
