#!/usr/bin/env python3
"""Teste: entregas do SIM lidas direto da API de Dados Abertos do TCE-CE.

Uma entidade é considerada entregue quando a API passa a ter o balancete
contábil dela na competência. A API não informa a hora do envio: o que se
registra é a hora em que os dados foram vistos e a última consulta em que
ainda não estavam lá.

Só faz leitura na API e grava na pasta "dados". Não usa senha, não acessa o
Supabase e não conversa com o robô do SIM. Precisa apenas do Python 3.9+.
"""

import argparse
import base64
import csv
import http.client
import io
import json
import os
import socket
import ssl
import sys
import threading
import time
import urllib.parse
import urllib.request
from collections import Counter, deque
from datetime import date, datetime
from pathlib import Path

VERSAO = "0.1.1"
SERVIDOR = "api-dados-abertos.tce.ce.gov.br"
CAMINHO = "/sim/balancetes_contabeis"
PASTA = Path(__file__).resolve().parent
PORTA_TRAVA = 47615  # impede duas cópias abertas ao mesmo tempo

CONEXOES = 3
PAUSA_ENTRE_CONSULTAS = 0.25
TENTATIVAS_POR_CONSULTA = 4
LIMITE_DA_VARREDURA = 240  # segundos
RECONFERIR = 5  # entregues conferidas de novo a cada varredura


class Recusado(Exception):
    """O TCE respondeu, mas negou o acesso deste computador."""


class CertificadoInvalido(Exception):
    pass


def agora():
    return datetime.now().astimezone().replace(microsecond=0)


def hora(iso):
    return datetime.fromisoformat(iso).strftime("%d/%m/%Y %H:%M:%S") if iso else ""


def competencia_padrao(hoje=None):
    """Mês anterior ao atual, no formato AAAAMM."""
    hoje = hoje or date.today()
    ano, mes = (hoje.year, hoje.month - 1) if hoje.month > 1 else (hoje.year - 1, 12)
    return ano * 100 + mes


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


def varrer(entidades, competencia, rodada, limite=LIMITE_DA_VARREDURA, criar_cliente=None):
    """Consulta as entidades. Devolve ({chave: (tem_dados, hora)}, números, erro_fatal).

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
            while time.monotonic() < fim and not fatal:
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
                    with trava:
                        tempos.append(time.monotonic() - inicio)
                        numeros["consultas"] += 1
                        # Vazio vale desde antes da consulta; entregue, desde a resposta.
                        resultados[chave(entidade)] = (tem, (agora() if tem else momento).isoformat())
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


# ---------------------------------------------------------------- registro

def aplicar(estado, entidades, resultados):
    """Atualiza o estado. Devolve (novas, quantas já estavam na API)."""
    novas, ja_estavam = [], 0
    for entidade in entidades:
        k = chave(entidade)
        if k not in resultados:
            continue
        tem, momento = resultados[k]
        item = estado["entidades"].setdefault(k, {})
        if tem and not item.get("visto_em"):
            item["visto_em"] = momento
            # Sem consulta anterior vazia não há como saber quando chegou.
            item["ja_estava"] = not item.get("vazio_em")
            if item["ja_estava"]:
                ja_estavam += 1
            else:
                novas.append(entidade)
        elif tem:
            item.pop("sumiu_em", None)
        elif item.get("visto_em"):
            item.setdefault("sumiu_em", momento)
            item["vezes_que_sumiu"] = item.get("vezes_que_sumiu", 0) + 1
        else:
            item["vazio_em"] = momento
    return novas, ja_estavam


def gravar(destino, texto, codificacao="utf-8"):
    temporario = destino.with_name(destino.name + ".tmp")
    temporario.write_text(texto, encoding=codificacao, newline="")
    os.replace(temporario, destino)


def ler_estado(arquivo, competencia):
    try:
        estado = json.loads(arquivo.read_text(encoding="utf-8"))
        if estado.get("competencia") == competencia and isinstance(estado.get("entidades"), dict):
            return estado
        raise ValueError("estado de outra competência")
    except FileNotFoundError:
        pass
    except (ValueError, AttributeError):
        os.replace(arquivo, arquivo.with_suffix(f".estragado-{int(time.time())}.json"))
    return {"versao": VERSAO, "competencia": competencia, "entidades": {}}


def planilha(estado, entidades):
    """Situação das entidades, com o intervalo em que cada entrega apareceu."""
    saida = [["Código TCE", "Entidade", "Situação", "Visto na API em", "Última consulta sem dados",
              "Observação"]]
    for e in entidades:
        item = estado["entidades"].get(chave(e), {})
        if item.get("visto_em"):
            situacao = "Entregue"
        else:
            situacao = "Sem dados" if item.get("vazio_em") else "Ainda não consultada"
        obs = "Já estava na API na primeira consulta" if item.get("ja_estava") else ""
        if item.get("vezes_que_sumiu"):
            obs = (obs + "; " if obs else "") + f"os dados sumiram da API {item['vezes_que_sumiu']} vez(es)"
        saida.append([e["codigo"], nome(e), situacao, hora(item.get("visto_em")),
                      hora(item.get("vazio_em")), obs])
    return saida


def texto_csv(linhas):
    destino = io.StringIO()
    csv.writer(destino, delimiter=";", lineterminator="\r\n").writerows(linhas)
    return destino.getvalue()


class Registro:
    def __init__(self, pasta, competencia):
        pasta.mkdir(parents=True, exist_ok=True)
        self.arquivo_estado = pasta / f"estado_{competencia}.json"
        self.arquivo_entregas = pasta / f"entregas_{competencia}.csv"
        self.arquivo_varreduras = pasta / "varreduras.csv"
        self.pendentes = []

    def salvar(self, estado, entidades):
        gravar(self.arquivo_estado, json.dumps(estado, ensure_ascii=False, indent=1))
        try:
            gravar(self.arquivo_entregas, texto_csv(planilha(estado, entidades)), "utf-8-sig")
        except PermissionError:
            print("  (feche a planilha de entregas: ela está aberta e não pôde ser atualizada)")

    def varredura(self, linha):
        self.pendentes.append(linha)
        nova = not self.arquivo_varreduras.exists()
        linhas = list(self.pendentes)
        if nova:
            linhas.insert(0, ["Início", "Duração (s)", "Entidades", "Sem resposta", "Conexões",
                              "Conexões com falha", "Consultas com falha", "Tempo médio (ms)", "Erros"])
        try:
            with open(self.arquivo_varreduras, "a", encoding="utf-8-sig" if nova else "utf-8", newline="") as f:
                f.write(texto_csv(linhas))
            self.pendentes.clear()
        except PermissionError:
            pass  # aberta no Excel: as linhas ficam guardadas para a próxima vez


# ---------------------------------------------------------------- execução

def rodar(args):
    entidades = json.loads((PASTA / "entidades.json").read_text(encoding="utf-8"))
    print(f"Teste da API do TCE para o SIM, versão {VERSAO}")
    print("Pode deixar esta janela minimizada. O robô do SIM continua igual. Para parar, feche a janela.")
    print("A primeira leitura leva alguns minutos.\n")
    rodada = 0
    atual = None
    while True:
        competencia = args.competencia or competencia_padrao()
        if competencia != atual:
            atual = competencia
            registro = Registro(args.saida, competencia)
            estado = ler_estado(registro.arquivo_estado, competencia)
            print(f"Competência {competencia % 100:02d}/{competencia // 100}, {len(entidades)} entidades.")
            if competencia // 100 != 2026:
                print("ATENÇÃO: a lista de unidades gestoras é de 2026 e precisa ser refeita para este ano.")
        entregues = [e for e in entidades if estado["entidades"].get(chave(e), {}).get("visto_em")]
        ja = {chave(e) for e in entregues}
        alvo = [e for e in entidades if chave(e) not in ja]
        # Primeiro quem está há mais tempo sem resposta: se o tempo da leitura
        # acabar antes da lista, os que faltaram abrem a próxima.
        alvo.sort(key=lambda e: estado["entidades"].get(chave(e), {}).get("vazio_em") or "")
        inicio_reconf = rodada * RECONFERIR % len(entregues) if entregues else 0
        alvo += (entregues + entregues)[inicio_reconf:inicio_reconf + min(RECONFERIR, len(entregues))]

        inicio, relogio = agora(), time.monotonic()
        resultados, numeros, fatal = varrer(alvo, competencia, rodada)
        duracao = time.monotonic() - relogio
        novas, ja_estavam = aplicar(estado, entidades, resultados)
        registro.salvar(estado, entidades)
        erros = ", ".join(f"{k[6:]} {v}" for k, v in sorted(numeros.items()) if k.startswith("erro: "))
        registro.varredura([hora(inicio.isoformat()), round(duracao), len(alvo), numeros["sem_resposta"],
                            numeros["conexoes"], numeros["conexoes_com_falha"], numeros["consultas_com_falha"],
                            numeros["tempo_medio_ms"], fatal or erros])

        vistos = sum(1 for i in estado["entidades"].values() if i.get("visto_em"))
        print(f"{inicio:%d/%m %H:%M:%S}  {vistos} entregues de {len(entidades)}"
              f" | {numeros['sem_resposta']} sem resposta | {round(duracao)} s")
        if ja_estavam:
            print(f"  {ja_estavam} já estavam na API na primeira consulta delas.")
        for e in novas:
            print(f"  >>> NOVA NA API: {nome(e)}")
        if fatal:
            print(f"  PROBLEMA: {fatal}")
        elif not resultados:
            print("  Nenhuma resposta do TCE nesta leitura. Vou tentar de novo.")
        rodada += 1
        if args.uma_vez:
            return 1 if fatal or not resultados else 0
        # Acesso negado ou certificado não se resolvem insistindo.
        time.sleep(1800 if fatal else max(20, args.intervalo - duracao))


def principal():
    p = argparse.ArgumentParser(description="Teste da API do TCE para as entregas do SIM")
    p.add_argument("--competencia", type=int, help="AAAAMM; o normal é o mês anterior ao atual")
    p.add_argument("--intervalo", type=int, default=120, help="segundos entre o início das leituras")
    p.add_argument("--saida", type=Path, default=PASTA / "dados")
    p.add_argument("--uma-vez", action="store_true", help="faz uma leitura e termina")
    args = p.parse_args()
    if args.competencia and not (200800 < args.competencia < 210000 and 1 <= args.competencia % 100 <= 12):
        p.error("competência inválida; use AAAAMM, por exemplo 202611")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    trava = socket.socket()
    try:
        trava.bind(("127.0.0.1", PORTA_TRAVA))
    except OSError:
        print("O teste já está aberto em outra janela.")
        return 2
    try:
        return rodar(args)
    except KeyboardInterrupt:
        print("\nTeste encerrado.")
        return 0
    finally:
        trava.close()


if __name__ == "__main__":
    sys.exit(principal())
