// Leitura do painel Portais. Fica fora dos testes automáticos enquanto os portais estiverem desligados.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '..', 'main.py'), 'utf8');
function section(from, to) {
    const start = source.indexOf(from);
    const end = source.indexOf(to, start);
    assert.ok(start >= 0 && end > start);
    return source.slice(start, end);
}

async function testPortal() {
    let now = 10;
    let requests = 0;
    let resolve;
    let reject;
    const read = vm.runInNewContext(
        section('const portalCurrentRequests=', 'async function portalPoll(){') + '\nportalReadCurrent',
        {
            Date: {now: () => now},
            portalServices: {portais: {current: 'fixture'}},
            portalFetchTable() {
                requests++;
                return new Promise((success, failure) => {resolve = success; reject = failure;});
            }
        }
    );
    const view = read('portais');
    assert.equal(read('portais'), view);
    resolve([]);
    await view;
    now += 9000;
    await read('portais');
    assert.equal(requests, 1, 'painel e alerta devem compartilhar a leitura recente');
    now += 4000;
    const failed = read('portais');
    reject(new Error('falha simulada'));
    await assert.rejects(failed, /falha simulada/);
    const recovered = read('portais');
    resolve([]);
    await recovered;
    assert.equal(requests, 3, 'uma falha não deve entrar no cache');
}

testPortal().then(() => {
    assert.match(source, /setInterval\(portalPoll,120000\)/);
    console.log('OK: leitura compartilhada de Portais, a cada 120 s.');
}).catch(error => {console.error(error); process.exitCode = 1;});
