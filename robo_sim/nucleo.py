"""Situação das entidades, mês a mês: o que chegou, quando, e se gera alerta na TV.

Regras combinadas com o usuário:
- Alerta só para a entrega que chegou com o robô lendo. O que chegou em uma parada entra no painel, sem alerta.
- O mês vira sozinho; o anterior continua sendo lido, e a entrega atrasada que chega ao vivo também gera alerta.
- Falha de leitura nunca vira "sem envio".
"""

import json
import logging
import os
import threading
import time
import uuid
from datetime import datetime

from tce import agora, chave, nome

PARADA = 600  # segundos sem leitura a partir dos quais o que chegou não gera alerta
RECONFERIR = 5  # entregues conferidas de novo a cada leitura
VEZES_PARA_DESFAZER = 3  # leituras vazias seguidas até aceitar que uma entrega foi desfeita
MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro")
TIPO = {"Prefeitura": "P", "Câmara": "C", "Previdência": "I"}
ORGAO = {"Prefeitura": "Prefeitura Municipal", "Câmara": "Câmara Municipal", "Previdência": "Instituto de Previdência"}
ALERTAS = uuid.UUID("6f0c2d0e-5b0f-4a57-9a35-7c1f3c1c9b10")
log = logging.getLogger("robo")


def anterior(competencia):
    return competencia - 1 if competencia % 100 > 1 else competencia - 89


def competencia_atual(hoje=None):
    """Mês anterior ao de hoje, no formato AAAAMM."""
    hoje = hoje or agora()
    return anterior(hoje.year * 100 + hoje.month)


def com_traco(competencia):
    return f"{competencia // 100}-{competencia % 100:02d}"


def nome_do_mes(competencia):
    return f"{MESES[competencia % 100 - 1]} de {competencia // 100}"


def ler(texto):
    return datetime.fromisoformat(texto)


def gravar(destino, dados):
    """Troca o arquivo de uma vez: uma queda de energia não deixa metade gravada."""
    temporario = destino.with_name(destino.name + ".tmp")
    with open(temporario, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=1)
        arquivo.flush()
        os.fsync(arquivo.fileno())
    for tentativa in range(5):
        try:
            os.replace(temporario, destino)
            return
        except PermissionError:  # antivírus ou cópia de segurança com o arquivo aberto
            if tentativa == 4:
                raise
            time.sleep(0.2)


def carregar(origem, padrao):
    try:
        dados = json.loads(origem.read_text(encoding="utf-8"))
        if isinstance(dados, type(padrao)):
            return dados
    except FileNotFoundError:
        return padrao
    except (OSError, ValueError):
        pass
    try:
        os.replace(origem, origem.with_name(f"{origem.stem}.estragado-{int(time.time())}.json"))
    except OSError:
        pass
    return padrao


class Mes:
    """As entidades em uma competência. Cada item guarda:

    vazio_em  última consulta sem dados          visto_em  primeira consulta com dados
    chegou    "inicio" (já estava), "vivo" ou "parada"     alerta  "fila", "tv" ou "painel"
    """

    def __init__(self, pasta, competencia, entidades):
        self.competencia, self.entidades = competencia, entidades
        self.arquivo = pasta / f"estado_{competencia}.json"
        dados = carregar(self.arquivo, {})
        self.itens = dados.get("entidades") or {}
        self.lido = dados.get("lido")
        self.mudou = False

    def salvar(self):
        gravar(self.arquivo, {"competencia": self.competencia, "lido": self.lido, "entidades": self.itens})
        self.mudou = False

    def item(self, entidade):
        return self.itens.setdefault(chave(entidade), {})

    def aplicar(self, entidade, tem, momento, limite=PARADA, desde=None):
        """Registra uma resposta. Devolve o item quando é uma entrega nova.

        desde: última vez que o robô voltou de uma pausa; o que não foi visto vazio depois disso não gera alerta.
        """
        item, texto = self.item(entidade), momento.isoformat()
        self.mudou = True
        if item.get("visto_em"):
            if tem:
                item.pop("sumiu", None)
                return None
            item["sumiu"] = item.get("sumiu", 0) + 1
            if item["sumiu"] >= VEZES_PARA_DESFAZER:
                log.warning("Entrega desfeita no TCE: %s, %s", nome(entidade), self.competencia)
                self.itens[chave(entidade)] = {"vazio_em": texto, "desfeita": True}
            return None
        if not tem:
            item["vazio_em"] = texto
            return None
        item["visto_em"] = texto
        vazio = item.get("vazio_em") and ler(item["vazio_em"])
        if not vazio:
            item["chegou"], item["alerta"] = "inicio", "painel"
            return None
        atrasou = (momento - vazio).total_seconds() > limite or (desde and vazio < desde)
        item["chegou"] = "parada" if atrasou else "vivo"
        # A que foi desfeita e voltou já teve o alerta dela.
        item["alerta"] = "painel" if atrasou or item.pop("desfeita", None) else "fila"
        return item

    def alvo(self, rodada, reconferir=True):
        """Quem consultar agora: pendentes, da consultada há mais tempo para a mais nova, e algumas entregues."""
        pendentes, sumidas, entregues = [], [], []
        for entidade in self.entidades:
            item = self.itens.get(chave(entidade), {})
            (sumidas if item.get("sumiu") else entregues if item.get("visto_em") else pendentes).append(entidade)
        pendentes.sort(key=lambda e: self.itens.get(chave(e), {}).get("vazio_em") or "")
        if reconferir and entregues:
            inicio = rodada * RECONFERIR % len(entregues)
            sumidas += (entregues + entregues)[inicio:inicio + min(RECONFERIR, len(entregues))]
        return pendentes + sumidas

    def enviou(self, entidade):
        return bool(self.itens.get(chave(entidade), {}).get("visto_em"))

    def completo(self):
        """Todas já tiveram resposta ao menos uma vez. Antes disso não há o que mandar ao painel."""
        return bool(self.lido) and all(self.itens.get(chave(e)) for e in self.entidades)

    def registro(self):
        """O mês no formato de sim_painel.retrato(). Em entregas, só as que vimos chegar."""
        municipios, entregas = {}, []
        for e in self.entidades:
            municipios.setdefault(e["ibge"], []).append((TIPO[e["tipo"]], int(self.enviou(e))))
            item = self.itens.get(chave(e), {})
            if item.get("visto_em") and item.get("chegou") == "vivo":
                entregas.append([e["ibge"], TIPO[e["tipo"]], int(ler(item["visto_em"]).timestamp()), 1])
        return {
            "ano": self.competencia // 100, "mes": self.competencia % 100, "lido": int(ler(self.lido).timestamp()),
            "municipios": {c: "".join(f"{t}{s}" for t, s in sorted(v, key=lambda x: "PCI".index(x[0])))
                           for c, v in sorted(municipios.items())},
            "entregas": sorted(entregas, key=lambda x: (-x[2], x[0], x[1])),
            "nomes": {},
        }

    def evento(self, entidade):
        """Alerta para a TV. O número é sempre o mesmo para a mesma entrega: o banco não aceita duas vezes."""
        return {
            "event_id": str(uuid.uuid5(ALERTAS, f"{self.competencia}-{chave(entidade)}")),
            "municipio": entidade["municipio"], "orgao": f"{ORGAO[entidade['tipo']]} de {entidade['municipio']}",
            "detectado_em": self.item(entidade)["visto_em"], "competencia": com_traco(self.competencia),
        }


def importar_teste(origem, destino):
    """Aproveita o que o programa de teste já viu, para o robô não começar do zero. Nada disso gera alerta."""
    if destino.exists():
        return False
    dados = json.loads(origem.read_text(encoding="utf-8"))
    itens, ultimo = {}, None
    for k, antigo in dados["entidades"].items():
        novo = {}
        if antigo.get("vazio_em"):
            novo["vazio_em"] = antigo["vazio_em"]
        if antigo.get("visto_em"):
            novo["visto_em"], novo["alerta"] = antigo["visto_em"], "painel"
            espera = novo.get("vazio_em") and (ler(novo["visto_em"]) - ler(novo["vazio_em"])).total_seconds()
            novo["chegou"] = "inicio" if espera is None else "vivo" if espera <= PARADA else "parada"
        itens[k] = novo
        ultimo = max(filter(None, (ultimo, antigo.get("vazio_em"))), default=None)
    gravar(destino, {"competencia": dados["competencia"], "lido": ultimo, "entidades": itens})
    return True


class Dia:
    """Quando o robô esteve lendo hoje, para a faixa das 7h às 19h."""

    def __init__(self, pasta):
        self.pasta, self.data, self.trechos = pasta, None, []

    def _abrir(self, momento):
        data = momento.strftime("%Y%m%d")
        if data != self.data:
            self.data = data
            self.trechos = carregar(self.pasta / f"dia_{data}.json", [])
            for velho in sorted(self.pasta.glob("dia_*.json"))[:-31]:
                velho.unlink(missing_ok=True)

    def leitura(self, momento, limite=PARADA, desde=None):
        """Marca uma leitura boa. Começa outro trecho depois de uma parada ou de uma pausa (desde)."""
        self._abrir(momento)
        texto = momento.isoformat()
        ultima = self.trechos and ler(self.trechos[-1][1])
        if not ultima or (momento - ultima).total_seconds() > limite or (desde and ultima < desde):
            self.trechos.append([texto, texto])
        else:
            self.trechos[-1][1] = texto
        gravar(self.pasta / f"dia_{self.data}.json", self.trechos)

    def hoje(self, momento):
        self._abrir(momento)
        return self.trechos
