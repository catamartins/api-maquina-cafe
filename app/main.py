"""Rotas da API. Cada rota só chama a classe Maquina e devolve o resultado.

As regras ficam no servico.py e o SQL no database.py.
O Swagger é gerado automaticamente em /docs.
"""
import os
import secrets
from datetime import date

from fastapi import Depends, FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from app.database import Repositorio
from app.servico import ErroMaquina, Maquina

app = FastAPI(title="API Máquina de Café", version="1.0")

# uma máquina só para a aplicação inteira (DB_PATH muda o arquivo do banco)
maquina = Maquina(Repositorio(os.getenv("DB_PATH", "cafeteira.db")))

# RN11: usuário e senha fixos, vindos de variável de ambiente
USUARIO_OPERADOR = os.getenv("OPERADOR_USUARIO", "admin")
SENHA_OPERADOR = os.getenv("OPERADOR_SENHA", "admin123")
tokens_validos = set()  # em memória: ao reiniciar a API, basta logar de novo
bearer = HTTPBearer(auto_error=False)  # cria o botão "Authorize" no Swagger


# ---------- corpo das requisições ----------
class CreditoIn(BaseModel):
    valor: float


class PedidoIn(BaseModel):
    produtoId: int
    acucar: int = 0


class LoginIn(BaseModel):
    usuario: str
    senha: str


class ReabastecerIn(BaseModel):
    item: str
    quantidade: int


class PrecoIn(BaseModel):
    preco: float


class ManutencaoIn(BaseModel):
    ativar: bool


# ---------- tratamento padronizado de erros ----------
@app.exception_handler(ErroMaquina)
async def tratar_erro_maquina(request, erro):
    return JSONResponse(status_code=erro.status_http,
                        content={"erro": erro.codigo, "mensagem": erro.mensagem})


@app.exception_handler(RequestValidationError)
async def tratar_dados_invalidos(request, erro):
    # o FastAPI responde 422 por padrão, mas o enunciado pede 400
    return JSONResponse(status_code=400, content={
        "erro": "DADOS_INVALIDOS",
        "mensagem": "Campos ausentes ou com tipo errado na requisição."})


def exigir_operador(credenciais: HTTPAuthorizationCredentials = Depends(bearer)):
    """Usada nas rotas do operador: sem token válido dá 401."""
    if credenciais is None or credenciais.credentials not in tokens_validos:
        raise ErroMaquina(401, "NAO_AUTORIZADO", "Token ausente ou inválido.")


# ---------- rotas do cliente ----------
@app.get("/produtos", tags=["Cliente"])
def listar_produtos():
    return maquina.cardapio()


@app.get("/status", tags=["Cliente"])
def ver_status():
    return maquina.status()


@app.post("/credito", tags=["Cliente"])
def inserir_credito(dados: CreditoIn):
    return maquina.inserir_credito(dados.valor)


@app.post("/troco", tags=["Cliente"])
def pedir_troco():
    return maquina.devolver_troco()


@app.post("/pedidos", status_code=201, tags=["Cliente"])
def criar_pedido(dados: PedidoIn):
    return maquina.criar_pedido(dados.produtoId, dados.acucar)


@app.get("/pedidos/{pedido_id}", tags=["Cliente"])
def consultar_pedido(pedido_id: int):
    return maquina.consultar_pedido(pedido_id)


@app.post("/pedidos/{pedido_id}/cancelar", tags=["Cliente"])
def cancelar_pedido(pedido_id: int):
    return maquina.cancelar_pedido(pedido_id)


# ---------- rotas do operador ----------
@app.post("/operador/login", tags=["Operador"])
def login(dados: LoginIn):
    if dados.usuario != USUARIO_OPERADOR or dados.senha != SENHA_OPERADOR:
        raise ErroMaquina(401, "CREDENCIAIS_INVALIDAS", "Usuário ou senha incorretos.")
    token = secrets.token_hex(16)  # texto aleatório difícil de adivinhar
    tokens_validos.add(token)
    return {"token": token}


SOMENTE_OPERADOR = [Depends(exigir_operador)]


@app.get("/operador/estoque", tags=["Operador"], dependencies=SOMENTE_OPERADOR)
def ver_estoque():
    return maquina.estoque()


@app.post("/operador/estoque/reabastecer", tags=["Operador"], dependencies=SOMENTE_OPERADOR)
def reabastecer(dados: ReabastecerIn):
    return maquina.reabastecer(dados.item, dados.quantidade)


@app.put("/operador/produtos/{produto_id}/preco", tags=["Operador"], dependencies=SOMENTE_OPERADOR)
def alterar_preco(produto_id: int, dados: PrecoIn):
    return maquina.alterar_preco(produto_id, dados.preco)


@app.post("/operador/manutencao", tags=["Operador"], dependencies=SOMENTE_OPERADOR)
def manutencao(dados: ManutencaoIn):
    """ativar true entra na manutenção e false sai."""
    return maquina.alterar_manutencao(dados.ativar)


@app.post("/operador/limpeza", tags=["Operador"], dependencies=SOMENTE_OPERADOR)
def limpeza():
    return maquina.registrar_limpeza()


@app.get("/operador/relatorio", tags=["Operador"], dependencies=SOMENTE_OPERADOR)
def relatorio(inicio: date, fim: date):
    """Datas no formato AAAA-MM-DD."""
    return maquina.relatorio(inicio, fim)
