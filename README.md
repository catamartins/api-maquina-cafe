# API Máquina de Café

Back-end de uma máquina de café automática como uma API REST.
A máquina prepara cinco bebidas, controla crédito e estoque e tem uma parte para o
operador (manutenção, limpeza, preço e relatório de vendas).

## Como rodar

```
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

A documentação fica em http://localhost:8000/docs

O operador entra com usuário `admin` e senha `admin123`. Para voltar a máquina ao
início (tudo cheio) é só apagar o arquivo `cafeteira.db`. O passo a passo de uso
está no `COMO_USAR.md`.

## Como testar

```
python -m pytest --cov=app
python -m flake8 app tests
python -m radon cc app -a -s
```

## O que foi decidido

- Usei Python com FastAPI porque o Swagger já sai pronto em `/docs`.
- Usei SQLite porque é só um arquivo e não precisa instalar nada.
- Dividi o código em 3 arquivos: `main.py` (rotas), `servico.py` (regras da
  máquina) e `database.py` (comandos do banco).
- Guardamos o dinheiro em centavos para não ter problema com números decimais.
- Não uso timer no preparo: o pedido guarda a hora em que termina e conferimos
  isso toda vez que alguém consulta a máquina.
- O token do operador fica na memória, então se a API for reiniciada é preciso
  fazer login de novo.
