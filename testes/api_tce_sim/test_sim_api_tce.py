"""Testes sem rede. Uso: python test_sim_api_tce.py <pasta do programa>"""
import contextlib, io, json, sys, tempfile, threading, unittest
from argparse import Namespace
from datetime import date
from pathlib import Path
from unittest import mock
sys.path.insert(0, sys.argv.pop(1))
import sim_api_tce as s

P = dict(codigo="022", ibge="1", municipio="Banabuiú", tipo="Prefeitura", unidades=[5, 6, 7])
C = dict(codigo="022", ibge="1", municipio="Banabuiú", tipo="Câmara", unidades=[99])

class Falso:
    dados, quedas, erro = set(), 0, None
    def __init__(self): self.conexao = None
    def conectar(self):
        if Falso.quedas: Falso.quedas -= 1; raise ConnectionResetError("reset")
        self.conexao = 1
    def fechar(self): self.conexao = None
    def tem_dados(self, codigo, unidade, comp):
        if Falso.erro: raise Falso.erro
        return (codigo, unidade, comp) in Falso.dados

class Resposta:
    def __init__(self, status, corpo): self.status, self.corpo = status, corpo
    def read(self): return self.corpo

class Testes(unittest.TestCase):
    def setUp(self):
        Falso.dados, Falso.quedas, Falso.erro = set(), 0, None
        p = mock.patch.object(s.time, "sleep", lambda t: None); p.start(); self.addCleanup(p.stop)
    def v(self, ents=(P, C), rodada=0): return s.varrer(list(ents), 202611, rodada, 5, Falso)

    def test_competencia(self):
        self.assertEqual(s.competencia_padrao(date(2026, 12, 28)), 202611)
        self.assertEqual(s.competencia_padrao(date(2027, 1, 1)), 202612)
    def test_so_um_orgao_nao_vale(self):
        Falso.dados = {("022", 5, 202611)}
        for r in range(3): self.assertFalse(self.v(rodada=r)[0]["022-Prefeitura"][0])
        Falso.dados |= {("022", 6, 202611), ("022", 7, 202611)}
        for r in range(3): self.assertTrue(self.v(rodada=r)[0]["022-Prefeitura"][0])
    def test_quedas_nao_perdem_entidade(self):
        Falso.quedas = 6
        r, n, f = self.v()
        self.assertEqual((len(r), n["conexoes_com_falha"], n["sem_resposta"], f), (2, 6, 0, None))
    def test_falha_nao_vira_pendente(self):
        Falso.erro = TimeoutError("t")
        r, n, f = self.v(); self.assertEqual((r, n["sem_resposta"], f), ({}, 2, None))
    def test_recusado_para(self):
        Falso.erro = s.Recusado("HTTP 403")
        self.assertIn("403", self.v()[2])
    def test_estado(self):
        e = {"entidades": {}}
        t = lambda tem, h: {s.chave(C): (tem, f"2026-12-28T10:0{h}:00-03:00")}
        self.assertEqual(s.aplicar(e, [C], t(False, 1)), ([], 0))
        self.assertEqual(s.aplicar(e, [C], {}), ([], 0))
        self.assertEqual(s.aplicar(e, [C], t(True, 3)), ([C], 0))
        self.assertEqual(s.aplicar(e, [C], t(True, 4)), ([], 0))
        s.aplicar(e, [C], t(False, 5)); s.aplicar(e, [C], t(True, 6))
        linha = s.planilha(e, [C])[1]
        self.assertEqual(linha[2:5], ["Entregue", "28/12/2026 10:03:00", "28/12/2026 10:01:00"])
        self.assertIn("1 vez", linha[5])
        self.assertEqual(s.aplicar({"entidades": {}}, [C], t(True, 1)), ([], 1))
    def test_resposta_de_outra_entidade_e_recusada(self):
        c = s.Cliente(None)
        def com(status, corpo):
            c.conexao = mock.Mock(); c.conexao.getresponse.return_value = Resposta(status, corpo)
            return c.tem_dados("022", 99, 202611)
        l = dict(codigo_municipio="022", codigo_unidade_gestora=99, data_referencia_doc=202611)
        j = lambda *x: json.dumps({"elements": list(x)}).encode()
        self.assertTrue(com(200, j(l))); self.assertFalse(com(200, j()))
        for ruim in (dict(l, codigo_unidade_gestora=5), dict(l, codigo_municipio="023"), dict(l, data_referencia_doc=202610)):
            self.assertRaises(ValueError, com, 200, j(ruim))
        self.assertRaises(ValueError, com, 200, b"<html>"); self.assertRaises(ValueError, com, 500, b"")
        self.assertRaises(KeyError, com, 200, b"{}"); self.assertRaises(s.Recusado, com, 403, b"")
    def test_reinicio_planilha_aberta_e_estado_estragado(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()) as tela:
            d = Path(d); a = Namespace(competencia=202611, intervalo=120, saida=d, uma_vez=True)
            real = s.varrer
            with mock.patch.object(s, "varrer", lambda e, c, r: real(e, c, r, 20, Falso)):
                self.assertEqual(s.rodar(a), 0)
                Falso.dados = {("004", 99, 202611)}
                abrir = s.gravar
                def travado(dest, *x):
                    if dest.suffix == ".csv": raise PermissionError
                    abrir(dest, *x)
                with mock.patch.object(s, "gravar", travado): self.assertEqual(s.rodar(a), 0)
                self.assertIn("NOVA NA API: Câmara de Acaraú", tela.getvalue())
                self.assertEqual(s.rodar(a), 0)
                self.assertEqual(tela.getvalue().count("NOVA NA API"), 1)
                self.assertEqual((d / "entregas_202611.csv").read_text("utf-8-sig").count(";Entregue;"), 1)
                self.assertEqual(len((d / "varreduras.csv").read_text("utf-8-sig").splitlines()), 4)
                (d / "estado_202611.json").write_text("{quebrado")
                self.assertEqual(s.rodar(a), 0); self.assertEqual(len(list(d.glob("*estragado*"))), 1)
unittest.main(verbosity=1)
