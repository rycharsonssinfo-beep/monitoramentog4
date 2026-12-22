const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const scale = require('./g4flex_escala.js');
const { defaults, normalize, groupFor, agentKey, currentWindows, createTracker } = scale;

const agent = { id: 42, nome: 'Neydson Rodrigues', status: 'ativo' };
const key = agentKey(agent);
const active = (at, options = {}) => ({ ...agent, ...options, at });
const snapshot = (...agents) => ({
    capturado_em: agents[0]?.at,
    status: 'online',
    atendentes: agents.map(({ at, ...item }) => item),
});
const lunch = '2026-11-24T16:';
const time = (minute, second = '00') => lunch + minute + ':' + second + 'Z';

assert.equal(groupFor({ nome: '  CÉLIO   Neto ' }), '1');
assert.equal(groupFor({ nome: 'Vinicius Ferreira' }), '1');
assert.equal(groupFor({ nome: 'Andre Bitu' }), '2');
assert.equal(groupFor({ nome: 'Outros Ferreira' }), null);
assert.equal(groupFor({ nome: 'Desconhecido' }), null);
assert.equal(groupFor({ nome: 'Desconhecido' }, { groups: {} }), null);
const custom = normalize({ groups: [{ id: '1', members: [{ id: '42', name: 'Neydson Rodrigues' }] }] });
assert.equal(groupFor(agent, custom), '1');
assert.equal(groupFor({ ...agent, id: 100 }, custom), '2');
assert.equal(groupFor(agent, { enabled: false }), null);
assert.equal(currentWindows(defaults, time('00')).get('2').reason, 'Almoço');
assert.equal(currentWindows(defaults, time('00')).has('1'), false);
assert.equal(currentWindows(defaults, '2026-11-24T13:15:00Z').get('2').id, 'lanche-manha');
assert.equal(currentWindows(defaults, '2026-11-24T18:15:00Z').get('2').id, 'lanche-tarde');
assert.equal(currentWindows(defaults, '2026-11-28T16:10:00Z').size, 0);
assert.equal(currentWindows({ weekdays: [6] }, '2026-11-28T16:10:00Z').get('2').reason, 'Almoço');

const tracker = createTracker();
const read = (at, props, now = at) => tracker.update(snapshot(active(at, props)), defaults, { now });
assert.equal(read(time('04', '59')).size, 0);
assert.equal(read(time('04', '59'), {}, time('05', '02')).size, 0);
assert.equal(read(time('05')).get(key).id, 'almoco');
assert.equal(read(time('05'), {}, time('05', '40')).has(key), true);
assert.equal(read(time('05'), {}, time('05', '41')).size, 0);
assert.equal(tracker.update(snapshot(active(time('05', '20'))), defaults, { now: time('05', '20'), online: false }).size, 0);
assert.equal(read(time('06'), { status: 'pausado', motivo_pausa: 'Atendimento' }).has(key), true);
assert.equal(read(time('07'), { status: 'pausado', motivo_pausa: 'Motivo não informado' }).size, 0);
assert.equal(read(time('08'), { status: 'desconhecido' }).size, 0);
assert.equal(read(time('09'), { status: 'pausado', motivo_pausa: '  ALMOÇO ' }).size, 0);
assert.equal(read(time('10')).size, 0);
assert.equal(read(time('07')).size, 0);
assert.equal(tracker.update(snapshot(active('2026-11-24T18:20:00Z')), defaults, {
    now: '2026-11-24T18:20:00Z',
}).get(key).id, 'lanche-tarde');

const lifecycle = createTracker();
const initialPause = snapshot(active(time('01'), { status: 'pausado', motivo_pausa: 'Almoço' }));
assert.equal(lifecycle.update(initialPause, defaults, { now: time('01') }).size, 0);
assert.equal(lifecycle.update(snapshot(active(time('20'))), defaults, { now: time('20') }).size, 0);
assert.equal(lifecycle.update(snapshot(active('2026-11-25T16:07:00Z')), defaults, { now: '2026-11-25T16:07:00Z' }).has(key), true);

const at = time('15');
const row = snapshot(active(at));
const evaluate = (config = defaults, data = row, now = at) => createTracker().update(data, config, { now });
assert.equal(evaluate({ grace_minutes: 20 }).size, 0);
assert.equal(evaluate({ exceptions: [{ date: '2026-11-24' }] }).size, 0);
assert.equal(evaluate({ exceptions: [{ date: '2026-11-24', group: '2', agent_id: '42', window: 'almoco' }] }).size, 0);
assert.equal(evaluate({ exceptions: [{ date: '2026-11-24', agent_name: 'NEYDSON  RODRIGUES' }] }).size, 0);
assert.equal(evaluate({ exceptions: [{ date: '2026-11-24', group: '1' }] }).has(key), true);
assert.equal(evaluate(defaults, { ...row, status: 'offline' }).size, 0);
assert.equal(evaluate(defaults, { ...row, atendentes: [] }).size, 0);
assert.equal(evaluate(defaults, { ...row, atendentes: [agent, agent] }).size, 0);
assert.equal(evaluate(defaults, {
    ...row,
    resumo: { voz_status: 'online' },
    atendentes: [{ ...agent, voz_status: 'em_ligacao' }],
}).size, 0);
assert.equal(evaluate(defaults, { ...row, resumo: { voz_status: 'offline' }, atendentes: [{ ...agent, voz_status: 'em_ligacao' }] }).has(key), true);
assert.equal(evaluate(defaults, { ...row, recebido_em: at, capturado_em: time('10') }).size, 0);
assert.equal(evaluate(defaults, snapshot(active(time('59', '58'))), '2026-11-24T17:00:00Z').size, 0);

// Volta da pausa: início real + duração da janela; atraso só depois da tolerância de 5 minutos.
const { durationMinutes, pauseReturn, windowStates } = scale;
assert.equal(durationMinutes('01h:06min'), 66);
assert.equal(durationMinutes('5h48'), 348);
assert.equal(durationMinutes('00:12:55'), 12);
assert.equal(durationMinutes('12:55'), null, 'sem hora explícita o formato é ambíguo');
assert.equal(durationMinutes(''), null);
const back = (capturedAt, props, config = defaults) => pauseReturn({
    ...agent, status: 'pausado', motivo_pausa: 'Almoço', ...props,
}, config, capturedAt);
assert.deepEqual(back('2026-11-24T16:51:00Z', { tempo_pausa: '00h:48min' }), { time: '14:03', overdue: false, late: 0 });
assert.deepEqual(back('2026-11-24T17:03:00Z', { tempo_pausa: '01h:00min' }), { time: '14:03', overdue: false, late: 0 });
assert.deepEqual(back('2026-11-24T17:08:00Z', { tempo_pausa: '01h:05min' }), { time: '14:03', overdue: true, late: 0 });
assert.deepEqual(back('2026-11-24T17:09:00Z', { tempo_pausa: '01h:06min' }), { time: '14:03', overdue: true, late: 6 });
assert.deepEqual(back('2026-11-24T17:09:00Z', { tempo_pausa: '01h:06min' }, { grace_minutes: 10 }), { time: '14:03', overdue: true, late: 0 });
assert.deepEqual(back('2026-11-24T13:20:00Z', { motivo_pausa: 'lanche', tempo_pausa: '00h:12min' }), { time: '10:23', overdue: false, late: 0 });
// Quem sai fora do horário combinado continua com a duração daquela pausa.
assert.deepEqual(back('2026-11-24T17:09:00Z', { tempo_pausa: '02h:04min' }), { time: '13:05', overdue: true, late: 64 });
assert.deepEqual(back('2026-11-24T18:00:00Z', { tempo_pausa: '00h:20min' }), { time: '15:40', overdue: false, late: 0 });
assert.deepEqual(back('2026-11-24T19:50:00Z', { motivo_pausa: 'Lanche', tempo_pausa: '00h:10min' }), { time: '16:55', overdue: false, late: 0 });
// Sem base na escala o painel não afirma horário: outro motivo, pessoa sem grupo, pausa de ontem, fim de semana ou exceção.
assert.equal(back('2026-11-24T16:51:00Z', { motivo_pausa: 'Reunião', tempo_pausa: '00h:48min' }), null);
assert.equal(back('2026-11-24T16:51:00Z', { nome: 'Pessoa Nova', tempo_pausa: '00h:48min' }), null);
assert.equal(back('2026-11-24T11:00:00Z', { tempo_pausa: '15h:20min' }), null);
assert.equal(back('2026-11-28T16:51:00Z', { tempo_pausa: '00h:48min' }), null);
assert.equal(back('2026-11-24T16:51:00Z', { tempo_pausa: '' }), null);
assert.equal(back('2026-11-24T16:51:00Z', { status: 'ativo', tempo_pausa: '00h:48min' }), null);
assert.equal(back('2026-11-24T16:51:00Z', { tempo_pausa: '00h:48min' }, { enabled: false }), null);
assert.equal(back('2026-11-24T16:51:00Z', { tempo_pausa: '00h:48min' }, { exceptions: [{ date: '2026-11-24', agent_id: '42' }] }), null);
const tarde = { exceptions: [{ date: '2026-11-24', window: 'lanche-tarde', agent_id: '42' }] };
assert.equal(back('2026-11-24T18:20:00Z', { motivo_pausa: 'Lanche', tempo_pausa: '00h:05min' }, tarde), null);
assert.equal(back('2026-11-24T13:20:00Z', { motivo_pausa: 'Lanche', tempo_pausa: '00h:05min' }, tarde).time, '10:30', 'a exceção vale só para a janela indicada');
const states = at => windowStates(defaults, at).get('2').map(item => item.state);
assert.deepEqual(states('2026-11-24T12:00:00Z'), ['next', 'next', 'next']);
assert.deepEqual(states('2026-11-24T16:00:00Z'), ['past', 'now', 'next']);
assert.deepEqual(states('2026-11-24T17:00:00Z'), ['past', 'past', 'next']);
assert.deepEqual(states('2026-11-28T16:10:00Z'), ['next', 'next', 'next'], 'sábado não tem escala');

const browser = vm.createContext({ G4FlexEscalaPadrao: defaults });
vm.runInContext(fs.readFileSync(path.join(__dirname, 'g4flex_escala.js'), 'utf8'), browser);
assert.equal(vm.runInContext("G4FlexEscala.groupFor({ nome: 'André Bitu' })", browser), '2');
console.log('OK: grupos, Fortaleza, janelas e pausas, volta prevista, atraso, snapshots, exceções, voz e uso no navegador.');
