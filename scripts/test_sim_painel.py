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

    def test_lista_base_e_a_virada_do_mes(self):
        original = sim.LISTA_BASE
        with TemporaryDirectory() as pasta:
            sim.LISTA_BASE = Path(pasta) / "base.json"
            try:
                self.assertIsNone(sim.lista_base(2026, 11))
                outubro = {"ano": 2026, "mes": 10, "lido": 5, "municipios": {"2309508": "P1C1"}, "entregas": [], "nomes": {}}
                novembro = {"ano": 2026, "mes": 11, "lido": 9, "municipios": {"2309508": "P1C0"}, "entregas": [["2309508", "P", 8, 1]], "nomes": {}}
                sim.LISTA_BASE.write_text(json.dumps({**novembro, "anterior": outubro}), encoding="utf-8")
                self.assertEqual(sim.lista_base(2026, 11), novembro)
                self.assertEqual(sim.lista_base(2026, 10), outubro)
                self.assertIsNone(sim.lista_base(2026, 9))
                # Sem lista nova, as mesmas entidades recomeçam do zero, na virada do mês.
                dezembro = sim.lista_base(2026, 12)
                self.assertEqual((dezembro["municipios"], dezembro["entregas"], dezembro["zerada"]), ({"2309508": "P0C0"}, [], True))
                self.assertEqual(dezembro["lido"], sim.momento("2027-01-01T00:00:00-03:00")[0])
                self.assertEqual(sim.lista_base(2027, 1)["lido"], sim.momento("2027-02-01T00:00:00-03:00")[0])
                self.assertEqual([sim.competencia_anterior(2027, 1), sim.competencia_anterior(2026, 12)], [(2026, 12), (2026, 11)])
            finally:
                sim.LISTA_BASE = original


def planilha(*linhas):
    """Um .xlsx mínimo, com nomes de exemplo."""
    letras = "ABCDE"
    corpo = "".join(f'<row r="{n}">' + "".join(
        f'<c r="{letras[i]}{n}" t="inlineStr"><is><t>{valor}</t></is></c>' if isinstance(valor, str) else f'<c r="{letras[i]}{n}"><v>{valor}</v></c>'
        for i, valor in enumerate(linha) if valor is not None) + "</row>" for n, linha in enumerate(linhas, 1))
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w") as pacote:
        pacote.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{corpo}</sheetData></worksheet>')
    return saida.getvalue()


class QuemUsaCadaSistema(unittest.TestCase):
    def test_le_as_colunas(self):
        lidas = sim.sistemas_da_planilha(planilha(
            ("ENTIDADES/MUNICIPIOS", "PERFIL", "CONT", "VEI", "LICI"),
            ("PREFEITURAS",),
            ("PREFEITURA MUNICIPAL DE ORÓS", 1, 1),
            ("PREFEITURA MUNICIPAL DE CEDRO", 1, 0, 1, 1),
            ("PREFEITURA MUNICIPAL DE CEDRO - PERNAMBUCO", 1, 1),
            ("CÂMARA MUNICIPAL DE CEDRO DO PE", 1, 1),
            ("CÂMARA MUNICIPAL DE ORÓS", 1),
            ("ESCRITORIO EXEMPLO - CM ORÓS", 1, 1),
            ("PREFEITURA MUNICIPAL DE IRAPUAN PINHEIRO", 1, 1),
            ("CONSÓRCIO PÚBLICO DE ORÓS", 1, 1),
            ("TOTAL PREFEITURA", 9, 9),
        ))
        cedro, irapuan = sim.codigo_municipio(nome="Cedro"), sim.codigo_municipio(nome="Dep. Irapuan Pinheiro")
        self.assertEqual(lidas, {
            "contabilidade": {("2309508", "P"): True, (cedro, "P"): False, ("2309508", "C"): True, (irapuan, "P"): True},
            "veiculos": {("2309508", "P"): False, (cedro, "P"): True, ("2309508", "C"): False, (irapuan, "P"): False},
        })
        self.assertEqual(sim.sistemas_da_tela({"veiculos": ["2309508P"], "folha": [], "contabilidade": ["2309508C"]}),
                         [{"id": "contabilidade", "nome": "Contabilidade", "entidades": ["2309508C"]}, {"id": "veiculos", "nome": "Veículos", "entidades": ["2309508P"]}])

    def test_recusa_o_que_nao_serve(self):
        for arquivo in (b"texto", planilha(("ENTIDADES", "PERFIL"), ("PREFEITURA MUNICIPAL DE ORÓS", 1)), planilha(("ENTIDADES", "PERFIL", "CONT"), ("PREFEITURA MUNICIPAL DE ORÓS", 1))):
            with self.assertRaises(ValueError):
                sim.sistemas_da_planilha(arquivo)

    def test_grupo_guardado(self):
        entidades = {("2309508", "C"), ("2309508", "P"), ("2300101", "I")}
        grupo = sim.grupo_compacto(entidades)
        self.assertEqual(grupo, ["2300101I", "2309508PC"])
        self.assertEqual(sim.abrir_grupo(grupo), entidades)
        self.assertEqual(sim.normalizar_grupo(grupo + ["<b>", 3, "2309508X"]), grupo)
        self.assertEqual(sim.normalizar_grupo(None), [])


class RegistrosDoRobo(unittest.TestCase):
    def linha(self, situacao="P1C0", entregas=(), mudou="1", lido="2026-12-29T10:44:38+00:00", competencia="2026-11"):
        ano, mes = map(int, competencia.split("-"))
        return {"competencia": competencia, "lido": lido, "atualizado_em": mudou,
                "registro": {"ano": ano, "mes": mes, "lido": 5, "municipios": {"2309508": situacao}, "entregas": list(entregas)}}

    def ler(self, linhas, guardados):
        pedidos = []

        def pedir(filtros):
            pedidos.append(filtros["select"])
            return [{campo: linha[campo] for campo in filtros["select"].split(",")} for linha in linhas if linha["competencia"] in filtros["competencia"]]

        return sim.registros_do_robo(pedir, ((2026, 11), (2026, 10)), guardados), pedidos

    def test_baixa_o_registro_so_quando_muda(self):
        guardados = {}
        lidos, pedidos = self.ler([self.linha()], guardados)
        self.assertEqual((lidos[2026, 11]["municipios"], lidos[2026, 11]["lido"], len(pedidos)), ({"2309508": "P1C0"}, 1798541078, 2))
        lidos, pedidos = self.ler([self.linha(lido="2026-12-29T10:45:38+00:00")], guardados)
        self.assertEqual((lidos[2026, 11]["lido"], len(pedidos)), (1798541138, 1))
        lidos, pedidos = self.ler([self.linha("P1C1", mudou="2")], guardados)
        self.assertEqual((lidos[2026, 11]["municipios"], len(pedidos)), ({"2309508": "P1C1"}, 2))
        self.assertEqual(self.ler([], {}), ({}, ["competencia,lido,atualizado_em"]))

    def test_registro_fora_do_formato_nao_chega_a_tv(self):
        for ruim in (self.linha("P2"), {**self.linha(), "registro": {"ano": 2026, "mes": 10, "municipios": {"2309508": "P1"}}}, {**self.linha(), "registro": {"ano": 2026, "mes": 11}}):
            with self.assertRaises(ValueError):
                self.ler([ruim], {})

    def test_junta_as_horas_da_lista_conferida(self):
        base = {"ano": 2026, "mes": 11, "lido": 100, "municipios": {"2309508": "P1C1"}, "entregas": [["2309508", "P", 80, 1], ["2309508", "C", 70, 1]], "nomes": {}}
        registro = {**base, "lido": 200, "municipios": {"2309508": "P1C0"}, "entregas": []}
        self.assertEqual(sim.mais_completo(registro, base)["entregas"], [["2309508", "P", 80, 1]])
        self.assertEqual(sim.mais_completo({**registro, "entregas": [["2309508", "P", 90, 1]]}, base)["entregas"], [["2309508", "P", 90, 1]])
        self.assertIs(sim.mais_completo({**registro, "lido": 50}, base), base)
        self.assertIs(sim.mais_completo(None, base), base)
        self.assertIs(sim.mais_completo(registro, {**base, "zerada": True, "lido": 900}), registro)

    def test_entrega_vista_depois_de_uma_parada_fica_sem_hora(self):
        leitor = sim.LeitorSim(intervalo=.01)
        for situacao in ("P0", "P1"):
            leitor.ler("robo", lambda: {(2026, 11): {"ano": 2026, "mes": 11, "lido": 9, "municipios": {"2309508": situacao}, "entregas": []}}, espera=1, juntar=lambda _, novos: novos)
            time.sleep(.05)
        self.assertEqual(leitor.ler("robo", lambda: None, juntar=lambda _, novos: novos)[0][2026, 11], {"ano": 2026, "mes": 11, "lido": 9, "municipios": {"2309508": "P1"}, "entregas": []})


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
