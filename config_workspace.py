"""Navigation and layout for the configuration workspace."""

import html
import json
from pathlib import Path

import streamlit as st

from config_settings import matches_search


GROUPS = {
    "Monitoramento": (
        ("overview", "Visão geral", "resumo perfil dashboard início"),
        ("panels", "Painéis e ordem de exibição", "tv ordem tempo duração iframe reload recarregar f5"),
        ("profiles", "Perfis de monitoramento", "tv padrão criar duplicar renomear"),
        ("stability", "Estabilidade e operação", "desempenho sessão recarregar watchdog f5"),
        ("visual", "Aparência do monitor", "escala relógio barra tema transição g4flex"),
    ),
    "Comunicação": (
        ("ticker", "Faixas e Programação", "faixas corporativas ticker rodapé velocidade notícias atualizações s&s agenda s&s compromisso reunião calendário prévia portal"),
        ("comunicados", "Central de Comunicados", "aviso publicar áudio cancelar"),
    ),
    "Integrações e alertas": (
        ("integration", "S&S Conecta", "portal integração sincronização manual"),
        ("sim_alert", "Alerta de Nova Entrega SIM", "entrega tce api áudio som"),
        ("portais", "Monitoramento dos Portais", "portal contribuinte fluxus veículos queda alerta ligar desligar"),
    ),
    "Administração": (
        ("access", "Usuários e permissões", "conta criar senha aprovar acesso"),
        ("backup", "Backup e restauração", "importar exportar restaurar json revisão"),
        ("diagnostics", "Diagnóstico", "rede ip configuração iframe erro"),
        ("releases", "Downloads e atualizações", "instalador windows versão robô"),
        ("news", "Sobre e novidades", "versão histórico changelog"),
    ),
}

SECTION_ICONS = {
    "overview": "dashboard",
    "panels": "layers", "profiles": "group", "stability": "monitor_heart", "visual": "desktop_windows",
    "ticker": "view_timeline", "comunicados": "campaign",
    "integration": "hub", "sim_alert": "notifications", "portais": "public", "access": "manage_accounts",
    "backup": "backup", "diagnostics": "monitoring", "releases": "download", "news": "info",
}


def _select_section(key):
    st.query_params["sec"] = key
    st.session_state["cfg_focus_section"] = key


def _focus_section(section):
    if st.session_state.pop("cfg_focus_section", None) != section:
        return
    focus = st.components.v2.component(
        "cfg_workspace_focus", html='<span hidden></span>', css=":host{display:none!important}",
        js="""
        export default function({parentElement}) {
          const frame = requestAnimationFrame(() => {
            const heading = parentElement.ownerDocument.querySelector('.st-key-cfg_workspace_content h1');
            if (heading) {
              heading.tabIndex = -1;
              heading.focus();
            }
          });
          return () => cancelAnimationFrame(frame);
        }
        """,
    )
    focus(key=f"cfg_focus_{section}")


def _render_nav(groups, sections, section):
    query = st.text_input("Buscar configuração", placeholder="Buscar configuração", icon=":material/search:",
                          key="cfg_workspace_search", label_visibility="collapsed")
    if query.strip():
        matches = [(key, title) for group, items in groups.items() for key, title, terms in items
                   if matches_search(query, f"{group} {title} {terms}")]
        for key, title in matches:
            st.button(title, key=f"cfg_result_{key}", icon=f":material/{SECTION_ICONS[key]}:", use_container_width=True,
                      type="primary" if key == section else "secondary", on_click=_select_section, args=(key,))
        if not matches:
            st.info("Nenhuma configuração encontrada.")
        return

    with st.container(key="cfg_workspace_desktop_nav"):
        for group, items in groups.items():
            group_key = items[0][0]
            with st.container(key=f"cfg_nav_group_{group_key}"):
                st.html(f'<div class="cfg-nav-group" role="heading" aria-level="2">{html.escape(group)}</div>')
                for key, title, _ in items:
                    st.button(title, key=f"cfg_link_{key}", icon=f":material/{SECTION_ICONS[key]}:", use_container_width=True,
                              type="primary" if key == section else "secondary", on_click=_select_section, args=(key,))
    with st.container(key="cfg_workspace_mobile_nav"):
        mobile_key = f"cfg_mobile_{section}"

        def change_mobile_section():
            _select_section(st.session_state[mobile_key])

        st.selectbox("Seção", list(sections), index=list(sections).index(section), label_visibility="collapsed",
                     format_func=sections.get, key=mobile_key, on_change=change_mobile_section)


def config_switch(label, value, key, note=""):
    """Linha de liga/desliga: nome e explicação à esquerda, chave à direita."""
    with st.container(key=f"cfg_switch_{key}", gap=None):
        state = st.toggle(label, value=value, key=key, width="stretch")
        if note:
            st.caption(note)
    return state


def _duration(seconds):
    minutes, rest = divmod(int(seconds), 60)
    return " ".join(part for part in (f"{minutes} min" if minutes else "", f"{rest} s" if rest or not minutes else "") if part)


def _heading(title, note=""):
    note_html = f'<p class="cfg-section-scope">{html.escape(note)}</p>' if note else ""
    st.html(f'<div class="cfg-section-heading"><h1>{html.escape(title)}</h1>{note_html}</div>')


def _overview_status(config, profile, default_name):
    """Resumo do que já está na configuração carregada; não consulta nada a mais."""
    ticker, sim = config.get("ticker") or {}, config.get("sim_alerts") or {}
    bands = ["Atualizações"] + (["Agenda"] if ticker.get("agenda_enabled", True) else []) if ticker.get("enabled", True) else []
    sim_on = bool(sim.get("enabled"))
    sound = f"com som a {int(sim.get('audio_volume', 0))}%" if sim.get("audio_enabled") and sim.get("audio_green", True) else "sem som"
    portals_on = bool((config.get("portais") or {}).get("enabled"))
    tv = bool(profile.get("modo_tv_padrao"))
    total = len(config["profiles"])
    return (
        ("ticker", "Faixas no rodapé", bool(bands), " e ".join(bands) if bands else "Nenhuma faixa aparece na TV"),
        ("sim_alert", "Alerta de nova entrega SIM", sim_on, f"Aparece na TV {sound}" if sim_on else "A TV não avisa novas entregas"),
        ("portais", "Monitoramento dos Portais", portals_on,
         "A TV consulta, avisa e mostra o painel" if portals_on else "A TV não consulta, não avisa e não mostra o painel"),
        ("visual", "Modo TV ao abrir", tv, "Pede tela cheia ao iniciar" if tv else "Abre na janela do navegador"),
        ("profiles", "Perfis de monitoramento", None, f"{total} {'perfil' if total == 1 else 'perfis'}, {default_name} é o padrão"),
    )


def _render_overview(config, profile, panels, sections):
    with st.container(key="cfg_overview_order"):
        with st.container(key="cfg_overview_title", horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
            st.html('<h2>Ordem de exibição</h2>', width="content")
            st.button("Editar painéis", icon=":material/edit:", key="cfg_overview_edit", on_click=_select_section, args=("panels",))
        if panels:
            rows = "".join(
                f'<li style="flex-grow:{int(panel["tempo"])}"><span class="cfg-cycle-position">{position}</span>'
                f'<strong>{html.escape(panel["nome"])}</strong>'
                f'<span class="cfg-cycle-time">{_duration(panel["tempo"])}</span></li>'
                for position, panel in enumerate(panels, start=1)
            )
            total = _duration(sum(int(panel["tempo"]) for panel in panels))
            off = len(profile["paineis"]) - len(panels)
            off_note = f' {off} {"painel desligado" if off == 1 else "painéis desligados"} neste perfil.' if off else ""
            st.html(f'<ol class="cfg-cycle" aria-label="Sequência dos painéis na TV">{rows}</ol>'
                    f'<p class="cfg-cycle-total">A volta completa leva <strong>{total}</strong> e recomeça no primeiro.{off_note}</p>')
        else:
            st.info("Nenhum painel está pronto para exibição neste perfil.")

    with st.container(key="cfg_overview_status"):
        st.html('<h2>Como está configurado</h2>')
        default_name = config["profiles"].get(config.get("default_profile_id"), {}).get("nome", "")
        items = [item for item in _overview_status(config, profile, default_name) if item[0] in sections]
        for start_at in range(0, len(items), 2):
            for column, (key, title, state, detail) in zip(st.columns(2), items[start_at:start_at + 2]):
                on, off = ("Ligadas", "Desligadas") if key == "ticker" else ("Ligado", "Desligado")
                badge = "" if state is None else (f" :green-badge[{on}]" if state else f" :gray-badge[{off}]")
                with column:
                    st.button(f"**{title}**{badge}  \n{detail}", key=f"cfg_status_{key}", use_container_width=True,
                              on_click=_select_section, args=(key,))


def render_workspace(config, profile_id, is_admin, render_section, active_panels, save, start, reload_revision, render_account):
    groups = {group: [item for item in items if is_admin or item[0] not in {"access", "comunicados"}]
              for group, items in GROUPS.items()}
    sections = {key: title for items in groups.values() for key, title, _ in items}
    requested_section = st.query_params.get("sec", "overview")
    section = "ticker" if requested_section in {"updates", "agenda"} else requested_section
    if section not in sections:
        section = "overview"
    profile = config["profiles"][profile_id]
    css = (Path(__file__).parent / "scripts" / "central_config.css").read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
    with st.container(key="cfg_workspace"):
        with st.container(key="cfg_workspace_profile", horizontal=True, vertical_alignment="center", gap="medium"):
            st.html('<div class="cfg-brand"><img src="app/static/grupo-ss-oficial.png" alt="Grupo S&S" width="360" height="93">'
                    '<span>Configurações</span></div>', width="content")
            ids = list(config["profiles"])
            with st.container(key="cfg_workspace_select", width=330):
                selected = st.selectbox(
                    "Perfil", ids, index=ids.index(profile_id),
                    format_func=lambda pid: config["profiles"][pid]["nome"], key=f"cfg_workspace_profile_{profile_id}",
                )
            if selected != profile_id:
                st.session_state.pop("cfg_pending_restore", None)
                st.query_params["perfil"] = selected
                st.rerun()
            with st.container(key="cfg_workspace_summary"):
                summary = st.empty()
                save_status = st.empty()
            with st.container(key="cfg_workspace_launch", width="content"):
                launch = st.button("Iniciar monitoramento", icon=":material/play_arrow:", type="primary",
                                   disabled=bool(st.session_state.get("config_conflito")))
            with st.container(key="cfg_workspace_account", width="content"):
                with st.popover("Conta", icon=":material/account_circle:"), st.container(key="cfg_account_menu"):
                    render_account()
        notice = st.empty()

        menu_col, content_col = st.columns([1, 4.1], gap="medium")
        with menu_col, st.container(key="cfg_workspace_nav"):
            _render_nav(groups, sections, section)
        with content_col, st.container(key="cfg_workspace_content"):
            if section == "overview":
                _heading("Visão geral")
                _render_overview(config, profile, active_panels(profile), sections)
            else:
                scope = ""
                if section in {"panels", "stability", "visual"}:
                    scope = f"Vale só para o perfil {profile['nome']}"
                elif section in {"ticker", "integration", "sim_alert", "portais", "comunicados", "access"}:
                    scope = "Vale para todos os perfis"
                _heading(sections[section], scope)
                with st.container(key="cfg_section_body"):
                    render_section(section)
        _focus_section(section)

        if launch:
            start()
        default_label = " · Perfil padrão" if profile_id == config.get("default_profile_id") else ""
        summary.html(f'<p class="cfg-profile-count"><strong>{len(active_panels(profile))} de {len(profile["paineis"])} '
                     f'painéis ativos</strong>{default_label}</p>')
        error = st.session_state.get("ultimo_erro_persistencia")
        saved_at = st.session_state.get("ultima_gravacao")
        if error:
            # Enquanto a falha não se resolve, nada do que for editado é gravado.
            save_status.html('<p class="cfg-workspace-unsaved">As edições não estão sendo salvas</p>')
        if st.session_state.get("config_conflito"):
            with notice.container(), st.container(key="cfg_revision_actions"):
                st.html('<p class="cfg-notice" role="alert"><strong>Há uma revisão mais recente.</strong> '
                        'Exporte sua edição antes de carregar a revisão do servidor se quiser preservá-la.</p>')
                with st.container(horizontal=True):
                    st.download_button("Exportar minha edição", json.dumps(config, ensure_ascii=False, indent=2),
                                       file_name="monitoramento_config_edicao.json", mime="application/json")
                    st.button("Descartar edição e carregar revisão do servidor", on_click=reload_revision)
        elif error:
            with notice.container(), st.container(key="cfg_save_error"):
                st.html(f'<p class="cfg-notice" role="alert">{html.escape(error)}</p>')
                if st.button("Tentar salvar novamente"):
                    if save(config, force=True):
                        st.rerun()
        elif saved_at:
            save_status.html(f'<p class="cfg-workspace-saved">✓ Salvo às {html.escape(saved_at)}</p>')
        else:
            save_status.html('<p class="cfg-workspace-idle">Nenhuma alteração nesta sessão</p>')
