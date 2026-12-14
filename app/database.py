"""Acesso ao banco SQLite. Todo o SQL fica aqui.

O dinheiro é guardado em centavos (inteiro) para não dar erro com decimais.
"""
import sqlite3

# id, nome, agua (ml), cafe (g), leite (ml), chocolate (g), tempo (s), preço (centavos)
PRODUTOS_INICIAIS = [
    (1, "Café expresso", 40, 8, 0, 0, 5, 400),
    (2, "Café longo", 120, 8, 0, 0, 8, 450),
    (3, "Café com leite", 40, 8, 150, 0, 10, 600),
    (4, "Cappuccino", 40, 8, 100, 5, 12, 650),
    (5, "Chocolate quente", 50, 0, 120, 30, 12, 700),
]

# item, capacidade máxima, alerta de nível baixo
RESERVATORIOS = [
    ("agua", 2000, 400),
    ("cafe", 500, 100),
    ("leite", 1000, 200),
    ("chocolate", 400, 80),
    ("acucar", 300, 60),
    ("copos", 50, 10),
]


class Repositorio:
    def __init__(self, caminho="cafeteira.db"):
        # precisa do check_same_thread=False porque o FastAPI usa threads diferentes
        self.con = sqlite3.connect(caminho, check_same_thread=False)
        self.con.row_factory = sqlite3.Row  # linhas acessíveis por nome
        self._criar_tabelas()

    def _criar_tabelas(self):
        self.con.executescript("""
            CREATE TABLE IF NOT EXISTS produtos (
                id INTEGER PRIMARY KEY, nome TEXT, agua INTEGER, cafe INTEGER,
                leite INTEGER, chocolate INTEGER, tempo INTEGER, preco INTEGER);
            CREATE TABLE IF NOT EXISTS estoque (
                item TEXT PRIMARY KEY, atual INTEGER, capacidade INTEGER,
                alerta INTEGER);
            CREATE TABLE IF NOT EXISTS maquina (
                id INTEGER PRIMARY KEY CHECK (id = 1), estado TEXT,
                credito INTEGER, preparos INTEGER);
            CREATE TABLE IF NOT EXISTS pedidos (
                id INTEGER PRIMARY KEY AUTOINCREMENT, produto_id INTEGER,
                produto TEXT, acucar INTEGER, preco INTEGER, status TEXT,
                criado_em TEXT, termino TEXT);
        """)
        # só insere se ainda não existir, então na primeira vez a máquina começa cheia
        self.con.executemany(
            "INSERT OR IGNORE INTO produtos VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            PRODUTOS_INICIAIS)
        self.con.executemany(
            "INSERT OR IGNORE INTO estoque VALUES (?, ?, ?, ?)",
            [(item, cap, cap, alerta) for item, cap, alerta in RESERVATORIOS])
        self.con.execute(
            "INSERT OR IGNORE INTO maquina VALUES (1, 'PRONTA', 0, 0)")
        self.con.commit()

    # ---------- máquina (estado, crédito e contador de preparos) ----------
    def ler_maquina(self):
        linha = self.con.execute("SELECT * FROM maquina WHERE id = 1").fetchone()
        return dict(linha)

    def salvar_maquina(self, estado, credito, preparos):
        self.con.execute(
            "UPDATE maquina SET estado = ?, credito = ?, preparos = ? WHERE id = 1",
            (estado, credito, preparos))
        self.con.commit()

    # ---------- produtos ----------
    def listar_produtos(self):
        linhas = self.con.execute("SELECT * FROM produtos ORDER BY id")
        return [dict(linha) for linha in linhas]

    def buscar_produto(self, produto_id):
        linha = self.con.execute(
            "SELECT * FROM produtos WHERE id = ?", (produto_id,)).fetchone()
        return dict(linha) if linha else None

    def atualizar_preco(self, produto_id, preco):
        self.con.execute(
            "UPDATE produtos SET preco = ? WHERE id = ?", (preco, produto_id))
        self.con.commit()

    # ---------- estoque ----------
    def ler_estoque(self):
        """Devolve um dicionário com cada reservatório, pelo nome."""
        linhas = self.con.execute("SELECT * FROM estoque ORDER BY rowid")
        return {linha["item"]: dict(linha) for linha in linhas}

    def alterar_estoque(self, mudancas):
        """Soma a quantidade em cada item (valor negativo diminui)."""
        for item, quantidade in mudancas.items():
            self.con.execute(
                "UPDATE estoque SET atual = atual + ? WHERE item = ?",
                (quantidade, item))
        self.con.commit()

    # ---------- pedidos ----------
    def inserir_pedido(self, produto, acucar, criado_em, termino):
        cursor = self.con.execute(
            "INSERT INTO pedidos (produto_id, produto, acucar, preco, status, "
            "criado_em, termino) VALUES (?, ?, ?, ?, 'EM_PREPARO', ?, ?)",
            (produto["id"], produto["nome"], acucar, produto["preco"],
             criado_em, termino))
        self.con.commit()
        return cursor.lastrowid

    def buscar_pedido(self, pedido_id):
        linha = self.con.execute(
            "SELECT * FROM pedidos WHERE id = ?", (pedido_id,)).fetchone()
        return dict(linha) if linha else None

    def buscar_pedido_em_preparo(self):
        linha = self.con.execute(
            "SELECT * FROM pedidos WHERE status = 'EM_PREPARO'").fetchone()
        return dict(linha) if linha else None

    def atualizar_status_pedido(self, pedido_id, status):
        self.con.execute(
            "UPDATE pedidos SET status = ? WHERE id = ?", (status, pedido_id))
        self.con.commit()

    def vendas_por_bebida(self, inicio, fim):
        """Quantidade e faturamento por bebida no período. Não conta cancelados (RN12)."""
        linhas = self.con.execute(
            "SELECT produto, COUNT(*) AS quantidade, SUM(preco) AS faturamento "
            "FROM pedidos WHERE status != 'CANCELADO' "
            "AND date(criado_em) BETWEEN ? AND ? "
            "GROUP BY produto_id ORDER BY produto_id",
            (inicio, fim))
        return [dict(linha) for linha in linhas]
