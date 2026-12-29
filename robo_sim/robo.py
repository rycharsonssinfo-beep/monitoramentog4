#!/usr/bin/env python3
"""Robô do SIM: lê as entregas direto da API de Dados Abertos do TCE-CE e manda a situação ao painel.

Só precisa do Python 3.9+. Não usa login nem o site da Consulta TCE. A janela é uma página servida neste computador
(127.0.0.1) e aberta em uma janela própria do navegador; fechá-la não para o robô.
"""

import argparse
import csv
import http.server
import io
import json
import logging
import logging.handlers
import os
import secrets
import socket
import sys
import threading
import time
import unicodedata
import urllib.parse
import uuid
from datetime import timedelta
from pathlib import Path

import janela_windows as windows
import painel
import tce
from nucleo import (PARADA, Dia, Mes, anterior, carregar, com_traco, competencia_atual, gravar, importar_teste, ler,
                    nome_do_mes)
from tce import agora, chave, nome

VERSAO = "2.0.3"
PASTA = Path(__file__).resolve().parent
PORTA = 47616
INTERVALO_DO_ANTERIOR = 300
BATIDA = 60  # segundos entre os sinais de vida
VALIDADE_DO_ALERTA = 600  # o alerta que não conseguiu sair neste tempo não sai mais: a entrega fica só no painel
AJUSTES = {"tv": False, "fundo": True, "aviso": False, "parou": True, "intervalo": 2}
log = logging.getLogger("robo")


def hm(texto):
    return ler(texto).strftime("%H:%M")


def dia_e_hora(texto, hoje):
    quando = ler(texto)
    return quando.strftime("%H:%M" if quando.date() == hoje.date() else "%d/%m às %H:%M")


class Robo:
    def __init__(self, pasta, entidades, varrer=tce.varrer, enviar=painel.enviar, relogio=agora):
        pasta.mkdir(parents=True, exist_ok=True)
        self.pasta, self.entidades, self.varrer, self.enviar, self.agora = pasta, entidades, varrer, enviar, relogio
        self.trava = threading.RLock()
        guardado = carregar(pasta / "ajustes.json", {})
        self.ajustes = {k: guardado[k] if type(guardado.get(k)) is type(v) else v for k, v in AJUSTES.items()}
        self.escritor = guardado.get("escritor") or str(uuid.uuid4())
        self.chave = painel.chave_do_robo(pasta / "chave.bin")
        self._guardar_ajustes()
        self.inicio = relogio()
        self.dia = Dia(pasta)
        self.meses = {}
        self.fila = carregar(pasta / "fila.json", [])  # alertas à espera de envio
        self.enviado = {}  # competência: o que o banco já tem
        self.lidos = set()  # meses já lidos desde que o robô abriu
        self.rodada = 0
        self.lendo = None  # {"competencia", "lidas", "total"}
        self.pausado, self.retomada = None, None
        self.proxima = 0
        self.anterior_lido = None  # relógio monotônico da última leitura do mês anterior
        self.falha_tce = self.falha_painel = ""
        self.sem_painel_desde = None
        self.pode_alertar = None
        self.disse_sem_tce = False
        self.aviso_de_parada = carregar(pasta / "parada.json", {}) or None
        self.avisou_parada = False
        self.acorda_leitor, self.acorda_painel = threading.Event(), threading.Event()
        self.interrompe, self.fim = threading.Event(), threading.Event()
        self.icone = windows.Icone(self.menu)
        self.janelas, self.ultima_janela = 0, None
        self.endereco = ""

    # ------------------------------------------------------------- estado

    def _guardar_ajustes(self):
        gravar(self.pasta / "ajustes.json", {**self.ajustes, "escritor": self.escritor})

    def mes(self, competencia):
        with self.trava:
            if competencia not in self.meses:
                self.meses[competencia] = Mes(self.pasta, competencia, self.entidades)
            return self.meses[competencia]

    def atuais(self):
        competencia = competencia_atual(self.agora())
        return self.mes(competencia), self.mes(anterior(competencia))

    def tce_parado(self):
        """O TCE deixou de responder há mais de 10 minutos (ou ainda não respondeu desde que o robô abriu)."""
        lido = self.atuais()[0].lido
        base = max(ler(lido), self.inicio, self.retomada or self.inicio) if lido else self.inicio
        return (self.agora() - base).total_seconds() > max(PARADA, self.ajustes["intervalo"] * 60 + 300)

    # ------------------------------------------------------------ leitura

    def ler_mes(self, mes, reconferir=True):
        """Uma leitura. Devolve True quando o TCE respondeu quase tudo."""
        alvo = mes.alvo(self.rodada, reconferir)
        if not alvo:
            return True
        antes = mes.lido
        intervalo = self.ajustes["intervalo"] * 60
        if mes.competencia != competencia_atual(self.agora()):
            intervalo = max(intervalo, INTERVALO_DO_ANTERIOR)
        limite = max(PARADA, intervalo * 1.5 + 120)
        em_parada = []
        with self.trava:
            self.lendo = {"competencia": mes.competencia, "lidas": 0, "total": len(alvo), "primeira": not mes.completo()}

        def respondeu(entidade, tem, momento):
            with self.trava:
                self.lendo["lidas"] += 1
                item = mes.aplicar(entidade, tem, momento, limite, self.retomada)
                if not item:
                    return
                log.info("Nova entrega: %s, %s (%s)", nome(entidade), com_traco(mes.competencia), item["chegou"])
                if item["chegou"] == "parada":
                    em_parada.append(nome(entidade))
                elif item["alerta"] == "fila":
                    if self.ajustes["tv"]:
                        self.fila.append({"evento": mes.evento(entidade), "chave": chave(entidade),
                                          "competencia": mes.competencia})
                        self._guardar_fila()
                    else:
                        item["alerta"] = "painel"
                mes.salvar()
            self.acorda_painel.set()
            if self.ajustes["aviso"] and item["chegou"] == "vivo":
                self.icone.avisar(f"{entidade['municipio']} enviou o SIM",
                                  f"{entidade['tipo']}, {nome_do_mes(mes.competencia)}, às {momento:%H:%M}.")

        resultados, numeros, fatal = self.varrer(alvo, mes.competencia, self.rodada, ao_responder=respondeu,
                                                 parar=self.interrompe)
        boa = not fatal and not self.interrompe.is_set() and numeros["sem_resposta"] <= len(alvo) * 0.05
        with self.trava:
            self.lendo = None
            self.falha_tce = fatal or ("" if boa else "O TCE não respondeu a todas as consultas")
            if boa:
                mes.lido = self.agora().isoformat()
                self.lidos.add(mes.competencia)
            mes.salvar()
            parou = (boa and antes and mes.competencia == competencia_atual(self.agora())
                     and (ler(mes.lido) - ler(antes)).total_seconds() > limite)
            if parou:
                volta = max(self.inicio, self.retomada or self.inicio, ler(antes))
                self.aviso_de_parada = {"de": antes, "ate": volta.isoformat(), "entregas": []}
            if self.aviso_de_parada and (parou or em_parada):
                self.aviso_de_parada["entregas"] += em_parada
                gravar(self.pasta / "parada.json", self.aviso_de_parada)
        if numeros["sem_resposta"] or fatal:
            log.warning("Leitura %s com falhas: %s %s", mes.competencia, dict(numeros), fatal or "")
        self.acorda_painel.set()
        return boa

    def ciclo(self):
        """Lê o mês atual e, a cada 5 minutos, quem ficou devendo o anterior. Devolve se o TCE respondeu."""
        atual, passado = self.atuais()
        with self.trava:  # na virada, o mês que saiu da conta deixa de ocupar memória
            self.meses = {m.competencia: m for m in (atual, passado)}
        boa = self.ler_mes(atual)
        if boa:
            with self.trava:
                self.dia.leitura(self.agora(), max(PARADA, self.ajustes["intervalo"] * 90 + 120), self.retomada)
        agora_ = time.monotonic()
        espera = max(INTERVALO_DO_ANTERIOR, self.ajustes["intervalo"] * 60) - 30
        if boa and (self.anterior_lido is None or self.anterior_lido[0] != passado.competencia
                    or agora_ - self.anterior_lido[1] >= espera or not passado.completo()):
            if self.ler_mes(passado, reconferir=False):
                self.anterior_lido = (passado.competencia, agora_)
                with self.trava:  # sem ninguém pendente, a leitura também vale
                    passado.lido = self.agora().isoformat()
                    self.lidos.add(passado.competencia)
                    passado.salvar()
        self.rodada += 1
        return boa

    def leitor(self):
        while not self.fim.is_set():
            if self.pausado:
                self.acorda_leitor.wait()
                self.acorda_leitor.clear()
                continue
            comeco = time.monotonic()
            self.interrompe.clear()
            try:
                boa = self.ciclo()
            except Exception:
                log.exception("Falha na leitura")
                with self.trava:
                    self.lendo, boa = None, False
                    self.falha_tce = "Falha inesperada na leitura; veja dados/robo.log"
            self._avisar_parada()
            espera = self.ajustes["intervalo"] * 60 - (time.monotonic() - comeco)
            if not boa:
                espera = 300 if "recusou" in self.falha_tce or "certificado" in self.falha_tce else 40
            self.proxima = time.monotonic() + max(15, espera)
            self.acorda_leitor.wait(max(15, espera))
            self.acorda_leitor.clear()

    def _avisar_parada(self):
        parado = self.tce_parado() or bool(self.sem_painel_desde
                                           and (self.agora() - self.sem_painel_desde).total_seconds() > PARADA)
        if parado and not self.avisou_parada and self.ajustes["parou"]:
            quem = "O TCE não responde" if self.tce_parado() else "Sem conexão com o painel"
            self.icone.avisar("Robô do SIM", f"{quem} há mais de 10 minutos. O robô continua tentando.")
        self.avisou_parada = parado

    # ------------------------------------------------------------- painel

    def _guardar_fila(self):
        gravar(self.pasta / "fila.json", self.fila)

    def _marcar(self, avisos, como):
        with self.trava:
            for aviso in avisos:
                mes = self.mes(aviso["competencia"])
                item = mes.itens.get(aviso["chave"])
                if item:
                    item["alerta"] = como
                    mes.salvar()
            ids = {a["evento"]["event_id"] for a in avisos}
            self.fila = [a for a in self.fila if a["evento"]["event_id"] not in ids]
            self._guardar_fila()

    def publicar(self, status="online", alertas=None):
        """Um envio ao painel: sinal de vida, o que mudou e os alertas da fila. Lança SemConexao ou Recusa."""
        alertas = self.ajustes["tv"] if alertas is None else alertas
        with self.trava:
            limite = self.agora() - timedelta(seconds=VALIDADE_DO_ALERTA)
            velhos = [a for a in self.fila if not self.ajustes["tv"] or ler(a["evento"]["detectado_em"]) < limite]
            if velhos:
                self._marcar(velhos, "painel")
            # Copiada aqui: o que chegar durante o envio fica para o próximo.
            avisos = sorted(self.fila, key=lambda a: a["evento"]["detectado_em"])[:200] if alertas else []
            registros, inteiros = [], {}
            for mes in self.atuais():
                # Antes da primeira leitura a hora guardada pode ser mais velha que a do banco, que recusaria o registro.
                if not mes.completo() or mes.competencia not in self.lidos:
                    continue
                registro, competencia = mes.registro(), com_traco(mes.competencia)
                conteudo = json.dumps({**registro, "lido": 0}, sort_keys=True)
                linha = {"competencia": competencia, "lido": mes.lido}
                if self.enviado.get(competencia) != conteudo:
                    linha["registro"], inteiros[competencia] = registro, conteudo
                registros.append(linha)
            ultima = max(((i["visto_em"], e) for m in self.atuais() for e in self.entidades
                          if (i := m.itens.get(chave(e), {})).get("chegou") == "vivo" and i.get("visto_em")),
                         key=lambda x: x[0], default=None)
            envio = {
                "escritor": self.escritor, "alertas": alertas, "status": status, "versao": VERSAO,
                "iniciado_em": self.inicio.isoformat(), "fila": len(self.fila), "erro": self.falha_tce[:300],
                "ultimo_municipio": ultima[1]["municipio"] if ultima else "",
                "ultimo_orgao": ultima[1]["tipo"] if ultima else "",
                "registros": registros, "eventos": [a["evento"] for a in avisos],
            }
        resposta = self.enviar(self.chave, envio)
        with self.trava:
            self.enviado.update(inteiros)
            for competencia in resposta.get("faltam") or []:
                self.enviado.pop(competencia, None)
            self.pode_alertar = bool(resposta.get("pode_alertar"))
        if avisos:
            self._marcar(avisos, "tv")
        return resposta

    def bater(self):
        """Envia e trata as recusas. O sinal só sai enquanto há leitura: a TV avisa quando ele falta por 5 minutos."""
        if self.pausado or not self.atuais()[0].lido:
            return
        if self.tce_parado():
            if not self.disse_sem_tce:  # um último sinal, para a TV dizer que é o TCE, e não o robô
                self.disse_sem_tce = self._despedir("sem_tce")
            return
        self.disse_sem_tce = False
        try:
            try:
                resposta = self.publicar()
            except painel.Recusa as recusa:
                if str(recusa) not in ("MONITOR_OCUPADO", "ALERTAS_NAO_LIBERADOS"):
                    raise
                # O outro robô está no comando dos alertas (ou o banco ainda não liberou este): segue só com a situação.
                with self.trava:
                    self._marcar(list(self.fila), "painel")
                resposta = self.publicar(alertas=False)
                self.pode_alertar = str(recusa)
            if resposta.get("faltam"):
                self.acorda_painel.set()
            self.falha_painel, self.sem_painel_desde = "", None
        except (painel.SemConexao, painel.Recusa) as erro:
            if self.falha_painel != str(erro):
                log.warning("Painel: %s", erro)
            self.falha_painel = str(erro) or "sem resposta"
            self.sem_painel_desde = self.sem_painel_desde or self.agora()

    def carteiro(self):
        while not self.fim.is_set():
            self.acorda_painel.wait(BATIDA if not self.falha_painel else 20)
            self.acorda_painel.clear()
            if self.fim.is_set():
                return
            try:
                self.bater()
            except Exception:
                log.exception("Falha ao enviar ao painel")
                self.falha_painel = "falha inesperada"
                self.sem_painel_desde = self.sem_painel_desde or self.agora()
            self.icone.texto(f"Robô do SIM: {self.visao_curta()}")
            time.sleep(1)

    # ------------------------------------------------------------- botões

    def ler_agora(self):
        if not self.pausado:
            self.acorda_leitor.set()

    def pausar(self):
        with self.trava:
            if self.pausado:
                self.pausado, self.retomada = None, self.agora()
            else:
                self.pausado = self.agora()
                self.interrompe.set()
        if self.pausado:
            self._despedir("stopped")
        self.acorda_leitor.set()

    def _despedir(self, status):
        """Diz à TV que a leitura parou. Se não der, ela percebe pela falta do sinal. Devolve se conseguiu."""
        try:
            self.publicar(status)
            return True
        except (painel.SemConexao, painel.Recusa):
            pass
        except Exception:
            log.exception("Falha ao avisar a parada")
        return False

    def ajustar(self, nome_, valor):
        if nome_ == "windows":
            windows.iniciar_com_windows(bool(valor))
            return
        if nome_ not in AJUSTES or type(valor) is not type(AJUSTES[nome_]):
            raise ValueError("ajuste desconhecido")
        if nome_ == "intervalo" and valor not in (2, 5, 10):
            raise ValueError("intervalo inválido")
        with self.trava:
            self.ajustes[nome_] = valor
            self._guardar_ajustes()
        if nome_ == "tv":
            self.pode_alertar = None if valor else self.pode_alertar
            self.acorda_painel.set()
        if nome_ == "intervalo":
            self.acorda_leitor.set()

    def entendi(self):
        self.aviso_de_parada = None
        gravar(self.pasta / "parada.json", {})

    def desligar(self):
        if self.fim.is_set():
            return
        log.info("Desligando")
        self.fim.set()
        self.interrompe.set()
        self.acorda_leitor.set()
        self.acorda_painel.set()

    def abrir(self):
        windows.abrir_janela(self.endereco)

    def menu(self):
        return [("Abrir a janela", self.abrir), ("Retomar" if self.pausado else "Pausar", self.pausar),
                ("Desligar o robô", self.desligar)]

    # ------------------------------------------------------------- janela

    def visao_curta(self):
        atual = self.atuais()[0]
        if self.pausado:
            return "pausado"
        if self.tce_parado():
            return "o TCE não está respondendo"
        total = sum(atual.enviou(e) for e in self.entidades)
        return f"{total} de {len(self.entidades)}" + (f", lido às {hm(atual.lido)}" if atual.lido else "")

    def visao(self):
        """Tudo o que a janela mostra."""
        with self.trava:
            momento = self.agora()
            meses = []
            hoje = []
            for mes in self.atuais():
                linhas = []
                for e in self.entidades:
                    i = mes.itens.get(chave(e), {})
                    quando = ""
                    if i.get("visto_em"):
                        quando = "na primeira leitura" if i["chegou"] == "inicio" else dia_e_hora(i["visto_em"], momento)
                        if i["chegou"] == "parada":
                            quando = f"{dia_e_hora(i['vazio_em'], momento)} a {dia_e_hora(i['visto_em'], momento)}"
                        if i["chegou"] != "inicio" and ler(i["visto_em"]).date() == momento.date():
                            hoje.append({"m": e["municipio"], "t": e["tipo"], "h": quando, "em": i["visto_em"],
                                         "alerta": i.get("alerta"), "mes": mes.competencia})
                    linhas.append([e["municipio"], e["tipo"], 1 if i.get("visto_em") else 0 if i else -1, quando])
                meses.append({"id": mes.competencia, "nome": nome_do_mes(mes.competencia), "lido": mes.lido,
                              "completo": mes.completo(), "linhas": linhas})
            tce_parado = self.tce_parado()
            return {
                "versao": VERSAO, "agora": momento.isoformat(), "inicio": self.inicio.isoformat(),
                "pausado": self.pausado and self.pausado.isoformat(), "lendo": self.lendo,
                "falta": max(0, round(self.proxima - time.monotonic())), "meses": meses,
                "hoje": sorted(hoje, key=lambda x: x["em"], reverse=True),
                "trechos": self.dia.hoje(momento), "tce": {"parado": tce_parado, "falha": self.falha_tce},
                "painel": {"falha": self.falha_painel, "fila": len(self.fila)},
                "pode_alertar": self.pode_alertar, "parada": self.aviso_de_parada,
                "ajustes": {**self.ajustes, "windows": windows.inicia_com_windows()},
                "ano_das_unidades": meses[0]["id"] // 100 == 2026,
            }

    def planilha(self, competencia):
        mes = next((m for m in self.atuais() if m.competencia == competencia), self.atuais()[0])
        saida = io.StringIO()
        folha = csv.writer(saida, delimiter=";", lineterminator="\r\n")
        folha.writerow(["Município", "Entidade", "Competência", "Situação", "Visto no TCE em", "Última consulta sem envio"])

        def data(texto):
            return ler(texto).strftime("%d/%m/%Y %H:%M") if texto else ""

        for e in sorted(self.entidades, key=lambda e: (sem_acento(e["municipio"]), e["tipo"])):
            i = mes.itens.get(chave(e), {})
            folha.writerow([e["municipio"], e["tipo"], f"{mes.competencia % 100:02d}/{mes.competencia // 100}",
                            "Enviou" if i.get("visto_em") else "Sem envio" if i else "Ainda não lida",
                            "Antes da primeira leitura" if i.get("chegou") == "inicio" else data(i.get("visto_em")),
                            data(i.get("vazio_em"))])
        return f"sim_{com_traco(mes.competencia)}.csv", saida.getvalue().encode("utf-8-sig")


def sem_acento(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


# --------------------------------------------------------------- servidor da janela

class Servidor(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # no Windows, reaproveitar deixaria dois robôs na mesma porta

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], OSError):
            log.exception("Erro na janela")


def atendente(robo, senha):
    acoes = {"ler": robo.ler_agora, "pausar": robo.pausar, "entendi": robo.entendi, "desligar": robo.desligar}

    class Atendente(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def _liberado(self, parametros):
            """Só a janela deste computador: endereço local e a senha sorteada, que outros sites não conhecem."""
            dita = self.headers.get("X-Robo") or (parametros.get("s") or [""])[0]
            local = self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"
            if local and secrets.compare_digest(dita.encode(), senha.encode()):
                return True
            self.send_error(403)
            return False

        def _responder(self, corpo, tipo, extras=()):
            self.send_response(200)
            for k, v in (("Content-Type", tipo), ("Content-Length", str(len(corpo))), ("Cache-Control", "no-store"),
                         ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                         ("X-Frame-Options", "DENY"), *extras):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(corpo)

        def do_GET(self):
            url = urllib.parse.urlsplit(self.path)
            parametros = urllib.parse.parse_qs(url.query)
            if not self._liberado(parametros):
                return
            if url.path == "/":
                pagina = (PASTA / "janela.html").read_text(encoding="utf-8").replace("__SENHA__", senha)
                self._responder(pagina.encode(), "text/html; charset=utf-8")
            elif url.path in ("/logo.png", "/robo.ico"):
                self._responder((PASTA / url.path[1:]).read_bytes(),
                                "image/png" if url.path.endswith("png") else "image/x-icon")
            elif url.path == "/planilha":
                arquivo, corpo = robo.planilha(int((parametros.get("mes") or ["0"])[0]))
                self._responder(corpo, "text/csv; charset=utf-8",
                                (("Content-Disposition", f'attachment; filename="{arquivo}"'),))
            elif url.path == "/estado":
                self._acompanhar()
            else:
                self.send_error(404)

        def _acompanhar(self):
            """Manda a situação a cada segundo, só quando muda. A conexão aberta também diz que a janela está aberta."""
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            with robo.trava:
                robo.janelas += 1
            threading.Thread(target=windows.identificar_janela, daemon=True).start()
            ultimo = None
            try:
                while not robo.fim.is_set():
                    visao = robo.visao()
                    igual = {k: v for k, v in visao.items() if k not in ("agora", "falta")}
                    # Os segundos correm na própria janela: só a mudança, e um sinal a cada 10 s, viajam.
                    if igual != ultimo or int(time.time()) % 10 == 0:
                        ultimo = json.loads(json.dumps(igual))
                        self.wfile.write(f"data: {json.dumps(visao, ensure_ascii=False)}\n\n".encode())
                        self.wfile.flush()
                    robo.fim.wait(1)
                self.wfile.write(b"event: fim\ndata: {}\n\n")
            except OSError:
                pass
            finally:
                with robo.trava:
                    robo.janelas -= 1
                    robo.ultima_janela = time.monotonic()

        def do_POST(self):
            url = urllib.parse.urlsplit(self.path)
            if not self._liberado({}):
                return
            try:
                tamanho = int(self.headers.get("Content-Length") or 0)
                corpo = json.loads(self.rfile.read(min(tamanho, 2000)) or b"{}")
                if url.path == "/ajuste":
                    robo.ajustar(corpo["nome"], corpo["valor"])
                elif url.path[1:] in acoes:
                    acoes[url.path[1:]]()
                else:
                    self.send_error(404)
                    return
            except (ValueError, KeyError, TypeError, OSError) as erro:
                log.warning("Pedido da janela recusado: %s", erro)
                self.send_error(400)
                return
            self._responder(b"{}", "application/json")

    return Atendente


def principal():
    p = argparse.ArgumentParser(description="Robô do SIM")
    p.add_argument("--sem-janela", action="store_true", help="começa só com o ícone ao lado do relógio")
    p.add_argument("--dados", type=Path, default=PASTA / "dados")
    p.add_argument("--porta", type=int, default=PORTA)
    p.add_argument("--impressao", action="store_true", help="mostra a impressão da chave, para autorizar no banco")
    p.add_argument("--importar-teste", type=Path, metavar="ESTADO", help="estado_AAAAMM.json do programa de teste")
    args = p.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args.dados.mkdir(parents=True, exist_ok=True)
    if args.impressao:
        print(painel.impressao(painel.chave_do_robo(args.dados / "chave.bin")))
        return 0
    if args.importar_teste:
        destino = args.dados / args.importar_teste.name
        print("Importado." if importar_teste(args.importar_teste, destino) else "Este robô já tem dados deste mês.")
        return 0

    registro = logging.handlers.RotatingFileHandler(args.dados / "robo.log", maxBytes=1_000_000, backupCount=3,
                                                    encoding="utf-8")
    registro.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(registro)
    log.setLevel(logging.INFO)

    guardada = args.dados / "janela.json"
    senha = carregar(guardada, {}).get("senha") or secrets.token_urlsafe(24)
    endereco = f"http://127.0.0.1:{args.porta}/?s={senha}"
    classe = type("Vazio", (http.server.BaseHTTPRequestHandler,), {})
    try:
        servidor = Servidor(("127.0.0.1", args.porta), classe)
    except OSError:
        if not args.sem_janela:
            windows.abrir_janela(endereco)  # já está ligado: só mostra a janela
        print("O robô do SIM já está ligado.")
        return 0
    gravar(guardada, {"senha": senha})
    if os.name != "nt":
        guardada.chmod(0o600)

    entidades = json.loads((PASTA / "entidades.json").read_text(encoding="utf-8"))
    robo = Robo(args.dados, entidades)
    robo.endereco = endereco
    servidor.RequestHandlerClass = atendente(robo, senha)
    log.info("Robô %s ligado, %s entidades", VERSAO, len(entidades))
    threads = [threading.Thread(target=alvo, name=alvo.__name__, daemon=True)
               for alvo in (servidor.serve_forever, robo.leitor, robo.carteiro)]
    for t in threads:
        t.start()
    robo.icone.iniciar()
    if not args.sem_janela:
        robo.abrir()
    try:
        while not robo.fim.wait(5):
            fechou = robo.ultima_janela and not robo.janelas and time.monotonic() - robo.ultima_janela > 20
            if fechou and not robo.ajustes["fundo"]:
                robo.desligar()
    except KeyboardInterrupt:
        robo.desligar()
    robo.icone.tirar()
    robo._despedir("offline")
    for t in threads[1:]:
        t.join(8)
    servidor.shutdown()
    log.info("Robô desligado")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
