// v3.56.0: cliente Realtime do Monitor (G4Flex e entregas SIM) sem rede real.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '..', 'main.py'), 'utf8');
function section(from, to) {
    const start = source.indexOf(from);
    const end = source.indexOf(to, start);
    assert.ok(start >= 0 && end > start, `trecho não encontrado: ${from}`);
    return source.slice(start, end);
}
const flush = () => new Promise(resolve => setImmediate(resolve));

class FakeSocket {
    constructor(url) {
        this.url = url;
        this.readyState = 0;
        this.sent = [];
        FakeSocket.all.push(this);
    }
    send(text) {this.sent.push(JSON.parse(text));}
    close() {this.readyState = 3; this.onclose && this.onclose();}
    open() {this.readyState = 1; this.onopen && this.onopen();}
    receive(message) {this.onmessage({data: JSON.stringify(message)});}
}
FakeSocket.all = [];

function loadRealtime(extra = {}) {
    const timers = [];
    const context = vm.createContext({
        WebSocket: FakeSocket,
        setInterval(fn, delay) {timers.push({fn, delay, kind: 'interval'}); return timers.length;},
        clearInterval() {},
        setTimeout(fn, delay) {timers.push({fn, delay, kind: 'timeout'}); return timers.length;},
        clearTimeout() {},
        ...extra
    });
    const api = vm.runInContext(
        section('            const ssRtSockets=new Map();', '            function comUrlPainel(') +
        '\n({ssRtConnect, ssRtTime})',
        context
    );
    return {api, timers};
}

async function testClient() {
    const {api, timers} = loadRealtime();
    let token = 'jwt-1';
    const status = [];
    const changes = [];
    const socketApi = api.ssRtConnect('https://ref.supabase.co/', 'sb_publishable_x');
    assert.equal(api.ssRtConnect('https://ref.supabase.co', 'sb_publishable_x'), socketApi, 'um socket por projeto');
    socketApi.subscribe({
        name: 'ss-g4flex-g4flex-principal',
        changes: [{event: '*', schema: 'public', table: 'g4flex_monitor_atual', filter: 'monitor_id=eq.g4flex-principal'}],
        token: async () => token,
        onStatus: (ok, msg) => status.push([ok, msg]),
        onChange: data => changes.push(data)
    });
    const ws = FakeSocket.all.at(-1);
    assert.equal(ws.url, 'wss://ref.supabase.co/realtime/v1/websocket?apikey=sb_publishable_x&vsn=1.0.0');
    ws.open();
    await flush();
    const join = ws.sent.find(m => m.event === 'phx_join');
    assert.equal(join.topic, 'realtime:ss-g4flex-g4flex-principal');
    assert.equal(join.payload.access_token, 'jwt-1');
    assert.equal(join.payload.config.postgres_changes[0].table, 'g4flex_monitor_atual');
    assert.equal(join.ref, join.join_ref);

    ws.receive({topic: join.topic, event: 'phx_reply', ref: join.ref, payload: {status: 'ok', response: {}}});
    assert.deepEqual(status, [[true, '']]);

    ws.receive({topic: join.topic, event: 'postgres_changes', payload: {data: {type: 'UPDATE', record: {monitor_id: 'x'}}}});
    assert.equal(changes.length, 1);
    ws.receive({topic: 'realtime:outro', event: 'postgres_changes', payload: {data: {}}});
    assert.equal(changes.length, 1, 'mensagens de outro canal são ignoradas');

    // Heartbeat a cada 25 s e envio do token renovado.
    const beat = timers.find(t => t.kind === 'interval' && t.delay === 25000);
    assert.ok(beat, 'heartbeat de 25 s');
    token = 'jwt-2';
    beat.fn();
    await flush();
    assert.ok(ws.sent.some(m => m.topic === 'phoenix' && m.event === 'heartbeat'));
    const refresh = ws.sent.find(m => m.event === 'access_token');
    assert.equal(refresh.payload.access_token, 'jwt-2');

    // Queda da conexão: avisa o painel e agenda reconexão.
    ws.close();
    assert.deepEqual(status.at(-1), [false, 'conexão Realtime encerrada']);
    const reconnect = timers.filter(t => t.kind === 'timeout').at(-1);
    assert.equal(reconnect.delay, 2000);
    reconnect.fn();
    assert.notEqual(FakeSocket.all.at(-1), ws, 'nova conexão criada');

    // Recusa do canal não marca como ativo.
    const ws2 = FakeSocket.all.at(-1);
    ws2.open();
    await flush();
    const join2 = ws2.sent.find(m => m.event === 'phx_join');
    ws2.receive({topic: join2.topic, event: 'phx_reply', ref: join2.ref, payload: {status: 'error', response: {reason: 'x'}}});
    assert.deepEqual(status.at(-1), [false, 'Realtime recusou a inscrição']);
}

function testTime() {
    const {api} = loadRealtime();
    assert.equal(api.ssRtTime('2026-12-17 19:59:53.673482+00'), '2026-12-17T19:59:53.673482+00:00');
    assert.equal(api.ssRtTime('2026-12-17 19:59:53-03:00'), '2026-12-17T19:59:53-03:00');
    assert.equal(api.ssRtTime('2026-12-17T19:59:53+00:00'), '2026-12-17T19:59:53+00:00');
    assert.ok(Number.isFinite(Date.parse(api.ssRtTime('2026-12-17 19:59:53.673482+00'))));
}

async function testG4Flex() {
    let now = 1_000_000;
    const subs = [];
    const requests = [];
    const rendered = [];
    const assignments = [];
    const context = vm.createContext({
        Date: {now: () => now},
        document: {hidden: false},
        comSettings: {supabase_url: 'https://ref.supabase.co', publishable_key: 'k'},
        comAccessToken: 'jwt', comRefreshToken: 'refresh', comExpiresMs: now + 3600_000,
        comRenovarToken: async () => 'jwt',
        g4fMonitorId: 'g4flex-principal',
        g4fLastData: null, g4fLastError: '', g4fLastAttempt: -Infinity, g4fLastFullRead: -Infinity, g4fRunning: false,
        log() {},
        g4fRender() {rendered.push(1);},
        g4fCheckNewAssignments(row) {assignments.push(row);},
        g4fRequest: async receivedAt => {requests.push(receivedAt); return null;},
        ssRtTime: value => String(value).replace(' ', 'T'),
        ssRtConnect: () => ({subscribe(opts) {subs.push(opts); return {};}})
    });
    const g4f = vm.runInContext(
        'let g4fRtJoined=false, g4fRtStarted=false;\n' +
        section('            async function g4fPoll(){', '/* Painel analítico G4Flex') +
        section('            function g4fRtStart(){', '/* Painel analítico G4Flex') +
        '\n({g4fPoll, g4fRtStart, state: () => ({g4fRtJoined, g4fLastData, g4fLastError})})',
        context
    );
    await g4f.g4fPoll();
    assert.equal(requests.length, 1);
    now += 3000;
    await g4f.g4fPoll();
    assert.equal(requests.length, 2, 'sem Realtime continua a cada 3 s');

    g4f.g4fRtStart();
    g4f.g4fRtStart();
    assert.equal(subs.length, 1, 'uma única inscrição');
    assert.equal(subs[0].changes[0].filter, 'monitor_id=eq.g4flex-principal');
    assert.equal(await subs[0].token(), 'jwt');
    subs[0].onStatus(true, '');
    assert.equal(g4f.state().g4fRtJoined, true);
    now += 3000;
    await g4f.g4fPoll();
    assert.equal(requests.length, 2, 'com Realtime ativo não consulta a cada 3 s');
    now += 60000;
    await g4f.g4fPoll();
    assert.equal(requests.length, 3, 'verificação de segurança a cada 60 s');

    const assignmentsBefore = assignments.length;
    subs[0].onChange({type: 'UPDATE', record: {
        monitor_id: 'g4flex-principal', status: 'online', resumo: {}, atendentes: [{nome: 'A'}],
        total_cartoes: 1, capturado_em: '2026-12-17 19:59:53+00', recebido_em: '2026-12-17 19:59:54+00', versao: '1.5.1', filtros: {}
    }});
    const state = g4f.state();
    assert.equal(state.g4fLastData.recebido_em, '2026-12-17T19:59:54+00');
    assert.equal(state.g4fLastData.filtros, undefined, 'só os campos usados pelo painel');
    assert.equal(assignments.length, assignmentsBefore + 1);
    assert.equal(assignments.at(-1).atendentes[0].nome, 'A');
    assert.ok(rendered.length > 0);

    const beforeError = requests.length;
    subs[0].onChange({type: 'UPDATE', record: {}, errors: ['Error 413: Payload Too Large']});
    await flush();
    assert.equal(requests.length, beforeError + 1, 'mensagem incompleta cai na consulta HTTP');

    subs[0].onStatus(false, 'conexão Realtime encerrada');
    await flush();
    assert.equal(g4f.state().g4fRtJoined, false);
    assert.equal(requests.length, beforeError + 2, 'queda do Realtime consulta na hora e volta aos 3 s');
}

(async () => {
    await testClient();
    testTime();
    await testG4Flex();
    assert.match(source, /setInterval\(portalPoll,120000\)/);
    // "Sobre e novidades" precisa contar a versão que está no ar.
    const version = source.match(/APP_VERSION = "([\d.]+)"/)[1];
    assert.ok(source.includes(`**${version} – `), `Falta a versão ${version} em Sobre e novidades`);
    console.log('OK: Realtime com join, token, heartbeat, reconexão, G4Flex sem polling de 3 s e Portais a cada 120 s.');
})().catch(err => {console.error(err); process.exitCode = 1;});
