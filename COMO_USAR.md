# Como usar a Máquina de Café (passo a passo)

## 1. Instalar (só na primeira vez)

Tenha o Python instalado. Abra o terminal dentro da pasta do projeto e rode:

```
python -m pip install -r requirements.txt
```

## 2. Ligar a máquina

```
python -m uvicorn app.main:app --reload
```

Deixe esse terminal aberto. Para desligar: `Ctrl + C`.

## 3. Abrir o painel no navegador

Acesse **http://localhost:8000/docs**

Em cada rota: clique nela → **Try it out** → preencha → **Execute**.

## 4. Comprar um café

1. `POST /credito` com `{"valor": 10}`
2. `POST /pedidos` com `{"produtoId": 4, "acucar": 2}` (4 = Cappuccino)
3. `GET /pedidos/{pedido_id}` com o id 1 para ver se ficou `CONCLUIDO` (leva 12 s)
4. `POST /troco` para receber o que sobrou

Bebidas: 1 Expresso · 2 Longo · 3 Café com leite · 4 Cappuccino · 5 Chocolate

## 5. Entrar como operador

1. `POST /operador/login` com `{"usuario": "admin", "senha": "admin123"}`
2. Copie o `token` da resposta
3. Clique no botão **Authorize** (cadeado, no topo), cole o token e confirme
4. Agora as rotas `/operador/...` funcionam (estoque, manutenção, limpeza,
   preço, relatório). Para reabastecer ou limpar, ligue antes a manutenção com
   `{"ativar": true}` e, no fim, desligue com `{"ativar": false}`.

## 6. Rodar os testes

```
python -m pytest --cov=app
```

Para zerar a máquina (tudo cheio de novo): desligue e apague o arquivo `cafeteira.db`.
