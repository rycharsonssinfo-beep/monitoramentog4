"""Dados da tela do SIM: quem já enviou, quem falta e uma leitura só, no servidor, para todas as telas.

A fonte continua sendo a Consulta TCE. O servidor do painel lê a mesma API que a página dela usa, no máximo uma vez por
minuto e fora da abertura da página, e entrega às TVs só o necessário: município, tipo de entidade e se já enviou.
"""

import json
import re
import threading
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

FUSO_CEARA = timezone(timedelta(hours=-3))
MAPA_CEARA = Path(__file__).with_name("scripts") / "assets" / "mapa_ceara.json"
LISTA_BASE = MAPA_CEARA.with_name("sim_lista_base.json")
MAXIMO_DE_ENTREGAS = 400  # todas as do mês: a TV mostra a hora de cada uma ao abrir o município

# Previdência vem antes: "Fundo de Previdência da Prefeitura de X" também fala em prefeitura.
# As mesmas regras estão em scripts/sim_tela.js, para as entregas que o robô avisa; o teste compara as duas.
TIPOS = (
    ("I", r"\bprev|seguridade|aposentad|\binst\w* (d\w+ )?serv|\bipm\w*\b|\brpps\b|\bfmp\b"),
    ("C", r"\bcamara\b|legislativo|vereador"),
    ("P", r"prefeitura|^municipio\b|governo municipal|executivo"),
)
# Grafias do TCE e do robô que diferem das do mapa do IPECE.
OUTRAS_GRAFIAS = {"itapage": "itapaje", "deputado irapuan pinheiro": "dep irapuan pinheiro"}


def sem_acento(texto):
    limpo = unicodedata.normalize("NFD", str(texto or "").lower())
    limpo = "".join(letra for letra in limpo if unicodedata.category(letra) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", limpo).strip()


def tipo_entidade(*textos):
    """P (prefeitura), C (câmara), I (previdência) ou O (outra), pelo primeiro texto reconhecido."""
    for texto in map(sem_acento, textos):
        for tipo, padrao in TIPOS:
            if re.search(padrao, texto):
                return tipo
    return "O"


@lru_cache(maxsize=1)
def _municipios():
    dados = json.loads(MAPA_CEARA.read_text(encoding="utf-8"))["municipios"]
    return {codigo: sem_acento(nome) for codigo, (nome, _) in dados.items()}


def codigo_municipio(ibge="", nome=""):
    """Código de 7 dígitos do IBGE. A API às vezes manda 6 dígitos ou só o nome; o que não é do Ceará volta vazio."""
    municipios = _municipios()
    ibge = re.sub(r"\D", "", str(ibge or ""))
    if ibge in municipios:
        return ibge
    if len(ibge) == 6:
        achado = next((codigo for codigo in municipios if codigo.startswith(ibge)), "")
        if achado:
            return achado
    nome = sem_acento(nome)
    nome = OUTRAS_GRAFIAS.get(nome, nome)
    return next((codigo for codigo, conhecido in municipios.items() if nome and conhecido == nome), "")


def momento(texto):
    """(segundos, tem_hora) de uma data da API; None quando não dá para ler."""
    texto = str(texto or "").strip()
    brasileira = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})(?:[ T,]+(\d{2}:\d{2}(?::\d{2})?))?", texto)
    if brasileira:
        dia, mes, ano, hora = brasileira.groups()
        texto = f"{ano}-{mes}-{dia}" + (f"T{hora}" if hora else "")
    try:
        data = datetime.fromisoformat(texto)
    except ValueError:
        return None
    if data.tzinfo is None:
        data = data.replace(tzinfo=FUSO_CEARA)
    return int(data.timestamp()), len(texto) > 10


def retrato(agrupado, lido=None):
    """Resume a resposta da API já agrupada por município no formato que a TV desenha.

    municipios: {"2309458": "P1C0"}, um par por entidade (tipo e se enviou), na ordem prefeitura, câmara, previdência.
    entregas:   [["2309458", "P", segundos, tem_hora]], só das que a API datou, da mais nova para a mais antiga.
    nomes:      {"?1": "Nome"}, para o que não foi achado no mapa: conta nos totais e aparece na lista.
    """
    if not agrupado.get("states"):
        raise ValueError("A Consulta TCE não devolveu registros desta competência")
    municipios, entregas, nomes = {}, [], {}
    for grupo in agrupado["states"]:
        codigo = codigo_municipio(grupo.get("ibge"), grupo.get("municipio"))
        if not codigo:
            codigo = f"?{len(nomes) + 1}"
            nomes[codigo] = str(grupo.get("municipio") or "Município não identificado")
        entidades = municipios.setdefault(codigo, [])
        for entidade in grupo["entities"]:
            tipo = tipo_entidade(entidade.get("tipo"), entidade.get("descricao"))
            entregue = bool(entidade.get("delivered"))
            entidades.append((tipo, entregue))
            data = momento(entidade.get("data_envio")) if entregue else None
            if data:
                entregas.append([codigo, tipo, data[0], int(data[1])])
    return {
        "ano": agrupado["ano"],
        "mes": agrupado["mes"],
        "lido": int(lido if lido is not None else time.time()),
        "municipios": {
            codigo: "".join(f"{tipo}{int(entregue)}" for tipo, entregue in sorted(entidades, key=lambda e: ("PCIO".index(e[0]), e[1])))
            for codigo, entidades in sorted(municipios.items())
        },
        "entregas": sorted(entregas, key=lambda e: -e[2])[:MAXIMO_DE_ENTREGAS],
        "nomes": nomes,
    }


def lista_base(ano, mes):
    """Lista conferida à mão, para quando a Consulta TCE não aceita o servidor do painel; o robô avisa o que veio depois.

    O arquivo é opcional: uma lista no formato de retrato() e, em "anterior", a do mês antes dela. Nas competências
    seguintes, até alguém conferir outra lista, valem as mesmas entidades, todas sem envio ("zerada").
    """
    try:
        base = json.loads(LISTA_BASE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    anterior = base.pop("anterior", None)
    for lista in (base, anterior):
        if lista and (lista.get("ano"), lista.get("mes")) == (ano, mes):
            return lista
    if not base.get("municipios") or (base["ano"], base["mes"]) > (ano, mes):
        return None
    return {
        "ano": ano, "mes": mes, "zerada": True,
        "lido": int(datetime(ano + mes // 12, mes % 12 + 1, 1, tzinfo=FUSO_CEARA).timestamp()),
        "municipios": {codigo: situacao.replace("1", "0") for codigo, situacao in base["municipios"].items()},
        "entregas": [], "nomes": base.get("nomes", {}),
    }


def competencia_anterior(ano, mes):
    return (ano, mes - 1) if mes > 1 else (ano - 1, 12)


def _enviadas(situacao):
    """{"P": 1, "C": 0}: quantas entidades de cada tipo já enviaram."""
    contagem = {}
    for tipo, entregue in re.findall(r"([PCIO])([01])", situacao):
        contagem[tipo] = contagem.get(tipo, 0) + int(entregue)
    return contagem


def com_novidades(anterior, atual):
    """Dá hora às entregas que apareceram entre duas leituras: a API confirma o envio, mas quase nunca diz quando."""
    if not anterior or (anterior["ano"], anterior["mes"]) != (atual["ano"], atual["mes"]):
        return atual
    entregas = {(codigo, tipo): [codigo, tipo, segundos, tem_hora]
                for codigo, tipo, segundos, tem_hora in anterior["entregas"]}
    for codigo, situacao in atual["municipios"].items():
        antes = _enviadas(anterior["municipios"].get(codigo, ""))
        for tipo, quantas in _enviadas(situacao).items():
            if codigo in anterior["municipios"] and quantas > antes.get(tipo, 0):
                entregas[codigo, tipo] = [codigo, tipo, atual["lido"], 1]
    for codigo, tipo, segundos, tem_hora in atual["entregas"]:
        if tem_hora or (codigo, tipo) not in entregas:
            entregas[codigo, tipo] = [codigo, tipo, segundos, tem_hora]
    # Entrega desfeita na fonte sai da lista.
    entregas = [e for (codigo, tipo), e in entregas.items() if _enviadas(atual["municipios"].get(codigo, "")).get(tipo)]
    return {**atual, "entregas": sorted(entregas, key=lambda e: -e[2])[:MAXIMO_DE_ENTREGAS]}


class LeitorSim:
    """Uma leitura por minuto, dividida por todas as telas. Depois de falhas seguidas, espera mais para tentar de novo."""

    def __init__(self, intervalo=60):
        self.intervalo = intervalo
        self.sessao = {}  # token da API, reaproveitado entre as leituras
        self._trava = threading.Lock()
        self._leituras = {}

    def ler(self, chave, buscar, espera=0, intervalo=None):
        """Devolve (retrato, erro) sem esperar a rede; só a primeira leitura pode aguardar até `espera` segundos."""
        with self._trava:
            leitura = self._leituras.get(chave)
            if leitura is None:
                if len(self._leituras) >= 4:  # competências antigas não ficam para sempre
                    self._leituras.pop(next(iter(self._leituras)))
                leitura = self._leituras[chave] = {"retrato": None, "erro": "", "falhas": 0, "proxima": 0, "lendo": None}
            if leitura["lendo"] is None and time.monotonic() >= leitura["proxima"]:
                leitura["lendo"] = threading.Event()
                threading.Thread(target=self._buscar, args=(leitura, buscar, intervalo or self.intervalo), name="ss_sim", daemon=True).start()
            lendo = leitura["lendo"]
        if espera and lendo and not leitura["retrato"]:
            lendo.wait(espera)
        return leitura["retrato"], leitura["erro"]

    def _buscar(self, leitura, buscar, intervalo):
        try:
            novo, erro = buscar(), ""
        except Exception as falha:  # a TV mostra o motivo; nada aqui pode derrubar as próximas leituras
            novo, erro = None, str(falha)[:180] or type(falha).__name__
        with self._trava:
            if novo:
                leitura["retrato"] = com_novidades(leitura["retrato"], novo)
            leitura["erro"] = erro
            leitura["falhas"] = leitura["falhas"] + 1 if erro else 0
            leitura["proxima"] = time.monotonic() + intervalo * min(5, max(1, leitura["falhas"]))
            lendo, leitura["lendo"] = leitura["lendo"], None
        lendo.set()
