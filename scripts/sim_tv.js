// Encaixe da tela do SIM no painel da TV (ver docs/PAINEL_SIM.md): escolha Novo / Original, dados do servidor e alerta.
// Entra no script do main.py e usa as variáveis e funções dele.
const simTelaCfg = payload.simTela;
const simModoKey = 'monitor_ss_sim_tela_v360';
let simModo = (() => { try { return localStorage.getItem(simModoKey) === 'original' ? 'original' : 'novo'; } catch (e) { return 'novo'; } })();
let simErro = simTelaCfg.erro, simEsperando = simTelaCfg.configurado && !simErro;
// Com a lista feita à mão, quem mantém a tela em dia é o robô.
let simPeloRobo = Boolean(simTelaCfg.base);
// Só contabilidade ou todas as entidades: cada TV guarda a sua escolha.
const simGrupoKey = 'monitor_ss_sim_grupo_v362';
const simSoGrupo = (() => { try { return localStorage.getItem(simGrupoKey) === 'contabilidade'; } catch (e) { return false; } })();
function simTrocouGrupo(so) {
    try { localStorage.setItem(simGrupoKey, so ? 'contabilidade' : 'todas'); } catch (e) {}
    renderCompactState();
    log(`Tela do SIM: ${so ? 'contabilidade' : 'todas as entidades'}`);
}
const simNova = SimTela.criar({ ...simTelaCfg, grupo: simAlertSettings.contabilidade ?? [], soGrupo: simSoGrupo, aoTrocarGrupo: simTrocouGrupo, aoTrocarMes: () => renderCompactState(), mapa: SIM_MAPA, mascote: { ...simTelaCfg.mascote, reserva: simAlertSettings.mascot } });

// Sem nenhuma leitura, a página original toma o lugar da tela nova. Com leitura antiga, a tela nova fica e diz desde quando está parada.
const simNovaVisivel = () => simModo === 'novo' && (simNova.temDados || simEsperando);
const simNaTela = () => Boolean(panels[index]) && panels[index] === simPanel();
const simMotivo = () => simTelaCfg.configurado ? 'Sem acesso à lista do SIM, mostrando a página original' : 'Acesso ao SIM não configurado, mostrando a página original';
const simEntrega = d => ({ id: d.event_id || d.alert_key, municipio: d.municipio, orgao: d.entidade, em: Date.parse(d.detectado_em) || Date.now(), competencia: d.competencia });

// Além de parar de vez, o robô pode ficar ligado e sem login na Consulta TCE: nos dois casos nenhuma entrega é lida.
let simSemLogin = 0;
function simRoboParado() {
    simSemLogin = robotHeartbeatStatus?.tce_authenticated === false ? simSemLogin || Date.now() : 0;
    const aviso = SimTela.robo(robotHeartbeatStatus, simSemLogin, Date.now());
    simNova.robo(settings.showStatus ? aviso : null);
    return aviso?.curto ?? '';
}

function simLeitura() {
    // No mês anterior o que importa é de quando é a lista, e não se o robô está no ar.
    if (simNova.noAnterior) return simNova.conferido();
    if (!simPeloRobo) return simNova.frescor(Date.now());
    const parado = simRoboParado();
    return parado ? { nivel: 'stopped', texto: parado } : { nivel: 'live', texto: 'Ao vivo pelo robô do SIM' };
}

function simArruma() {
    const item = pool.get(simPanel()?.id);
    if (!item) return;
    const nova = simNovaVisivel();
    item.container.dataset.sim = nova ? 'nova' : 'original';
    // A página original só é aberta quando alguém precisa dela; depois fica na memória, para não perder o login.
    if (!nova && !item.aberta) { item.aberta = true; openPanelFrame(item); }
    simNova.mostrar(nova && simNaTela());
}

function simEscolher(modo) {
    simModo = modo;
    try { localStorage.setItem(simModoKey, modo); } catch (e) {}
    simArruma(); updateHeader();
    log(`Tela do SIM: ${modo}`);
    if (modo === 'novo' && !simNovaVisivel()) {
        restartNotice.textContent = simMotivo(); restartNotice.style.display = 'block';
        setTimeout(() => { restartNotice.style.display = 'none'; }, 6000);
    }
}

function renderSimEscolha() {
    const escolha = document.getElementById('sim-escolha'), menu = document.getElementById('sim-escolha-menu');
    escolha.hidden = menu.hidden = !simNaTela();
    escolha.querySelectorAll('button').forEach(botao => botao.setAttribute('aria-pressed', String(botao.dataset.modo === simModo)));
    menu.textContent = simModo === 'novo' ? '▤ Ver a página original do SIM' : '▤ Ver a tela nova do SIM';
}

// Faixa do topo com a barra recolhida. Devolve false quando o painel na tela não é o do SIM e não há alerta.
function simFaixa() {
    const roboParado = simRoboParado();
    const alerta = simNova.emCena, sim = simNaTela(), nova = sim && simNovaVisivel();
    if (!alerta && !sim) return false;
    if (alerta) compactPanelName.textContent = 'Nova entrega do SIM';
    else if (nova) compactPanelName.textContent = simNova.vista.titulo() + (simNova.vista.soGrupo ? ' · Contabilidade' : '');
    const leitura = nova ? simLeitura() : sim && simModo === 'novo' ? { nivel: 'delayed', texto: simMotivo() } : null;
    compactPanelState.hidden = !leitura || !settings.showStatus;
    if (leitura) { compactPanelState.dataset.level = leitura.nivel; compactPanelState.textContent = leitura.texto; }
    const parado = nova && settings.showStatus && !simPeloRobo && !simNova.noAnterior ? roboParado : '';
    compactPanelFilter.hidden = !parado;
    if (parado) compactPanelFilter.textContent = parado;
    return true;
}

function simAlertar(entrega, segundos, aoTerminar) {
    simNova.alertar(stage, simEntrega(entrega), { segundos, cobre: !(simNaTela() && simNovaVisivel()), aoTerminar });
    renderCompactState();
}

function simReceber({ retrato, anterior, erro, base }) {
    const antes = simNovaVisivel();
    simErro = erro; simPeloRobo = Boolean(base);
    if (retrato) simNova.receber(retrato, anterior); else if (erro) simEsperando = false;
    if (simNovaVisivel() !== antes) { simArruma(); updateHeader(); } else renderCompactState();
}

function simIniciar() {
    window.addEventListener('message', evento => {
        if (evento.source === window.parent && evento.data?.source === 'sim-painel') simReceber(evento.data);
    });
    simPedir();
    setTimeout(() => { simEsperando = false; simArruma(); updateHeader(); }, 20000);
    setInterval(() => { if (simNaTela()) renderCompactState(); }, 15000);
    setTimeout(() => simNova.buscarMascote().catch(erro => log(`Mascote animado indisponível: ${erro.message}`)), 4000);
    // As entregas que o robô viu neste mês completam a lista das últimas, e as que vieram depois da lista do mês anterior
    // completam aquele mês; aqui nenhuma vira alerta.
    if (!simPanel() || !simTelaCfg.configurado) return;
    const mes = new Date().toLocaleDateString('en-CA', { timeZone: 'America/Fortaleza' }).slice(0, 8);
    const inicio = Math.min(Date.parse(`${mes}01T00:00:00-03:00`), simNova.anterior ? simNova.anterior.lido * 1000 : Infinity);
    fetchRobotEvents({ detectado_em: `gte.${new Date(inicio).toISOString()}`, order: 'detectado_em.desc', limit: simPeloRobo ? '400' : '12' })
        .then(entregas => entregas.forEach(entrega => simNova.avisar(simEntrega(entrega))))
        .catch(erro => log(`Últimas entregas do robô indisponíveis: ${erro.message}`));
}

// O canal do Streamlit responde com a última leitura do servidor.
function simPedir() { window.parent.postMessage({ source: 'sim-painel-pronto' }, '*'); }
