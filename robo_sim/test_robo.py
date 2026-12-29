"""python -m unittest test_robo   (não acessa o TCE nem o painel)"""

import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

import nucleo
import painel
import robo as modulo
from tce import FUSO, chave

ENTIDADES = [
    {"codigo": "051", "ibge": "2304251", "municipio": "Cruz", "tipo": "Prefeitura", "unidades": [13, 2]},
    {"codigo": "051", "ibge": "2304251", "municipio": "Cruz", "tipo": "Câmara", "unidades": [99]},
    {"codigo": "183", "ibge": "2313708", "municipio": "Umari", "tipo": "Prefeitura", "unidades": [3, 4]},
]
CRUZ_P, CRUZ_C, UMARI_P = map(chave, ENTIDADES)


class Mundo:
    """Relógio, TCE e painel de mentira."""

    def __init__(self, inicio="2026-12-29T09:00:00"):
        self.hora = datetime.fromisoformat(inicio).replace(tzinfo=FUSO)
        self.enviaram, self.mudos, self.fatal = set(), set(), None
        self.envios, self.recusa, self.liberado, self.banco, self.horas = [], None, True, {}, {}
        self.pasta = tempfile.TemporaryDirectory()
        self.abrir()

    def abrir(self):
        self.robo = modulo.Robo(Path(self.pasta.name), ENTIDADES, self.varrer, self.enviar, lambda: self.hora)
        return self.robo

    def varrer(self, alvo, competencia, rodada, ao_responder, parar):
        numeros = Counter()
        for e in alvo:
            if self.fatal or (competencia, chave(e)) in self.mudos:
                numeros["sem_resposta"] += 1
            else:
                ao_responder(e, (competencia, chave(e)) in self.enviaram, self.hora)
        numeros["sem_resposta"] += 0
        return {}, numeros, self.fatal

    def enviar(self, _chave, envio):
        envio = json.loads(json.dumps(envio))
        if self.recusa == "rede":
            raise painel.SemConexao("rede")
        if self.recusa and envio["alertas"]:
            raise painel.Recusa(self.recusa)
        self.envios.append(envio)
        faltam = []
        for r in envio["registros"]:
            if r["lido"] < self.horas.get(r["competencia"], ""):
                continue  # o banco não troca um registro por outro mais velho
            self.horas[r["competencia"]] = r["lido"]
            if "registro" in r:
                self.banco[r["competencia"]] = r["registro"]
            elif r["competencia"] not in self.banco:
                faltam.append(r["competencia"])
        return {"ok": True, "pode_alertar": self.liberado, "faltam": faltam}

    def passa(self, minutos, ciclos=True):
        """O tempo anda, com leitura e envio a cada 2 minutos."""
        for _ in range(int(minutos // 2)):
            self.hora += timedelta(minutes=2)
            if ciclos:
                self.robo.anterior_lido = None  # o relógio monotônico não anda no teste
                self.robo.ciclo()
                self.robo.bater()

    def alertas(self):
        return [(e["municipio"], e["orgao"].split()[0], e["competencia"]) for v in self.envios for e in v["eventos"]]


class Regras(unittest.TestCase):
    def setUp(self):
        self.m = Mundo()
        self.addCleanup(self.m.pasta.cleanup)
        self.m.enviaram = {(202610, CRUZ_P), (202610, CRUZ_C), (202611, CRUZ_C)}
        self.m.robo.ajustar("tv", True)
        self.m.passa(4)

    def item(self, competencia, k):
        return self.m.robo.mes(competencia).itens[k]

    def test_o_que_ja_estava_nao_alerta_e_vai_ao_painel(self):
        self.assertEqual(self.m.alertas(), [])
        self.assertEqual(self.m.banco["2026-11"]["municipios"], {"2304251": "P0C1", "2313708": "P0"})
        self.assertEqual(self.m.banco["2026-10"]["municipios"], {"2304251": "P1C1", "2313708": "P0"})
        self.assertEqual(self.m.banco["2026-11"]["entregas"], [])

    def test_entrega_ao_vivo_alerta_uma_vez(self):
        self.m.enviaram.add((202611, CRUZ_P))
        self.m.passa(10)
        self.assertEqual(self.m.alertas(), [("Cruz", "Prefeitura", "2026-11")])
        self.assertEqual(self.m.banco["2026-11"]["municipios"]["2304251"], "P1C1")
        self.assertEqual([e[:2] for e in self.m.banco["2026-11"]["entregas"]], [["2304251", "P"]])
        self.assertEqual(self.item(202611, CRUZ_P)["alerta"], "tv")

    def test_atrasada_do_mes_anterior_ao_vivo_alerta_com_o_mes(self):
        self.m.enviaram.add((202610, UMARI_P))
        self.m.passa(4)
        self.assertEqual(self.m.alertas(), [("Umari", "Prefeitura", "2026-10")])
        self.assertEqual(self.m.banco["2026-10"]["municipios"]["2313708"], "P1")

    def test_parada_entra_no_painel_sem_alerta(self):
        self.m.hora += timedelta(minutes=30)
        self.m.enviaram |= {(202611, CRUZ_P), (202610, UMARI_P)}
        self.m.abrir()
        self.m.passa(4)
        self.assertEqual(self.m.alertas(), [])
        self.assertEqual(self.m.banco["2026-11"]["municipios"]["2304251"], "P1C1")
        self.assertEqual(self.m.banco["2026-11"]["entregas"], [])
        self.assertEqual(self.m.banco["2026-10"]["municipios"]["2313708"], "P1")
        aviso = self.m.robo.visao()["parada"]
        self.assertEqual((aviso["de"][11:16], aviso["ate"][11:16]), ("09:04", "09:34"))
        self.assertEqual(aviso["entregas"], ["Prefeitura de Cruz", "Prefeitura de Umari"])
        self.assertEqual(len(self.m.robo.visao()["trechos"]), 2)

    def test_parada_curta_ainda_alerta(self):
        self.m.hora += timedelta(minutes=5)
        self.m.enviaram.add((202611, CRUZ_P))
        self.m.abrir()
        self.m.passa(2)
        self.assertEqual(len(self.m.alertas()), 1)

    def test_pausa_curta_nao_alerta(self):
        self.m.robo.pausar()
        self.assertEqual(self.m.envios[-1]["status"], "stopped")
        self.m.enviaram.add((202611, CRUZ_P))
        quantos = len(self.m.envios)
        self.m.robo.bater()
        self.assertEqual(len(self.m.envios), quantos, "em pausa não há sinal de vida")
        self.m.hora += timedelta(minutes=3)
        self.m.robo.pausar()
        self.m.passa(2)
        self.assertEqual(self.m.alertas(), [])
        self.assertEqual(self.item(202611, CRUZ_P)["chegou"], "parada")

    def test_virada_do_mes(self):
        self.m.hora = datetime(2026, 12, 31, 23, 58, tzinfo=FUSO)
        self.m.passa(8)
        ids = [x["id"] for x in self.m.robo.visao()["meses"]]
        self.assertEqual(ids, [202612, 202611])
        self.assertEqual(self.m.banco["2026-12"]["municipios"], {"2304251": "P0C0", "2313708": "P0"})
        self.m.enviaram |= {(202611, CRUZ_P), (202612, CRUZ_C)}
        self.m.passa(4)
        self.assertEqual(sorted(self.m.alertas()), [("Cruz", "Câmara", "2026-12"), ("Cruz", "Prefeitura", "2026-11")])

    def test_virada_com_o_robo_desligado(self):
        self.m.hora = datetime(2027, 1, 4, 7, 30, tzinfo=FUSO)
        self.m.enviaram |= {(202611, CRUZ_P), (202612, CRUZ_C)}
        self.m.abrir()
        self.m.passa(6)
        self.assertEqual(self.m.alertas(), [])
        self.assertEqual(self.m.banco["2026-12"]["municipios"]["2304251"], "P0C1")
        self.assertEqual(self.m.banco["2026-11"]["municipios"]["2304251"], "P1C1")

    def test_falha_nao_vira_sem_envio(self):
        m = Mundo()
        self.addCleanup(m.pasta.cleanup)
        m.mudos = {(202611, UMARI_P)}
        m.passa(4)
        self.assertNotIn("2026-11", m.banco)
        self.assertEqual([r[2] for r in m.robo.visao()["meses"][0]["linhas"]], [0, 0, -1])

    def test_tce_mudo_para_o_sinal(self):
        self.m.fatal = "o TCE recusou o acesso deste computador (HTTP 403)"
        self.m.passa(8)
        self.assertFalse(self.m.robo.tce_parado())
        self.m.passa(6)
        antes = len(self.m.envios)
        self.assertEqual(self.m.envios[-1]["status"], "sem_tce")
        self.m.passa(10)
        self.assertTrue(self.m.robo.visao()["tce"]["parado"])
        self.assertEqual(len(self.m.envios), antes)
        self.m.fatal = None
        self.m.enviaram.add((202611, CRUZ_P))
        self.m.passa(4)
        self.assertEqual(self.m.alertas(), [])
        self.assertEqual(self.m.banco["2026-11"]["municipios"]["2304251"], "P1C1")

    def test_painel_fora_do_ar(self):
        self.m.recusa = "rede"
        self.m.enviaram.add((202611, CRUZ_P))
        self.m.passa(4)
        self.assertEqual(self.item(202611, CRUZ_P)["alerta"], "fila")
        self.m.recusa = None
        self.m.passa(2)
        self.assertEqual(len(self.m.alertas()), 1)
        self.m.recusa = "rede"
        self.m.enviaram.add((202611, UMARI_P))
        self.m.passa(14)
        self.m.recusa = None
        self.m.passa(2)
        self.assertEqual(len(self.m.alertas()), 1, "depois de 10 minutos o alerta não sai mais")
        self.assertEqual(self.item(202611, UMARI_P)["alerta"], "painel")
        self.assertEqual(self.m.banco["2026-11"]["municipios"]["2313708"], "P1")

    def test_robo_antigo_no_comando(self):
        self.m.recusa = "MONITOR_OCUPADO"
        self.m.enviaram.add((202611, CRUZ_P))
        self.m.passa(4)
        self.assertEqual(self.m.robo.visao()["pode_alertar"], "MONITOR_OCUPADO")
        self.assertFalse(self.m.envios[-1]["alertas"])
        self.m.recusa = None
        self.m.passa(4)
        self.assertEqual(self.m.alertas(), [], "o antigo já avisou esta")
        self.assertEqual(self.m.banco["2026-11"]["municipios"]["2304251"], "P1C1")

    def test_alertas_desligados(self):
        self.m.robo.ajustar("tv", False)
        self.m.enviaram.add((202611, CRUZ_P))
        self.m.passa(4)
        self.assertEqual(self.m.alertas(), [])
        self.assertFalse(self.m.envios[-1]["alertas"])
        self.m.robo.ajustar("tv", True)
        self.m.passa(4)
        self.assertEqual(self.m.alertas(), [])

    def test_so_manda_o_registro_quando_muda(self):
        self.m.passa(6)
        self.assertTrue(all("registro" not in r for r in self.m.envios[-1]["registros"]))
        self.m.banco.clear()
        self.m.passa(4)
        self.assertEqual(set(self.m.banco), {"2026-10", "2026-11"}, "o banco pede de volta o que não tem")

    def test_entrega_desfeita_volta_sem_alerta(self):
        self.m.enviaram.add((202611, CRUZ_P))
        self.m.passa(4)
        self.m.enviaram.discard((202611, CRUZ_P))
        self.m.passa(4)
        self.assertTrue(self.m.robo.mes(202611).enviou(ENTIDADES[0]), "duas leituras vazias ainda não desfazem")
        self.m.passa(4)
        self.assertFalse(self.m.robo.mes(202611).enviou(ENTIDADES[0]))
        self.m.enviaram.add((202611, CRUZ_P))
        self.m.passa(4)
        self.assertEqual(len(self.m.alertas()), 1)

    def test_mudar_a_lista_vale_para_os_dois_meses(self):
        self.m.enviaram.add((202610, UMARI_P))  # mês anterior completo: ninguém mais a consultar
        self.m.passa(8)
        completa = list(ENTIDADES)
        self.addCleanup(lambda: ENTIDADES.__setitem__(slice(None), completa))
        del ENTIDADES[2]
        self.m.abrir()
        self.m.robo.bater()
        self.m.passa(4)
        self.assertEqual(list(self.m.banco["2026-10"]["municipios"]), ["2304251"])
        self.assertEqual(list(self.m.banco["2026-11"]["municipios"]), ["2304251"])

    def test_mesmo_alerta_tem_o_mesmo_numero(self):
        mes = self.m.robo.mes(202611)
        mes.item(ENTIDADES[0])["visto_em"] = self.m.hora.isoformat()
        self.assertEqual(mes.evento(ENTIDADES[0])["event_id"], mes.evento(ENTIDADES[0])["event_id"])
        self.assertNotEqual(mes.evento(ENTIDADES[0])["event_id"], mes.evento(ENTIDADES[1]
                            )["event_id"]) if mes.itens[CRUZ_C].get("visto_em") else None

    def test_arquivo_estragado_nao_derruba(self):
        (Path(self.m.pasta.name) / "estado_202611.json").write_text("{quebrado")
        self.m.abrir()
        self.m.passa(4)
        self.assertEqual(self.m.alertas(), [])
        self.assertEqual(self.m.banco["2026-11"]["municipios"]["2304251"], "P0C1")

    def test_ajustes_ficam_e_recusam_valor_errado(self):
        self.m.robo.ajustar("intervalo", 5)
        escritor = self.m.robo.escritor
        self.m.abrir()
        self.assertEqual((self.m.robo.ajustes["intervalo"], self.m.robo.escritor), (5, escritor))
        for nome, valor in (("intervalo", 1), ("tv", 1), ("escritor", "x")):
            with self.assertRaises(ValueError):
                self.m.robo.ajustar(nome, valor)

    def test_importar_o_teste(self):
        with tempfile.TemporaryDirectory() as pasta:
            origem, destino = Path(pasta, "a.json"), Path(pasta, "estado_202611.json")
            hora = "2026-12-29T08:%02d:00-03:00"
            origem.write_text(json.dumps({"competencia": 202611, "entidades": {
                CRUZ_P: {"vazio_em": hora % 0, "visto_em": hora % 2, "ja_estava": False},
                CRUZ_C: {"visto_em": hora % 0, "ja_estava": True}, UMARI_P: {"vazio_em": hora % 30}}}))
            self.assertTrue(nucleo.importar_teste(origem, destino))
            self.assertFalse(nucleo.importar_teste(origem, destino))
            mes = nucleo.Mes(Path(pasta), 202611, ENTIDADES)
            self.assertEqual([mes.itens[k].get("chegou") for k in (CRUZ_P, CRUZ_C, UMARI_P)], ["vivo", "inicio", None])
            self.assertEqual(mes.lido, hora % 30)


class Janela(unittest.TestCase):
    def test_so_atende_esta_janela(self):
        m = Mundo()
        self.addCleanup(m.pasta.cleanup)
        m.passa(2)
        servidor = modulo.Servidor(("127.0.0.1", 0), modulo.atendente(m.robo, "segredo"))
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        self.addCleanup(servidor.shutdown)
        porta = servidor.server_port

        def pede(caminho, cabecalhos=None, corpo=None):
            pedido = urllib.request.Request(f"http://127.0.0.1:{porta}{caminho}", corpo, cabecalhos or {})
            try:
                with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(pedido, timeout=5) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as erro:
                return erro.code, b""

        self.assertEqual(pede("/?s=segredo")[0], 200)
        self.assertEqual(pede("/")[0], 403)
        self.assertEqual(pede("/?s=segredo", {"Host": "outro.site"})[0], 403)
        self.assertEqual(pede("/pausar?s=segredo", {}, b"{}")[0], 403, "senha no endereço não basta para agir")
        self.assertEqual(pede("/ajuste", {"X-Robo": "segredo"}, b'{"nome":"escritor","valor":"x"}')[0], 400)
        self.assertEqual(pede("/ajuste", {"X-Robo": "segredo"}, b'{"nome":"aviso","valor":true}')[0], 200)
        self.assertTrue(m.robo.ajustes["aviso"])
        self.assertEqual(pede("/pausar", {"X-Robo": "segredo"}, b"{}")[0], 200)
        self.assertTrue(m.robo.pausado)
        self.assertIn("Umari;Prefeitura;11/2026;Sem envio", pede("/planilha?mes=202611&s=segredo")[1].decode("utf-8-sig"))


if __name__ == "__main__":
    unittest.main()
