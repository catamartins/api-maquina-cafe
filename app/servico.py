"""Regras de negócio da máquina de café (RN01 a RN12).

Aqui não tem nada de HTTP. Quando uma regra é quebrada, lançamos ErroMaquina
com o código HTTP, e o main.py transforma isso na resposta.
"""
from datetime import datetime, timedelta

INGREDIENTES = ("agua", "cafe", "leite", "chocolate")
VALORES_ACEITOS = {50, 100, 200, 500, 1000, 2000}  # em centavos (RN01)
CREDITO_MAXIMO = 5000  # R$ 50,00
LIMITE_PREPAROS = 30  # RN07: limpeza obrigatória a cada 30 preparos


class ErroMaquina(Exception):
    """Erro de regra de negócio, com o código HTTP que deve ser devolvido."""

    def __init__(self, status_http, codigo, mensagem):
        super().__init__(mensagem)
        self.status_http = status_http
        self.codigo = codigo
        self.mensagem = mensagem


def para_reais(centavos):
    return centavos / 100


def para_centavos(reais):
    return round(reais * 100)


def formatar(centavos):
    return f"R$ {centavos / 100:.2f}".replace(".", ",")


class Maquina:
    def __init__(self, repo, relogio=datetime.now):
        # o relógio vem de fora para os testes poderem avançar o tempo
        self.repo = repo
        self.relogio = relogio

    # ---------- funções auxiliares ----------
    def _agora(self):
        return self.relogio().replace(microsecond=0)

    def _atualizar_preparo(self):
        """RN04: confere se o preparo já terminou (sem timer).

        Se passou da hora prevista, o pedido vira CONCLUIDO. A máquina volta
        a PRONTA ou, com 30 preparos, vai para AGUARDANDO_LIMPEZA (RN07).
        """
        pedido = self.repo.buscar_pedido_em_preparo()
        if pedido and datetime.fromisoformat(pedido["termino"]) <= self._agora():
            self.repo.atualizar_status_pedido(pedido["id"], "CONCLUIDO")
            m = self.repo.ler_maquina()
            preparos = m["preparos"] + 1
            self.repo.salvar_maquina(self._estado_apos_preparo(preparos),
                                     m["credito"], preparos)
        return self.repo.ler_maquina()

    def _estado_apos_preparo(self, preparos):
        """Estado depois de um preparo ou de sair da manutenção (RN07 e RN08)."""
        return "AGUARDANDO_LIMPEZA" if preparos >= LIMITE_PREPAROS else "PRONTA"

    def _exigir_manutencao(self, maquina):
        if maquina["estado"] != "MANUTENCAO":
            raise ErroMaquina(409, "FORA_DE_MANUTENCAO",
                              "Operação permitida apenas em MANUTENCAO.")

    def _bloquear_se_indisponivel(self, maquina):
        if maquina["estado"] in ("MANUTENCAO", "AGUARDANDO_LIMPEZA"):
            raise ErroMaquina(503, "MAQUINA_INDISPONIVEL",
                              f"Máquina em {maquina['estado']}.")

    def _buscar_produto(self, produto_id):
        produto = self.repo.buscar_produto(produto_id)
        if not produto:
            raise ErroMaquina(404, "PRODUTO_INEXISTENTE",
                              f"Bebida {produto_id} não existe.")
        return produto

    def _buscar_pedido(self, pedido_id):
        pedido = self.repo.buscar_pedido(pedido_id)
        if not pedido:
            raise ErroMaquina(404, "PEDIDO_INEXISTENTE",
                              f"Pedido {pedido_id} não existe.")
        return pedido

    def _consumo(self, produto, porcoes_acucar):
        """Quanto de cada reservatório uma bebida gasta."""
        consumo = {item: produto[item] for item in INGREDIENTES}
        consumo["acucar"] = porcoes_acucar * 5
        consumo["copos"] = 1
        return consumo

    def _tem_estoque(self, consumo, estoque):
        return all(estoque[item]["atual"] >= qtd for item, qtd in consumo.items())

    # ---------- cliente ----------
    def cardapio(self):
        """Cardápio. 'disponivel' diz se tem estoque para preparar agora (RN10)."""
        estoque = self.repo.ler_estoque()
        return [
            {
                "id": p["id"],
                "nome": p["nome"],
                "preco": para_reais(p["preco"]),
                "tempoPreparo": p["tempo"],
                "disponivel": self._tem_estoque(self._consumo(p, 0), estoque),
            }
            for p in self.repo.listar_produtos()
        ]

    def status(self):
        m = self._atualizar_preparo()
        return {
            "estado": m["estado"],
            "credito": para_reais(m["credito"]),
            "preparosDesdeLimpeza": m["preparos"],
        }

    def inserir_credito(self, valor):
        """RN01: só aceita os valores permitidos, até R$ 50,00 de crédito."""
        m = self._atualizar_preparo()
        self._bloquear_se_indisponivel(m)
        centavos = para_centavos(valor)
        if centavos not in VALORES_ACEITOS:
            raise ErroMaquina(400, "VALOR_INVALIDO",
                              "Aceitos: 0,50, 1, 2, 5, 10 e 20 reais.")
        novo_credito = m["credito"] + centavos
        if novo_credito > CREDITO_MAXIMO:
            raise ErroMaquina(400, "CREDITO_EXCEDIDO",
                              "O crédito acumulado não pode passar de R$ 50,00.")
        self.repo.salvar_maquina(m["estado"], novo_credito, m["preparos"])
        return {"credito": para_reais(novo_credito)}

    def devolver_troco(self):
        """RN06: devolve todo o crédito e zera."""
        m = self._atualizar_preparo()
        self.repo.salvar_maquina(m["estado"], 0, m["preparos"])
        return {"valorDevolvido": para_reais(m["credito"]), "credito": 0.0}

    def criar_pedido(self, produto_id, acucar):
        """RN02, RN03 e RN04: valida, cobra, desconta o estoque e começa o preparo."""
        m = self._atualizar_preparo()
        if not 0 <= acucar <= 3:
            raise ErroMaquina(400, "ACUCAR_INVALIDO",
                              "Açúcar deve ser de 0 a 3 porções.")
        produto = self._buscar_produto(produto_id)
        if m["estado"] == "PREPARANDO":
            raise ErroMaquina(409, "MAQUINA_OCUPADA",
                              "A máquina está preparando outra bebida.")
        self._bloquear_se_indisponivel(m)
        if m["credito"] < produto["preco"]:
            raise ErroMaquina(402, "CREDITO_INSUFICIENTE",
                              f"Crédito de {formatar(m['credito'])} não cobre "
                              f"o preço de {formatar(produto['preco'])}.")
        consumo = self._consumo(produto, acucar)
        if not self._tem_estoque(consumo, self.repo.ler_estoque()):
            raise ErroMaquina(409, "ESTOQUE_INSUFICIENTE",
                              "Não há ingredientes ou copos suficientes.")

        # passou nas validações: desconta o estoque e o crédito e começa o preparo
        agora = self._agora()
        termino = agora + timedelta(seconds=produto["tempo"])
        self.repo.alterar_estoque({item: -qtd for item, qtd in consumo.items()})
        credito_restante = m["credito"] - produto["preco"]
        self.repo.salvar_maquina("PREPARANDO", credito_restante, m["preparos"])
        pedido_id = self.repo.inserir_pedido(
            produto, acucar, agora.isoformat(), termino.isoformat())
        return {
            "id": pedido_id,
            "produto": produto["nome"],
            "acucar": acucar,
            "status": "EM_PREPARO",
            "preco": para_reais(produto["preco"]),
            "creditoRestante": para_reais(credito_restante),
            "previsaoTermino": termino.isoformat(),
        }

    def consultar_pedido(self, pedido_id):
        self._atualizar_preparo()
        pedido = self._buscar_pedido(pedido_id)
        return {
            "id": pedido["id"],
            "produto": pedido["produto"],
            "acucar": pedido["acucar"],
            "preco": para_reais(pedido["preco"]),
            "status": pedido["status"],
            "previsaoTermino": pedido["termino"],
        }

    def cancelar_pedido(self, pedido_id):
        """RN05: devolve o valor ao crédito, mas o estoque não volta."""
        m = self._atualizar_preparo()
        pedido = self._buscar_pedido(pedido_id)
        if pedido["status"] != "EM_PREPARO":
            raise ErroMaquina(409, "PEDIDO_NAO_CANCELAVEL",
                              f"Pedido está {pedido['status']}, não pode ser cancelado.")
        self.repo.atualizar_status_pedido(pedido_id, "CANCELADO")
        novo_credito = m["credito"] + pedido["preco"]
        self.repo.salvar_maquina("PRONTA", novo_credito, m["preparos"])
        return {"id": pedido_id, "status": "CANCELADO",
                "valorDevolvido": para_reais(pedido["preco"]),
                "credito": para_reais(novo_credito)}

    # ---------- operador ----------
    def estoque(self):
        self._atualizar_preparo()
        return {"reservatorios": [
            {
                "item": r["item"],
                "atual": r["atual"],
                "capacidade": r["capacidade"],
                "nivelBaixo": r["atual"] < r["alerta"],
            }
            for r in self.repo.ler_estoque().values()
        ]}

    def alterar_manutencao(self, ativar):
        """RN08: só entra se estiver PRONTA ou AGUARDANDO_LIMPEZA."""
        m = self._atualizar_preparo()
        if ativar:
            if m["estado"] not in ("PRONTA", "AGUARDANDO_LIMPEZA"):
                raise ErroMaquina(409, "ESTADO_INVALIDO",
                                  f"Não é possível entrar em manutenção estando {m['estado']}.")
            novo_estado = "MANUTENCAO"
        else:
            self._exigir_manutencao(m)
            novo_estado = self._estado_apos_preparo(m["preparos"])
        self.repo.salvar_maquina(novo_estado, m["credito"], m["preparos"])
        return {"estado": novo_estado}

    def registrar_limpeza(self):
        """RN07: só em manutenção, zera o contador de preparos."""
        m = self._atualizar_preparo()
        self._exigir_manutencao(m)
        self.repo.salvar_maquina(m["estado"], m["credito"], 0)
        return {"mensagem": "Limpeza registrada.", "preparosDesdeLimpeza": 0}

    def reabastecer(self, item, quantidade):
        """RN09: só em manutenção e sem passar da capacidade."""
        m = self._atualizar_preparo()
        self._exigir_manutencao(m)
        estoque = self.repo.ler_estoque()
        if item not in estoque:
            raise ErroMaquina(404, "ITEM_INEXISTENTE",
                              f"Reservatório '{item}' não existe.")
        if quantidade <= 0:
            raise ErroMaquina(400, "QUANTIDADE_INVALIDA",
                              "A quantidade deve ser maior que zero.")
        r = estoque[item]
        if r["atual"] + quantidade > r["capacidade"]:
            espaco = r["capacidade"] - r["atual"]
            raise ErroMaquina(422, "CAPACIDADE_EXCEDIDA",
                              f"Cabem no máximo mais {espaco} em '{item}'.")
        self.repo.alterar_estoque({item: quantidade})
        return {"item": item, "atual": r["atual"] + quantidade,
                "capacidade": r["capacidade"]}

    def alterar_preco(self, produto_id, preco):
        """RN10: preço precisa ser maior que zero."""
        produto = self._buscar_produto(produto_id)
        centavos = para_centavos(preco)
        if centavos <= 0:
            raise ErroMaquina(400, "PRECO_INVALIDO",
                              "O preço deve ser maior que zero.")
        self.repo.atualizar_preco(produto_id, centavos)
        return {"id": produto_id, "nome": produto["nome"],
                "preco": para_reais(centavos)}

    def relatorio(self, inicio, fim):
        """RN12: vendas e faturamento do período, sem cancelados."""
        self._atualizar_preparo()
        if inicio > fim:
            raise ErroMaquina(400, "PERIODO_INVALIDO",
                              "A data inicial deve ser anterior à final.")
        vendas = self.repo.vendas_por_bebida(inicio.isoformat(), fim.isoformat())
        return {
            "inicio": inicio.isoformat(),
            "fim": fim.isoformat(),
            "quantidadeTotal": sum(v["quantidade"] for v in vendas),
            "faturamentoTotal": para_reais(sum(v["faturamento"] for v in vendas)),
            "porBebida": [
                {"produto": v["produto"], "quantidade": v["quantidade"],
                 "faturamento": para_reais(v["faturamento"])}
                for v in vendas
            ],
        }
