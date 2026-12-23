const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const tv = require('./g4flex_tv.js');

// Durações: o robô publica dois formatos; o que não for reconhecido aparece como veio.
assert.equal(tv.shortTime('05h:48min'), '5h48');
assert.equal(tv.shortTime('00h:48min'), '48 min');
assert.equal(tv.shortTime('00:12:55'), '12 min');
assert.equal(tv.shortTime('01:02:03'), '1h02');
assert.equal(tv.shortTime('agora'), 'agora');
assert.equal(tv.shortTime(''), '—');
assert.equal(tv.returnText(null), 'em pausa');
assert.equal(tv.returnText({ time: '14:03', overdue: false, late: 0 }), 'volta às 14:03');
assert.equal(tv.returnText({ time: '14:08', overdue: true, late: 0 }), 'previsto 14:08');
assert.equal(tv.returnText({ time: '14:00', overdue: true, late: 9 }), 'atraso de 9 min');
assert.equal(tv.returnText({ time: '13:05', overdue: true, late: 64 }), 'atraso de 1h04');

// Situação da coleta: ao vivo, atrasada, parada e sem dados.
const now = Date.parse('2026-12-22T13:51:00-03:00');
const at = seconds => ({ recebido_em: new Date(now - seconds * 1000).toISOString() });
const level = (seconds, state, error = '') => tv.freshness({ row: at(seconds), state, age: seconds, error, now });
assert.deepEqual(level(6, 'online'), { level: 'live', label: 'Ao vivo, atualizado às 13:50' });
assert.deepEqual(level(55, 'stale'), { level: 'delayed', label: 'Sem leitura há 55 s' });
assert.equal(level(119, 'stale').level, 'delayed');
const stopped = level(17 * 60, 'stale');
assert.equal(stopped.level, 'stopped');
assert.equal(stopped.label, 'Parado desde 13:34');
assert.equal(stopped.title, 'Dados parados há 17 min');
assert.equal(stopped.detail, 'O robô do G4Flex parou de enviar leituras. Abaixo está a última situação recebida, das 13:34.');
assert.match(level(20, 'offline').detail, /^O robô do G4Flex foi desligado\./, 'encerramento informado pelo robô não espera dois minutos');
assert.equal(level(20, 'offline').title, 'Dados parados há menos de 1 min');
assert.match(level(300, 'stale', 'Failed to fetch').detail, /^Sem conexão com o servidor de dados\. Confira a internet/);
assert.match(level(300, 'stale', 'Supabase HTTP 503 ao consultar G4Flex').detail, /^O servidor de dados respondeu com erro \(HTTP 503\)\. Abaixo/);
assert.equal(level(20 * 3600, 'offline').label, 'Parado desde 21/12 às 17:51');
assert.match(level(20 * 3600, 'offline').detail, /última situação recebida, de 21\/12 às 17:51\.$/);
assert.equal(level(4 * 86400, 'offline').title, 'Dados parados há 4 dias');
assert.deepEqual(tv.freshness({ row: null, state: 'offline', age: Infinity }), { level: 'loading', label: 'Conectando' });
assert.equal(tv.freshness({ row: null, state: 'offline', age: Infinity, error: 'Sem permissão' }).detail, 'Sem permissão.');
assert.equal(tv.freshness({ row: {}, state: 'offline', age: Infinity }).title, 'Dados parados');

// Indicadores: vermelho só quando há fila, e falta de dado nunca vira zero.
assert.deepEqual([null, 0, 1, 2, 3, 9].map(tv.queueTone), ['calm', 'calm', 'attention', 'attention', 'urgent', 'urgent']);
const tiles = tv.tiles([
    { icon: 'queue', tone: 'calm', label: 'Aguardando atendimento', value: 0 },
    { icon: 'person', tone: 'free', label: 'Disponíveis', value: null, note: 'de 10 pessoas' },
    { icon: 'pause', tone: 'pause', label: 'Em pausa', value: 3, note: '2 atrasados', alert: true },
]);
assert.match(tiles, /Aguardando atendimento<\/span><strong>0<\/strong>/);
assert.match(tiles, /Disponíveis<small>de 10 pessoas<\/small><\/span><strong>—<\/strong>/);
assert.match(tiles, /<small class="is-alert">2 atrasados<\/small>/);

// Gráfico do dia: só com dados de hoje, com o expediente inteiro no eixo.
const matrix = [
    { horario: '08:00 - 09:00', atendidas: 12, nao_atendidas: 3 },
    { horario: '10:00 - 11:00', atendidas: '13', nao_atendidas: 8 },
    { horario: '19:00 - 20:00', atendidas: 1, nao_atendidas: 0 },
    { horario: 'Total', atendidas: 26, nao_atendidas: 11 },
];
const day = (matriz_horaria, indicadores_historicos_coletados_em = '2026-12-22T13:50:00-03:00') =>
    tv.hourly({ resumo: { matriz_horaria, indicadores_historicos_coletados_em } }, now);
const chart = day(matrix);
assert.deepEqual([chart.columns[0].hour, chart.columns.at(-1).hour, chart.columns.length], [8, 19, 12]);
assert.deepEqual([chart.answered, chart.missed, chart.peak], [26, 11, 21]);
assert.equal(day(matrix, '2026-12-21T18:00:00-03:00'), null, 'matriz de ontem não entra com o título "hoje"');
assert.equal(day([]), null);
assert.equal(day(undefined), null);
assert.equal(day([{ horario: '08:00 - 09:00', atendidas: 0, nao_atendidas: 0 }]), null);
assert.equal(tv.hourly(null, now), null);
const markup = tv.hourlyMarkup(chart);
assert.match(markup, /<h3>37 conversas abertas hoje<\/h3>[\s\S]*26 atendidas[\s\S]*11 não atendidas/);
assert.match(tv.hourlyMarkup(day([{ horario: '08:00 - 09:00', atendidas: 1, nao_atendidas: 0 }])),
    /1 conversa aberta hoje[\s\S]*1 atendida<[\s\S]*0 não atendidas</);
assert.match(markup, /title="10h: 13 atendidas e 8 não atendidas"/);
assert.match(markup, /title="19h: 1 atendida e 0 não atendidas"/);
assert.match(markup, /<b>15<\/b>\s*<div class="ss-hourly__stack" style="--ss-share:0\.7143">/, 'altura da coluna: total da hora sobre o maior total');
assert.equal((markup.match(/ss-hourly__bar--missed/g) || []).length, 2, 'valor zero não desenha barra');
// Quantas são de cada cor: cinza em cima e azul embaixo, como na coluna.
const parts = [...markup.matchAll(/<div class="ss-hourly__parts">(.*?)<\/div>/g)].map(match => match[1].replace(/<[^>]+>/g, ' ').trim().split(/\s+/).map(Number));
assert.deepEqual(parts, [[3, 12], [8, 13]], 'com uma cor só, vale o total acima da coluna');

// O gráfico só entra na sobra do grupo menor; sem espaço, sai para os atendentes.
const parent = { querySelector: () => parent.chart ?? null };
const column = height => ({
    clientHeight: height, parentElement: parent,
    append(node) { node.parentElement = this; parent.chart = node; },
});
const panel = offsetHeight => ({ offsetHeight });
global.document = { createElement: () => ({ remove() { parent.chart = null; } }) };
const columns = [column(890), column(890)];
tv.placeHourly(columns, [panel(890), panel(430)], chart);
assert.equal(parent.chart.parentElement, columns[1]);
assert.equal(parent.chart.className, 'ss-hourly');
tv.placeHourly(columns, [panel(430), panel(890)], chart);
assert.equal(parent.chart.parentElement, columns[0], 'acompanha o grupo menor');
tv.placeHourly(columns, [panel(890), panel(700)], chart);
assert.equal(parent.chart, null, '190 px não comportam o gráfico');
tv.placeHourly(columns, [panel(890), panel(430)], null);
assert.equal(parent.chart, null);
tv.placeHourly([], [], chart);

// Nome inteiro: reduz a letra até caber e respeita o mínimo.
const fit = needed => {
    const size = { value: 28 };
    const list = {
        style: { removeProperty() { size.value = 28; }, setProperty: (_, value) => { size.value = parseFloat(value); } },
        querySelectorAll: () => [{ clientWidth: 230, get scrollWidth() { return Math.max(230, Math.ceil(needed * size.value / 28)); } }],
    };
    global.getComputedStyle = () => ({ fontSize: size.value + 'px' });
    tv.fitNames(list);
    return size.value;
};
assert.equal(fit(200), 28);
assert.ok(fit(280) < 24 && fit(280) >= 22);
assert.equal(fit(2000), 13);

// No navegador o módulo usa a escala já carregada, sem require.
const browser = vm.createContext({ G4FlexEscala: { durationMinutes: () => 90 } });
vm.runInContext(fs.readFileSync(path.join(__dirname, 'g4flex_tv.js'), 'utf8'), browser);
assert.equal(vm.runInContext("G4FlexTv.shortTime('x')", browser), '1h30');

// O painel usa os dois arquivos e os dados que já recebe.
const source = fs.readFileSync(path.join(__dirname, '..', 'main.py'), 'utf8');
for (const name of ['g4flex_tv.css', 'g4flex_tv.js']) assert.ok(source.includes(`"${name}"`), name + ' precisa ser carregado');
assert.doesNotMatch(fs.readFileSync(path.join(__dirname, 'g4flex_tv.js'), 'utf8'), /fetch\(|XMLHttpRequest|WebSocket/);

// Celular: filtros recolhidos em um botão, e o CSS e o cálculo dos cards falando da mesma tela.
const phone = source.match(/ssPageScrolls=window\.matchMedia\('([^']+)'\)/)[1];
assert.ok(fs.readFileSync(path.join(__dirname, 'g4flex_tv.css'), 'utf8').includes(`@media ${phone} {`), 'g4flex_tv.css e main.py precisam usar a mesma regra de celular');
assert.match(source, /<button type="button" class="ss-toolbar-toggle" aria-expanded="false">/);

console.log('OK: tempos, volta da pausa, coleta parada, indicadores, gráfico do dia, espaço, nomes e celular do painel G4Flex.');
