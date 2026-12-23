import sys
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config_workspace import _duration, _overview_status


def tela():
    """Central mínima: dois painéis ligados, um desligado e um gravador que responde pela sessão."""
    import streamlit as st

    from config_workspace import render_workspace

    paineis = [
        {"nome": "Atendimento", "tempo": 45, "ativo": True},
        {"nome": "SIM <b>", "tempo": 50, "ativo": True},
        {"nome": "Portais", "tempo": 30, "ativo": False},
    ]
    config = {
        "default_profile_id": "tv",
        "profiles": {"tv": {"nome": "Suporte TV", "paineis": paineis}},
        "ticker": {"enabled": True, "agenda_enabled": True},
        "sim_alerts": {"enabled": False},
    }

    def salvar(_config, force=False):
        st.session_state["gravou"] = force
        st.session_state.pop("ultimo_erro_persistencia", None)
        st.session_state["ultima_gravacao"] = "13:51:20"
        return True

    render_workspace(
        config, "tv", st.session_state.get("admin", True), lambda secao: st.text(f"seção {secao}"),
        lambda perfil: [painel for painel in perfil["paineis"] if painel["ativo"]],
        salvar, lambda: None, lambda: None, lambda: st.button("Sair"),
    )


def abrir(secao="overview", **sessao):
    app = AppTest.from_function(tela, default_timeout=20)
    app.query_params["sec"] = secao
    for chave, valor in sessao.items():
        app.session_state[chave] = valor
    app.run()
    assert not app.exception, app.exception
    return app


def textos(app):
    return "\n".join(item.proto.body for item in app.get("html"))


def botoes(app):
    return {botao.label: botao for botao in app.button}


class WorkspaceTest(unittest.TestCase):
    def test_duration_reads_as_time(self):
        self.assertEqual([_duration(s) for s in (0, 45, 60, 95, 3600)], ["0 s", "45 s", "1 min", "1 min 35 s", "60 min"])

    def test_overview_says_what_the_tv_really_shows(self):
        def estado(ticker, sim, perfis=1):
            config = {"profiles": dict.fromkeys(range(perfis)), "ticker": ticker, "sim_alerts": sim}
            return {chave: (ligado, detalhe) for chave, _, ligado, detalhe in _overview_status(config, {}, "Suporte TV")}

        # A chave geral das faixas vale mais que a da Agenda.
        self.assertEqual(estado({"enabled": False, "agenda_enabled": True}, {})["ticker"], (False, "Nenhuma faixa aparece na TV"))
        self.assertEqual(estado({"agenda_enabled": False}, {})["ticker"], (True, "Atualizações"))
        self.assertEqual(estado({}, {"enabled": True, "audio_enabled": True, "audio_volume": 60})["sim_alert"],
                         (True, "Aparece na TV com som a 60%"))
        self.assertEqual(estado({}, {"enabled": True, "audio_enabled": True, "audio_green": False, "audio_volume": 60})["sim_alert"],
                         (True, "Aparece na TV sem som"))
        self.assertEqual(estado({}, {}, perfis=2)["profiles"][1], "2 perfis, Suporte TV é o padrão")

    def test_portals_are_off_until_someone_turns_them_on(self):
        def portais(valor):
            config = {"profiles": {}, "ticker": {}, "sim_alerts": {}, **valor}
            return next(item[2:] for item in _overview_status(config, {}, "") if item[0] == "portais")

        self.assertEqual(portais({}), (False, "A TV não consulta, não avisa e não mostra o painel"))
        self.assertEqual(portais({"portais": {"enabled": True}}), (True, "A TV consulta, avisa e mostra o painel"))
        self.assertIn("Vale para todos os perfis", textos(abrir("portais")))

    def test_overview_shows_the_cycle_and_the_panels_left_out(self):
        texto = textos(abrir())
        self.assertIn("A volta completa leva <strong>1 min 35 s</strong>", texto)
        self.assertIn("1 painel desligado neste perfil.", texto)
        self.assertIn("SIM &lt;b&gt;", texto)
        self.assertNotIn("Portais", texto)

    def test_admin_sections_stay_hidden_from_the_others(self):
        self.assertIn("Usuários e permissões", botoes(abrir()))
        restrito = abrir("access", admin=False)
        self.assertNotIn("Usuários e permissões", botoes(restrito))
        self.assertIn("<h1>Visão geral</h1>", textos(restrito))

    def test_account_menu_is_in_the_top_bar(self):
        self.assertIn("Sair", botoes(abrir("visual")))

    def test_save_failure_warns_and_retries(self):
        app = abrir("visual", ultimo_erro_persistencia="Falha ao gravar <x>.")
        self.assertIn("As edições não estão sendo salvas", textos(app))
        self.assertIn("Falha ao gravar &lt;x&gt;.", textos(app))
        botoes(app)["Tentar salvar novamente"].click().run()
        self.assertTrue(app.session_state["gravou"])
        self.assertIn("✓ Salvo às 13:51:20", textos(app))
        self.assertNotIn("As edições não estão sendo salvas", textos(app))

    def test_conflict_offers_both_ways_out(self):
        app = abrir("visual", config_conflito=True, ultimo_erro_persistencia="Outra sessão salvou.")
        self.assertIn("Há uma revisão mais recente.", textos(app))
        self.assertIn("Descartar edição e carregar revisão do servidor", botoes(app))
        self.assertNotIn("Tentar salvar novamente", botoes(app))
        self.assertTrue(botoes(app)["Iniciar monitoramento"].disabled)


if __name__ == "__main__":
    unittest.main()
