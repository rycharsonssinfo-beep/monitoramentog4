"""Dados da tela do SIM: quem já enviou, quem falta e uma leitura só, no servidor, para todas as telas.

A fonte é o registro que o robô novo grava no Supabase (sim_competencias). Sem ele, vale a Consulta TCE: o servidor do painel lê a mesma API que a página dela usa, no máximo uma vez por
minuto e fora da abertura da página, e entrega às TVs só o necessário: município, tipo de entidade e se já enviou.
"""

import io
import json
import re
import threading
import time
import unicodedata
import zipfile
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree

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
OUTRAS_GRAFIAS = {"itapage": "itapaje", "deputado irapuan pinheiro": "dep irapuan pinheiro", "irapuan pinheiro": "dep irapuan pinheiro", "mosenhor tabosa": "monsenhor tabosa"}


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


# ---------- registros do robô novo ----------
def _do_robo(competencia, registro, lido):
    """Confere um registro de sim_competencias. "lido" vem da coluna: o de dentro do registro só muda com o registro."""
    municipios = registro.get("municipios")
    if competencia != f"{registro.get('ano')}-{registro.get('mes'):02d}" or not municipios \
            or not all(re.fullmatch(r"([PCIO][01])+", str(situacao)) for situacao in municipios.values()):
        raise ValueError(f"Registro de {competencia} fora do formato")
    return {
        "ano": registro["ano"], "mes": registro["mes"], "lido": int(datetime.fromisoformat(lido).timestamp()), "municipios": municipios,
        "entregas": [[codigo, tipo, int(segundos), int(tem_hora)] for codigo, tipo, segundos, tem_hora in registro.get("entregas", [])],
        "nomes": registro.get("nomes", {}),
    }


def registros_do_robo(pedir, competencias, guardados):
    """{(ano, mes): retrato} do que o robô gravou. `pedir(filtros)` consulta sim_competencias.

    Primeiro vem só a data de cada linha; o registro inteiro é baixado quando mudou, para poupar o Supabase.
    """
    def chaves(lista):
        return f"in.({','.join(lista)})"

    linhas = {linha["competencia"]: linha for linha in pedir({
        "select": "competencia,lido,atualizado_em", "competencia": chaves(f"{ano}-{mes:02d}" for ano, mes in competencias)})}
    mudaram = [c for c, linha in linhas.items() if guardados.get(c, {}).get("atualizado_em") != linha["atualizado_em"]]
    if mudaram:
        guardados.update({linha["competencia"]: linha for linha in pedir({
            "select": "competencia,registro,atualizado_em", "competencia": chaves(mudaram)})})
    return {tuple(map(int, c.split("-"))): _do_robo(c, guardados[c]["registro"], linha["lido"]) for c, linha in linhas.items() if c in guardados}


def mais_completo(registro, base):
    """O registro do robô com as horas que só a lista conferida tem. Sem registro, ou com um mais velho que ela, a lista."""
    if not registro or not base or base.get("zerada"):
        return registro or base
    if registro["lido"] < base["lido"]:
        return base
    com_hora = {(codigo, tipo) for codigo, tipo, *_ in registro["entregas"]}
    faltavam = [e for e in base["entregas"] if (e[0], e[1]) not in com_hora and _enviadas(registro["municipios"].get(e[0], "")).get(e[1])]
    return {**registro, "entregas": sorted(registro["entregas"] + faltavam, key=lambda e: -e[2])[:MAXIMO_DE_ENTREGAS]}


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


# ---------- quem usa cada sistema ----------
# Os sistemas do botão "Por sistema" da tela do SIM, na ordem da lista: chave na configuração, nome e títulos da coluna na planilha.
SISTEMAS = (
    ("folha", "Folha", ("folha",)),
    ("contabilidade", "Contabilidade", ("cont", "contabilidade")),
    ("patrimonio", "Patrimônio", ("patr", "patrimonio")),
    ("veiculos", "Veículos", ("vei", "veiculos")),
)
_XLSX = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_OUTRO_ESTADO = re.compile(r"\b(pe|pernambuco|rn|rio grande do norte|pb|paraiba|pi|piaui)$")


def _linhas_xlsx(arquivo):
    """As linhas de cada aba, como {"A": texto}. Lê só valores, sem biblioteca a mais no servidor."""
    with zipfile.ZipFile(io.BytesIO(arquivo)) as pacote:
        if sum(item.file_size for item in pacote.infolist()) > 40_000_000:
            raise ValueError("A planilha é grande demais")
        nomes = pacote.namelist()
        textos = []
        if "xl/sharedStrings.xml" in nomes:
            for item in ElementTree.fromstring(pacote.read("xl/sharedStrings.xml")):
                textos.append("".join(parte.text or "" for parte in item.iter(f"{_XLSX}t")))
        for nome in sorted(n for n in nomes if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)):
            linhas = []
            for linha in ElementTree.fromstring(pacote.read(nome)).iter(f"{_XLSX}row"):
                celulas = {}
                for celula in linha.iter(f"{_XLSX}c"):
                    valor = celula.findtext(f"{_XLSX}v") or ""
                    if celula.get("t") == "s" and valor:
                        valor = textos[int(valor)]
                    elif celula.get("t") == "inlineStr":
                        valor = "".join(parte.text or "" for parte in celula.iter(f"{_XLSX}t"))
                    celulas[re.sub(r"\d", "", celula.get("r", ""))] = valor.strip()
                linhas.append(celulas)
            yield linhas


def sistemas_da_planilha(arquivo):
    """{"folha": {("2309508", "P"): True}} para cada prefeitura, câmara e previdência do Ceará na planilha de clientes.

    Só entram os sistemas com coluna na planilha. Uma entidade em duas linhas vale se uma delas tiver o sistema.
    """
    try:
        abas = list(_linhas_xlsx(arquivo))
    except (zipfile.BadZipFile, ElementTree.ParseError, KeyError, IndexError) as erro:
        raise ValueError("O arquivo não é uma planilha do Excel (.xlsx)") from erro
    for linhas in abas:
        titulos = linhas[0] if linhas else {}
        colunas = {chave: letra for chave, _, nomes in SISTEMAS for letra, texto in titulos.items() if sem_acento(texto) in nomes}
        if colunas:
            break
    else:
        raise ValueError("Nenhuma aba tem as colunas FOLHA, CONT, PATR ou VEI na primeira linha")
    por_tamanho = sorted(((nome, codigo) for codigo, nome in _municipios().items()), key=lambda m: -len(m[0]))
    por_tamanho = [(grafia, codigo_municipio(nome=nome)) for grafia, nome in OUTRAS_GRAFIAS.items()] + por_tamanho
    achadas = {chave: {} for chave in colunas}
    for linha in linhas[1:]:
        nome = sem_acento(linha.get("A"))
        nome = re.sub(r"\bpm\b", "prefeitura", re.sub(r"\bcm\b", "camara", nome))
        tipo = tipo_entidade(nome)
        codigo = next((c for municipio, c in por_tamanho if f" {municipio} " in f" {nome} "), "")
        if tipo == "O" or not codigo or nome.startswith("total ") or _OUTRO_ESTADO.search(nome):
            continue
        for chave, coluna in colunas.items():
            tem = linha.get(coluna, "") not in ("", "0")
            achadas[chave][codigo, tipo] = achadas[chave].get((codigo, tipo), False) or tem
    if not any(any(entidades.values()) for entidades in achadas.values()):
        raise ValueError("Nenhuma prefeitura, câmara ou previdência do Ceará está marcada nas colunas dos sistemas")
    return achadas


def grupo_compacto(entidades):
    """[("2309508", "P"), ("2309508", "C")] vira ["2309508PC"], o formato guardado na configuração."""
    tipos = {}
    for codigo, tipo in entidades:
        tipos.setdefault(codigo, set()).add(tipo)
    return [codigo + "".join(tipo for tipo in "PCIO" if tipo in tipos[codigo]) for codigo in sorted(tipos)]


def abrir_grupo(grupo):
    """O caminho de volta: o conjunto de (município, tipo)."""
    return {(texto[:7], tipo) for texto in grupo for tipo in texto[7:]}


def normalizar_grupo(grupo):
    return [texto for texto in grupo if isinstance(texto, str) and re.fullmatch(r"23\d{5}[PCIO]{1,4}", texto)] if isinstance(grupo, list) else []


def sistemas_da_tela(sim_alerts):
    """Os sistemas com alguém na lista, no formato que a tela do SIM recebe."""
    return [{"id": chave, "nome": nome, "entidades": sim_alerts[chave]} for chave, nome, _ in SISTEMAS if sim_alerts.get(chave)]


def acompanhadas(retrato_):
    """O conjunto de (município, tipo) de um retrato."""
    return {(codigo, tipo) for codigo, situacao in (retrato_ or {}).get("municipios", {}).items() for tipo in re.findall(r"[PCIO]", situacao)}


def nome_municipio(codigo):
    dados = json.loads(MAPA_CEARA.read_text(encoding="utf-8"))["municipios"]
    return dados[codigo][0] if codigo in dados else codigo


class LeitorSim:
    """Uma leitura por minuto, dividida por todas as telas. Depois de falhas seguidas, espera mais para tentar de novo."""

    def __init__(self, intervalo=60):
        self.intervalo = intervalo
        self.sessao = {}  # token da API, reaproveitado entre as leituras
        self.registros = {}  # últimos registros baixados do robô
        self._trava = threading.Lock()
        self._leituras = {}

    def ler(self, chave, buscar, espera=0, intervalo=None, juntar=com_novidades):
        """Devolve (retrato, erro) sem esperar a rede; só a primeira leitura pode aguardar até `espera` segundos."""
        with self._trava:
            leitura = self._leituras.get(chave)
            if leitura is None:
                if len(self._leituras) >= 4:  # competências antigas não ficam para sempre
                    self._leituras.pop(next(iter(self._leituras)))
                leitura = self._leituras[chave] = {"retrato": None, "erro": "", "falhas": 0, "proxima": 0, "lendo": None}
            if leitura["lendo"] is None and time.monotonic() >= leitura["proxima"]:
                leitura["lendo"] = threading.Event()
                threading.Thread(target=self._buscar, args=(leitura, buscar, intervalo or self.intervalo, juntar), name="ss_sim", daemon=True).start()
            lendo = leitura["lendo"]
        if espera and lendo and not leitura["retrato"]:
            lendo.wait(espera)
        return leitura["retrato"], leitura["erro"]

    def _buscar(self, leitura, buscar, intervalo, juntar):
        try:
            novo, erro = buscar(), ""
        except Exception as falha:  # a TV mostra o motivo; nada aqui pode derrubar as próximas leituras
            novo, erro = None, str(falha)[:180] or type(falha).__name__
        with self._trava:
            if novo:
                leitura["retrato"] = juntar(leitura["retrato"], novo)
            leitura["erro"] = erro
            leitura["falhas"] = leitura["falhas"] + 1 if erro else 0
            leitura["proxima"] = time.monotonic() + intervalo * min(5, max(1, leitura["falhas"]))
            lendo, leitura["lendo"] = leitura["lendo"], None
        lendo.set()
