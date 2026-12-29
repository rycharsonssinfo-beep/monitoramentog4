"""Consulta à API de Dados Abertos do TCE-CE: quais entidades já têm o balancete da competência.

Lista vazia quer dizer "sem envio"; falha de conexão nunca vira "sem envio". A API não informa a hora do envio.
"""

import base64
import http.client
import json
import ssl
import threading
import time
import urllib.parse
import urllib.request
from collections import Counter, deque
from datetime import datetime, timedelta, timezone

SERVIDOR = "api-dados-abertos.tce.ce.gov.br"
CAMINHO = "/sim/balancetes_contabeis"
FUSO = timezone(timedelta(hours=-3))  # Ceará, qualquer que seja o relógio do computador

CONEXOES = 3
PAUSA_ENTRE_CONSULTAS = 0.25
TENTATIVAS_POR_CONSULTA = 4
LIMITE_DA_VARREDURA = 240  # segundos


class Recusado(Exception):
    """O TCE respondeu, mas negou o acesso deste computador."""


class CertificadoInvalido(Exception):
    pass


def agora():
    return datetime.now(FUSO).replace(microsecond=0)


def chave(entidade):
    return f"{entidade['codigo']}-{entidade['tipo']}"


def nome(entidade):
    return f"{entidade['tipo']} de {entidade['municipio']}"


# --------------------------------------------------------------- consulta

def contexto_tls():
    contexto = ssl.create_default_context()
    # O Python 3.13 passou a recusar certificados válidos com detalhes fora do
    # padrão. Cadeia e nome do servidor continuam sendo verificados.
    contexto.verify_flags &= ~getattr(ssl, "VERIFY_X509_STRICT", 0)
    return contexto


class Cliente:
    """Uma conexão com o TCE, reaproveitada entre as consultas."""

    def __init__(self, contexto):
        self.contexto = contexto
        self.conexao = None

    def conectar(self):
        proxy = None
        if not urllib.request.proxy_bypass(SERVIDOR):
            proxy = urllib.request.getproxies().get("https")
        if proxy:
            p = urllib.parse.urlsplit(proxy if "://" in proxy else "http://" + proxy)
            conexao = http.client.HTTPSConnection(p.hostname, p.port or 8080, timeout=6, context=self.contexto)
            cabecalhos = {}
            if p.username:
                conta = f"{urllib.parse.unquote(p.username)}:{urllib.parse.unquote(p.password or '')}"
                cabecalhos["Proxy-Authorization"] = "Basic " + base64.b64encode(conta.encode()).decode()
            conexao.set_tunnel(SERVIDOR, 443, cabecalhos)
        else:
            conexao = http.client.HTTPSConnection(SERVIDOR, 443, timeout=6, context=self.contexto)
        try:
            conexao.connect()
        except ssl.SSLCertVerificationError as erro:
            conexao.close()
            raise CertificadoInvalido(str(erro)) from erro
        except Exception:
            conexao.close()
            raise
        conexao.sock.settimeout(30)
        self.conexao = conexao

    def fechar(self):
        if self.conexao:
            self.conexao.close()
        self.conexao = None

    def tem_dados(self, codigo, unidade, competencia):
        """True se já há balancete da unidade gestora na competência."""
        consulta = urllib.parse.urlencode({
            "codigo_municipio": codigo,
            "exercicio_orcamento": competencia // 100 * 100,
            "data_referencia_doc": competencia,
            "codigo_unidade_gestora": unidade,
            "$count": 1,
        })
        self.conexao.request("GET", f"{CAMINHO}?{consulta}", headers={"Accept": "application/json"})
        resposta = self.conexao.getresponse()
        corpo = resposta.read()
        if resposta.status in (401, 403, 429):
            raise Recusado(f"HTTP {resposta.status}")
        if resposta.status != 200:
            raise ValueError(f"HTTP {resposta.status}")
        linhas = json.loads(corpo)["elements"]
        if not isinstance(linhas, list):
            raise ValueError("resposta fora do formato")
        for linha in linhas:
            # Sem esta conferência, um filtro ignorado pela API viraria entrega falsa.
            if (str(linha["codigo_municipio"]).strip() != codigo
                    or int(linha["codigo_unidade_gestora"]) != unidade
                    or int(linha["data_referencia_doc"]) != competencia):
                raise ValueError("a resposta não é da entidade consultada")
        return bool(linhas)


def varrer(entidades, competencia, rodada, limite=LIMITE_DA_VARREDURA, criar_cliente=None,
           ao_responder=None, parar=None):
    """Consulta as entidades. Devolve ({chave: (tem_dados, hora)}, números, erro_fatal).

    ao_responder(entidade, tem_dados, hora) é chamada a cada resposta, para o alerta não esperar a leitura acabar.

    Quem não respondeu fica fora do resultado: falha nunca vira "não entregou".
    """
    contexto = contexto_tls() if criar_cliente is None else None
    criar_cliente = criar_cliente or (lambda: Cliente(contexto))
    fila = deque((e, 0) for e in entidades)
    resultados, numeros, tempos, fatal = {}, Counter(), [], []
    trava = threading.Lock()
    fim = time.monotonic() + limite

    def trabalhar():
        cliente = criar_cliente()
        espera = 1
        try:
            while time.monotonic() < fim and not fatal and not (parar and parar.is_set()):
                with trava:
                    if not fila:
                        return
                if cliente.conexao is None:
                    try:
                        cliente.conectar()
                        espera = 1
                        with trava:
                            numeros["conexoes"] += 1
                    except CertificadoInvalido as erro:
                        fatal.append(f"certificado do TCE não reconhecido por este computador: {erro}")
                        return
                    except (OSError, http.client.HTTPException) as erro:
                        with trava:
                            numeros["conexoes_com_falha"] += 1
                            numeros[f"erro: {type(erro).__name__}"] += 1
                        time.sleep(min(espera, max(0, fim - time.monotonic())))
                        espera = min(espera * 2, 4)
                        continue
                with trava:
                    if not fila:
                        return
                    entidade, tentativas = fila.popleft()
                unidades = entidade["unidades"]
                n = rodada + tentativas
                unidade = unidades[n % len(unidades)]
                inicio = time.monotonic()
                momento = agora()
                try:
                    tem = cliente.tem_dados(entidade["codigo"], unidade, competencia)
                    if tem and len(unidades) > 1:
                        # Um órgão da prefeitura pode prestar contas à parte, como o
                        # SAAE de Banabuiú em 11/2026. Só conta com dois deles.
                        tem = cliente.tem_dados(entidade["codigo"], unidades[(n + 1) % len(unidades)], competencia)
                    # Vazio vale desde antes da consulta; entregue, desde a resposta.
                    momento = agora() if tem else momento
                    with trava:
                        tempos.append(time.monotonic() - inicio)
                        numeros["consultas"] += 1
                        resultados[chave(entidade)] = (tem, momento)
                        if ao_responder:
                            ao_responder(entidade, tem, momento)
                    time.sleep(PAUSA_ENTRE_CONSULTAS)
                except Recusado as erro:
                    fatal.append(f"o TCE recusou o acesso deste computador ({erro})")
                    return
                except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as erro:
                    cliente.fechar()
                    with trava:
                        numeros["consultas_com_falha"] += 1
                        numeros[f"erro: {type(erro).__name__}"] += 1
                        if tentativas + 1 < TENTATIVAS_POR_CONSULTA:
                            fila.append((entidade, tentativas + 1))
                    time.sleep(1)
        finally:
            cliente.fechar()

    linhas = [threading.Thread(target=trabalhar, daemon=True) for _ in range(CONEXOES)]
    for linha in linhas:
        linha.start()
    for linha in linhas:
        linha.join()
    numeros["sem_resposta"] = len(entidades) - len(resultados)
    numeros["tempo_medio_ms"] = round(1000 * sum(tempos) / len(tempos)) if tempos else 0
    return resultados, numeros, fatal[0] if fatal else None
