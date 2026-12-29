import io
import json
import sys
import threading
import time
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sim_painel as sim


def agrupado(*entidades, ano=2026, mes=11):
    """entidades: (ibge, município, descrição, enviou, data_envio)."""
    estados = {}
    for ibge, municipio, descricao, enviou, data in entidades:
        grupo = estados.setdefault(ibge or municipio, {"ibge": ibge, "municipio": municipio, "entities": []})
        grupo["entities"].append({"descricao": descricao, "delivered": enviou, "data_envio": data})
    return {"states": list(estados.values()), "ano": ano, "mes": mes}


class Dados(unittest.TestCase):
    def test_tipo_da_entidade(self):
        for descricao, tipo in {
            "PREFEITURA MUNICIPAL DE SOBRAL": "P", "CÂMARA MUNICIPAL DE SOBRAL": "C", "Município de Aiuaba": "P",
            "INSTITUTO DE PREVIDENCIA DO MUNICIPIO DE ACARAPE": "I", "FUNDO DE PREVIDÊNCIA DA PREFEITURA DE X": "I",
            "IPMC": "I", "FUNDO DE PREV. MUN. DE MILAGRES-PREVIMIL": "I", "INST. DOS SERV. PUBLICOS MUNICIPAIS": "I",
            "CONSORCIO PUBLICO DE SAUDE": "O", "": "O",
        }.items():
            self.assertEqual(sim.tipo_entidade(descricao), tipo, descricao)

    def test_codigo_do_municipio(self):
        self.assertEqual(sim.codigo_municipio("2309508"), "2309508")
        self.assertEqual(sim.codigo_municipio("230950"), "2309508")
        self.assertEqual(sim.codigo_municipio("", "ORÓS"), "2309508")
        self.assertEqual(sim.codigo_municipio("", "Itapagé"), sim.codigo_municipio("", "Itapajé"))
        self.assertTrue(sim.codigo_municipio("", "Deputado Irapuan Pinheiro"))
        self.assertEqual(sim.codigo_municipio("3550308", "São Paulo"), "")

    def test_retrato(self):
        # A API às vezes traz o nome errado: vale o código do IBGE.
        r = sim.retrato(agrupado(
            ("2309508", "121", "CAMARA MUNICIPAL DE OROS", False, ""),
            ("2309508", "121", "PREFEITURA MUNICIPAL DE 121", True, "2026-12-23T16:23:00-03:00"),
            ("", "Lugar Desconhecido", "PREFEITURA MUNICIPAL", True, ""),
        ), lido=10)
        self.assertEqual(r["municipios"], {"2309508": "P1C0", "?1": "P1"})
        self.assertEqual(r["nomes"], {"?1": "Lugar Desconhecido"})
        self.assertEqual([e[:2] + e[3:] for e in r["entregas"]], [["2309508", "P", 1]])
        with self.assertRaises(ValueError):
            sim.retrato({"states": [], "ano": None, "mes": None})

    def test_datas(self):
        self.assertEqual(sim.momento("2026-12-23T16:23:00-03:00"), sim.momento("23/12/2026 16:23"))
        self.assertFalse(sim.momento("2026-12-23")[1])
        self.assertIsNone(sim.momento("em breve"))

    def test_entrega_que_aparece_entre_leituras_ganha_hora(self):
        def leitura(enviou, lido, mes=11):
            return sim.retrato(agrupado(("2309508", "Orós", "PREFEITURA MUNICIPAL DE OROS", enviou, ""), mes=mes), lido)
        nova = sim.com_novidades(leitura(False, 100), leitura(True, 160))
        self.assertEqual(nova["entregas"], [["2309508", "P", 160, 1]])
        self.assertEqual(sim.com_novidades(nova, leitura(False, 220))["entregas"], [])
        self.assertEqual(sim.com_novidades(leitura(False, 100, mes=10), leitura(True, 160))["entregas"], [])

    def test_lista_base_vale_so_na_competencia(self):
        original = sim.LISTA_BASE
        with TemporaryDirectory() as pasta:
            sim.LISTA_BASE = Path(pasta) / "base.json"
            try:
                self.assertIsNone(sim.lista_base(2026, 11))
                sim.LISTA_BASE.write_text(json.dumps({"ano": 2026, "mes": 11, "municipios": {}}), encoding="utf-8")
                self.assertTrue(sim.lista_base(2026, 11))
                self.assertIsNone(sim.lista_base(2026, 12))
            finally:
                sim.LISTA_BASE = original


def planilha(*linhas):
    """Um .xlsx mínimo, com nomes de exemplo."""
    letras = "ABC"
    corpo = "".join(f'<row r="{n}">' + "".join(
        f'<c r="{letras[i]}{n}" t="inlineStr"><is><t>{valor}</t></is></c>' if isinstance(valor, str) else f'<c r="{letras[i]}{n}"><v>{valor}</v></c>'
        for i, valor in enumerate(linha) if valor is not None) + "</row>" for n, linha in enumerate(linhas, 1))
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w") as pacote:
        pacote.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{corpo}</sheetData></worksheet>')
    return saida.getvalue()


class Contabilidade(unittest.TestCase):
    def test_le_a_coluna_cont(self):
        lidas = sim.contabilidade_da_planilha(planilha(
            ("ENTIDADES/MUNICIPIOS", "PERFIL", "CONT"),
            ("PREFEITURAS",),
            ("PREFEITURA MUNICIPAL DE ORÓS", 1, 1),
            ("PREFEITURA MUNICIPAL DE CEDRO", 1),
            ("PREFEITURA MUNICIPAL DE CEDRO - PERNAMBUCO", 1, 1),
            ("CÂMARA MUNICIPAL DE CEDRO DO PE", 1, 1),
            ("CÂMARA MUNICIPAL DE ORÓS", 1),
            ("ESCRITORIO EXEMPLO - CM ORÓS", 1, 1),
            ("CONSÓRCIO PÚBLICO DE ORÓS", 1, 1),
            ("TOTAL PREFEITURA", 9, 9),
        ))
        cedro = sim.codigo_municipio(nome="Cedro")
        self.assertEqual(lidas, {("2309508", "P"): True, (cedro, "P"): False, ("2309508", "C"): True})

    def test_recusa_o_que_nao_serve(self):
        for arquivo in (b"texto", planilha(("ENTIDADES", "PERFIL"), ("PREFEITURA MUNICIPAL DE ORÓS", 1)), planilha(("ENTIDADES", "PERFIL", "CONT"), ("PREFEITURA MUNICIPAL DE ORÓS", 1))):
            with self.assertRaises(ValueError):
                sim.contabilidade_da_planilha(arquivo)

    def test_grupo_guardado(self):
        entidades = {("2309508", "C"), ("2309508", "P"), ("2300101", "I")}
        grupo = sim.grupo_compacto(entidades)
        self.assertEqual(grupo, ["2300101I", "2309508PC"])
        self.assertEqual(sim.abrir_grupo(grupo), entidades)
        self.assertEqual(sim.normalizar_grupo(grupo + ["<b>", 3, "2309508X"]), grupo)
        self.assertEqual(sim.normalizar_grupo(None), [])


class Leitura(unittest.TestCase):
    def test_varias_telas_dividem_uma_leitura(self):
        chamadas, solta = [], threading.Event()

        def buscar():
            chamadas.append(1)
            solta.wait(2)
            return sim.retrato(agrupado(("2309508", "Orós", "PREFEITURA", True, "")))

        leitor = sim.LeitorSim()
        self.assertEqual([leitor.ler("a", buscar) for _ in range(20)], [(None, "")] * 20)
        solta.set()
        retrato, erro = leitor.ler("a", buscar, espera=2)
        self.assertEqual((retrato["municipios"], erro, len(chamadas)), ({"2309508": "P1"}, "", 1))
        leitor.ler("a", buscar)
        self.assertEqual(len(chamadas), 1)

    def test_falha_mantem_a_ultima_leitura_e_espera_mais(self):
        respostas = [sim.retrato(agrupado(("2309508", "Orós", "PREFEITURA", True, ""))), RuntimeError("API SIM HTTP 500"), RuntimeError("API SIM HTTP 500")]

        def buscar():
            resposta = respostas.pop(0)
            if isinstance(resposta, Exception):
                raise resposta
            return resposta

        leitor = sim.LeitorSim(intervalo=.02)
        leitor.ler("a", buscar, espera=1)
        while respostas:
            leitor.ler("a", buscar)
            time.sleep(.01)
        time.sleep(.01)
        retrato, erro = leitor.ler("a", lambda: None)
        self.assertTrue(retrato)
        self.assertEqual(erro, "API SIM HTTP 500")
        self.assertGreaterEqual(leitor._leituras["a"]["falhas"], 2)


if __name__ == "__main__":
    unittest.main()
