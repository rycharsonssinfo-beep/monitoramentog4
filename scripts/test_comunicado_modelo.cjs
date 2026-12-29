const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const env = {};
vm.createContext(env);
vm.runInContext(fs.readFileSync(path.join(__dirname, 'comunicado_modelo.js'), 'utf8'), env);
const ler = texto => JSON.parse(JSON.stringify(env.comLerModelo(texto)));

assert.deepEqual(ler('**Evento** · Boa tarde, Suporte!\n**Data:** quinta-feira, 5 de novembro\n**Horário:** 17h\n**Local:** Google Meet\n\nCom o **Jorge**.\n\nSegundo parágrafo.\n\n**Contamos com todos!**'), {
    tipo: 'Evento', saudacao: 'Boa tarde, Suporte!',
    blocos: [{icone: 'Data', rotulo: 'Quinta-feira', valor: '5 de novembro'}, {icone: 'Horário', rotulo: 'Horário', valor: '17h'},
             {icone: 'Local', rotulo: 'Local', valor: 'Google Meet'}],
    corpo: 'Com o **Jorge**.\n\nSegundo parágrafo.', fechamento: 'Contamos com todos!',
});
assert.deepEqual(ler('**Recado**\r\n\r\nSó o texto.'), {tipo: 'Recado', saudacao: '', blocos: [], corpo: 'Só o texto.', fechamento: ''});
assert.deepEqual(ler('**Evento**\n**Data:** sábado, 2 de janeiro de 2027').blocos, [{icone: 'Data', rotulo: 'Sábado', valor: '2 de janeiro de 2027'}]);

// Comunicados anteriores à 3.65.0 seguem no formato antigo.
for (const antigo of ['Reunião às 17h.', '**Evento** hoje às 17h', '**Recado**\nTexto logo abaixo.', '', null]) assert.equal(env.comLerModelo(antigo), null);
assert.equal(env.comTextoHtml('<img onerror="x"> **ok**\n&'), '&lt;img onerror=&quot;x&quot;&gt; <strong>ok</strong><br>&amp;');
console.log('OK: modelos Evento e Recado, formato antigo e texto sem HTML.');
