"""Abre o main.py de verdade, do login à tela da TV, com um Supabase de mentira. Nada sai para a rede."""
import base64
import io
import json
import os
import re
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError
from urllib.parse import urlparse

from streamlit.testing.v1 import AppTest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

FONTE = (RAIZ / "main.py").read_text(encoding="utf-8")
USUARIO = "00000001-1111-4111-8111-111111111111"
COLEGA = {
    "id": "00000002-1111-4111-8111-111111111111", "email": "colega@empresa.com.br", "user_metadata": {"name": "Colega Exemplo"},
    "app_metadata": {"monitor_ss_managed": True, "monitor_ss_active": True, "monitor_ss_profile": "suporte"},
}
PAINEIS = [
    {"id": "p1", "nome": "Atendimento", "link": "internal:g4flex", "tempo": 45, "ativo": True, "tipo": "g4flex"},
    {"id": "p2", "nome": "Portais", "link": "internal:portais", "tempo": 45, "ativo": True, "tipo": "portais"},
]


class Supabase:
    """Responde o mínimo que o painel pede e guarda o que foi pedido e gravado."""

    def __init__(self, **gerais):
        self.linha = {"revision": "r1", "settings": {
            "default_profile_id": "tv", "profiles": {"tv": {"id": "tv", "nome": "Suporte TV", "paineis": PAINEIS}}, **gerais,
        }}
        self.administra = True
        self.tipo = "suporte"
        self.auditoria_no_ar = True
        self.senhas = []
        self.tipos = []
        self.pedidos = []
        self.comunicados = []

    def __call__(self, pedido, *_, **__):
        url = urlparse(pedido.full_url)
        if not url.hostname.endswith(".supabase.co"):
            raise URLError("sem rede no teste")
        self.pedidos.append(f"{pedido.get_method()} {url.path}")
        conta = {
            "id": USUARIO, "email": "nome@empresa.com.br", "user_metadata": {"full_name": "Pessoa de Teste"},
            "app_metadata": {"monitor_ss_managed": True, "monitor_ss_active": True,
                             "monitor_ss_profile": "gestao" if self.administra else self.tipo},
        }
        if url.path == "/auth/v1/token":
            resposta = {"access_token": "token-de-teste", "refresh_token": "renova-de-teste", "expires_in": 3600, "user": conta}
        elif url.path == "/auth/v1/user":
            resposta = conta
        elif url.path == "/auth/v1/admin/users":
            resposta = {"users": [COLEGA]}
        elif url.path == f"/auth/v1/admin/users/{COLEGA['id']}":
            mudanca = json.loads(pedido.data)
            if "password" in mudanca:
                self.senhas.append(mudanca["password"])
            else:
                self.tipos.append(mudanca["app_metadata"]["monitor_ss_profile"])
            resposta = COLEGA
        elif url.path == "/rest/v1/monitor_user_audit" and pedido.get_method() == "POST" and not self.auditoria_no_ar:
            raise URLError("auditoria fora do ar")
        elif url.path == "/rest/v1/sim_comunicados_admins":
            resposta = [{"user_id": USUARIO}] if self.administra else []
        elif url.path == "/rest/v1/sim_comunicados" and pedido.get_method() == "POST":
            self.comunicados.append(json.loads(pedido.data))
            resposta = self.comunicados[-1:]
        elif url.path == "/rest/v1/monitor_profiles":
            if pedido.get_method() == "PATCH":
                self.linha = {**self.linha, **json.loads(pedido.data)}
            resposta = [self.linha]
        elif url.path == "/rest/v1/rpc/monitor_profiles_for_account":
            resposta = self.linha["settings"]
        else:
            resposta = []
        return io.BytesIO(json.dumps(resposta).encode())


class AppTestCase(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.chdir, os.getcwd())
        self.disco_vazio()

    def disco_vazio(self):
        """O painel grava a cópia da configuração na pasta em que é aberto."""
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        os.chdir(pasta.name)

    def entrar(self, servidor):
        rede = patch("urllib.request.urlopen", servidor)
        rede.start()
        self.addCleanup(rede.stop)
        app = AppTest.from_file(str(RAIZ / "main.py"), default_timeout=60).run()
        self.sem_erro(app)
        app.text_input(key="_monitor_login_email").set_value("nome@empresa.com.br")
        app.text_input(key="monitor_login_password").set_value("senha-de-teste")
        next(botao for botao in app.button if botao.label == "Entrar").click().run()
        self.sem_erro(app)
        return app

    def sem_erro(self, app):
        self.assertFalse(app.exception, app.exception)
        self.assertFalse(app.error, app.error)

    def tela_da_tv(self, app):
        app.query_params["iniciado"] = "true"
        app.run()
        self.sem_erro(app)
        pagina = max((quadro.proto.srcdoc for quadro in app.get("iframe")), key=len)
        dados = re.search(r"PAYLOAD_B64 = '([^']+)'", pagina).group(1)
        return pagina, json.loads(base64.b64decode(dados))


class MainAppTest(AppTestCase):
    def test_tv_page_is_light_and_leaves_the_portals_out(self):
        pagina, dados = self.tela_da_tv(self.entrar(Supabase()))
        self.assertEqual([painel["tipo"] for painel in dados["panels"]], ["g4flex"])
        self.assertEqual(dados["portais"], {})
        self.assertFalse("ssPortalAlerts353.start(" in pagina, "o alerta dos portais continua ligado")
        marcadores = set(re.findall(r'"(__[A-Z0-9_]+__)"', FONTE))
        self.assertEqual([marcador for marcador in marcadores if marcador in pagina], [], "marcador sem substituir")
        self.assertLess(len(pagina), 2_000_000)

    def test_opens_when_the_server_keeps_an_old_module_in_memory(self):
        import config_settings
        del config_settings.SHARED_SETTINGS  # como na nuvem: main.py novo, módulo da versão anterior já carregado
        config_settings._data_arquivo = 0
        self.entrar(Supabase())
        self.assertIn("sim_alerts", config_settings.SHARED_SETTINGS)

    def test_publishing_does_not_reload_the_screens_for_every_file(self):
        self.entrar(Supabase())
        pastas = {pasta.name for pasta in RAIZ.iterdir() if pasta.is_dir()}
        soltas = [nome for nome, modulo in list(sys.modules.items())
                  if nome.split(".")[0] in pastas and not getattr(modulo, "__file__", None)]
        self.assertEqual(soltas, [], "pasta importada sem __init__.py: o Streamlit vigia todos os arquivos dela")

    def test_shared_settings_survive_a_wiped_server(self):
        servidor = Supabase()
        antes = {
            **servidor.linha["settings"], "version": 16,
            "ticker": {"enabled": True, "agenda": [{"titulo": "Visita técnica", "data": "2026-12-28"}]},
            "sim_alerts": {"enabled": True, "audio_volume": 35},
        }
        Path("monitoramento_config.json").write_text(json.dumps(antes), encoding="utf-8")
        self.entrar(servidor)
        gravado = servidor.linha["settings"]
        self.assertEqual(gravado["ticker"]["agenda"][0]["titulo"], "Visita técnica")
        self.assertEqual(gravado["sim_alerts"]["audio_volume"], 35)
        self.assertEqual(gravado["portais"], {"enabled": False})

        revisao = servidor.linha["revision"]
        self.disco_vazio()
        app = self.entrar(servidor)
        self.assertEqual(app.session_state["config_v23"]["ticker"]["agenda"][0]["titulo"], "Visita técnica")
        self.assertEqual(servidor.linha["revision"], revisao, "abrir o painel não pode gravar de novo")

    def test_viewer_account_gets_the_shared_settings_too(self):
        servidor = Supabase(sim_alerts={"enabled": True, "audio_volume": 35}, portais={"enabled": False})
        servidor.administra = False
        _, dados = self.tela_da_tv(self.entrar(servidor))
        self.assertEqual(dados["simAlerts"]["audio_volume"], 35)
        self.assertNotIn("PATCH /rest/v1/monitor_profiles", servidor.pedidos)

    def test_sim_account_only_opens_the_sim_screen(self):
        sim = {"id": "p3", "nome": "Monitoramento SIM", "link": "https://exemplo.com.br/sim-submissions", "tempo": 50, "ativo": False, "tipo": "sim"}
        so_atendimento = {"tv": {"id": "tv", "nome": "Suporte TV", "paineis": PAINEIS}}
        com_sim = {**so_atendimento, "outro": {"id": "outro", "nome": "Outro", "paineis": [*PAINEIS, sim]}}
        for perfis in (com_sim, so_atendimento, {}):  # com o painel cadastrado, sem ele e sem nenhum perfil liberado
            with self.subTest(perfis=list(perfis)):
                servidor = Supabase(sim_alerts={"enabled": True, "audio_volume": 35}, portais={"enabled": True})
                servidor.linha["settings"]["profiles"] = perfis
                servidor.administra, servidor.tipo = False, "sim"
                app = self.entrar(servidor)
                app.query_params["perfil"] = "tv"
                app.query_params["sec"] = "access"
                app.session_state["_ss_mapa_sistemas_aberto"] = True
                _, dados = self.tela_da_tv(app)
                self.assertEqual([painel["tipo"] for painel in dados["panels"]], ["sim"])
                self.assertEqual(dados["simAlerts"]["audio_volume"], 35)
                self.assertFalse([b for b in app.button if b.label == "Mapa de Sistemas"])
                self.assertNotIn("PATCH /rest/v1/monitor_profiles", servidor.pedidos)

    def test_sim_type_is_offered_and_saved_for_a_new_user(self):
        servidor = Supabase()
        app = self.entrar(servidor)
        app.secrets["SUPABASE_SECRET_KEY"] = "sb_secret_ficticia"
        app.query_params["sec"] = "access"
        app.run()
        app.button(key=f"ss_users_manage_{COLEGA['id']}").click().run()
        app.selectbox(key=f"ss_users_role_{COLEGA['id']}").set_value("sim").run()
        app.button(key=f"ss_users_save_role_{COLEGA['id']}").click().run()
        self.sem_erro(app)
        self.assertEqual(servidor.tipos, ["sim"])

    def test_portals_switch_starts_off_and_is_saved_for_everyone(self):
        servidor = Supabase()
        app = self.entrar(servidor)
        app.query_params["sec"] = "portais"
        app.run()
        self.sem_erro(app)
        chave = app.toggle(key="portais_enabled_v359")
        self.assertFalse(chave.value)
        chave.set_value(True).run()
        self.sem_erro(app)
        self.assertEqual(servidor.linha["settings"]["portais"], {"enabled": True})

    def redefinir_senha(self, servidor):
        app = self.entrar(servidor)
        app.secrets["SUPABASE_SECRET_KEY"] = "sb_secret_ficticia"
        app.query_params["sec"] = "access"
        app.run()
        self.sem_erro(app)
        app.button(key=f"ss_users_manage_{COLEGA['id']}").click().run()
        app.checkbox(key=f"ss_users_password_confirm_{COLEGA['id']}").check().run()
        app.button(key=f"ss_users_pwreset_{COLEGA['id']}").click().run()
        self.assertFalse(app.exception, app.exception)
        mostradas = [bloco.value for bloco in app.code]
        avisos = [aviso.value for aviso in app.error]
        app.button(key="ss_users_hide_pw_v351").click().run()
        self.sem_erro(app)
        return app, mostradas, avisos

    def test_provisional_password_opens_in_front_and_is_forgotten(self):
        servidor = Supabase()
        app, mostradas, avisos = self.redefinir_senha(servidor)
        self.assertEqual(len(servidor.senhas), 1)
        self.assertEqual((mostradas, avisos), (servidor.senhas, []))
        self.assertEqual(list(app.code), [], "a senha continua na tela depois de fechar")
        self.assertNotIn("_monitor_created_credentials_v336", app.session_state)
        self.assertFalse(app.checkbox(key=f"ss_users_password_confirm_{COLEGA['id']}").value)

    def test_provisional_password_shows_even_when_the_audit_fails(self):
        servidor = Supabase()
        servidor.auditoria_no_ar = False
        _, mostradas, avisos = self.redefinir_senha(servidor)
        self.assertEqual(mostradas, servidor.senhas)
        self.assertTrue(any("histórico de auditoria" in aviso for aviso in avisos), avisos)

    def test_every_image_the_app_asks_for_exists(self):
        embutidas = set(re.findall(r'_imagem_data_uri\("([^"]+)"\)', FONTE))
        servidas = set(re.findall(r"app/static/([\w.-]+)", FONTE + (RAIZ / "config_workspace.py").read_text(encoding="utf-8")))
        self.assertTrue(embutidas and servidas)
        for nome in embutidas:
            self.assertEqual((RAIZ / "scripts/assets" / nome).read_bytes()[8:12], b"WEBP", nome)
        for nome in servidas:
            self.assertTrue((RAIZ / "static" / nome).is_file(), nome)

    def comunicado(self, app, botao, **campos):
        for nome, valor in campos.items():
            campo = next(c for c in [*app.text_input, *app.text_area, *app.date_input] if c.key == f"com_{nome}")
            campo.set_value(valor)
        next(b for b in app.button if b.label == botao).click().run()
        self.assertFalse(app.exception, app.exception)
        return [erro.value for erro in app.error]

    def test_event_and_notice_keep_everything_in_the_message(self):
        servidor = Supabase()
        app = self.entrar(servidor)
        app.button(key="cfg_link_comunicados").click().run()
        self.sem_erro(app)
        enviar = "Enviar agora para todos os monitores"
        self.assertEqual(len(self.comunicado(app, enviar)), 1)  # vazio não sai
        self.assertEqual(len(self.comunicado(app, enviar, titulo="Melhorias no Fluxus")), 1)  # evento sem data não sai
        self.assertEqual(servidor.comunicados, [])

        dia = date(date.today().year + 1, 11, 5)
        campos = {"titulo": "Melhorias no Fluxus", "data": dia, "horario": "17h", "local": "Google Meet", "corpo": "Com o **Jorge**.", "saudacao": "Boa tarde!"}
        self.assertEqual(self.comunicado(app, "Pré-visualizar", **campos), [])
        self.assertEqual(servidor.comunicados, [], "a prévia não pode enviar")
        self.assertTrue(any("Google Meet" in quadro.proto.srcdoc for quadro in app.get("iframe")))
        self.assertEqual(self.comunicado(app, enviar, **campos), [])
        self.assertEqual(servidor.comunicados[0]["titulo"], "Melhorias no Fluxus")
        semana = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo")[dia.weekday()]
        self.assertEqual(servidor.comunicados[0]["mensagem"], (
            f"**Evento** · Boa tarde!\n**Data:** {semana}, 5 de novembro de {dia.year}\n**Horário:** 17h\n**Local:** Google Meet\n\n"
            "Com o **Jorge**.\n\n**Contamos com a participação de todos!**"))

        app.radio(key="com_tipo").set_value("Recado").run()
        self.assertEqual(self.comunicado(app, enviar, titulo="Aviso", corpo="Texto do aviso.", saudacao="", fechamento=""), [])
        self.assertEqual(servidor.comunicados[1]["mensagem"], "**Recado**\n\nTexto do aviso.")


if __name__ == "__main__":
    unittest.main()
