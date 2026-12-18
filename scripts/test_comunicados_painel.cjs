const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '..', 'main.py'), 'utf8');
const today = Date.parse('2026-12-03T14:00:00.000Z');
const activeId = '00000000-0000-0000-0000-000000000001';
const queuedId = '00000000-0000-0000-0000-000000000002';
const newId = '00000000-0000-0000-0000-000000000003';
const extract = (start, end) => {
    const first = source.indexOf(start);
    const last = source.indexOf(end, first + start.length);
    assert.ok(first >= 0 && last > first, start);
    return source.slice(first, last);
};
const requests = [];
const closes = [];
const utcDate = ms => new Date(ms).toISOString();
const env = {
    URLSearchParams, Date: {now: () => today, parse: Date.parse}, AbortSignal,
    comSettings: {supabase_url: 'https://example.test', publishable_key: 'test-only'},
    comAccessToken: 'test-token', comExpiresMs: 0,
    comActive: {id: activeId}, comQueue: [{id: queuedId}],
    comPollRunning: false, comPollRetryAt: 0, comPollFailures: 0, comPollLoggedError: '',
    comSeen: new Set(),
    comLembrar: id => env.comSeen.add(id),
    comMostrarProximo(){},
    comFechar: reason => {closes.push(reason);env.comActive=null;},
    log(){},
    async fetch(url, options) {
        requests.push({url, method: options.method});
        return {ok: true, status: 200, async json() {return [
            {id: activeId, ativo: false},
            {id: queuedId, ativo: true, cancelled_at: utcDate(today)},
            {id: newId, ativo: true, titulo: 'Vigente', mensagem: 'Teste',
             created_at: utcDate(today - 3_600_000), expires_at: utcDate(today + 60_000),
             repeat_enabled: true, repeat_interval_hours: 1},
        ];}};
    }
};
const realDate = Date;
env.Date = class extends realDate {static now(){return today;}};
vm.createContext(env);
vm.runInContext([
    extract('function comOcorrencia(', 'function comRenderTexto('),
    extract('function comUrlPainel(', 'function comLimparMidias('),
    extract('async function comPolling(', 'function enqueueSimAlert('),
].join('\n'), env);

(async () => {
    const plain = new URL(env.comUrlPainel('https://example.test', today, []));
    assert.equal(plain.pathname, '/rest/v1/sim_comunicados');
    assert.equal(plain.searchParams.get('ativo'), 'not.is.false');
    assert.equal(plain.searchParams.get('cancelled_at'), 'is.null');
    assert.equal(plain.searchParams.get('expires_at'), 'gt.2026-12-03T14:00:00.000Z');
    assert.equal(plain.searchParams.get('created_at'), 'lte.2026-12-03T14:00:30.000Z');
    assert.equal(plain.searchParams.get('or'), null);
    assert.equal(plain.searchParams.get('limit'), '100');
    const tracked = new URL(env.comUrlPainel('https://example.test', today, [activeId, activeId, 'invalid,(id.*)', queuedId]));
    assert.equal(tracked.searchParams.get('or'),
        '(and(ativo.not.is.false,cancelled_at.is.null,expires_at.gt.2026-12-03T14:00:00.000Z,created_at.lte.2026-12-03T14:00:30.000Z),and(id.in.('+
        activeId+','+queuedId+'),or(ativo.is.false,cancelled_at.not.is.null)))');
    assert.equal(tracked.searchParams.has('ativo'), false);

    const item = {id: newId, ativo: null, created_at: utcDate(today), expires_at: utcDate(today + 10_000)};
    assert.equal(env.comOcorrencia(item,today).chave,newId);
    assert.equal(env.comOcorrencia({...item, expires_at: null},today),null);
    assert.equal(env.comOcorrencia({...item, expires_at: utcDate(today)},today),null);
    assert.equal(env.comOcorrencia({...item, created_at: utcDate(today+30_001)},today),null);
    assert.equal(env.comOcorrencia({...item, created_at: utcDate(today+30_000)},today).chave,newId);
    await env.comPolling();
    assert.equal(requests.length,1);
    assert.equal(requests[0].method,'GET');
    assert.match(new URL(requests[0].url).searchParams.get('or'),new RegExp(activeId));
    assert.deepEqual(closes,['cancelado pela administração']);
    assert.deepEqual(Array.from(env.comQueue, item => item.id),[newId]);
    assert.equal(env.comQueue[0]._com_chave,newId+'::1');
    assert.match(source,/const COM_POLL_MS=60000;/);
    assert.match(source,/setInterval\(comPolling,COM_POLL_MS\)/);
    assert.match(source,/def _com_listar[\s\S]*?COM_HISTORY_PAGE_SIZE \+ 1[\s\S]*?return _com_request\("GET", "sim_comunicados\?" \+ urlencode\(params\)\)/);
    console.log('OK: filtros, tolerância, cancelamento, recorrência, cadência e consulta própria do histórico.');
})().catch(err => {console.error(err);process.exitCode=1;});
