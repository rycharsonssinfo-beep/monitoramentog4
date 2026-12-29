// Regras da tela do SIM: contagem, prazo, entregas do robô e texto. O desenho é conferido no navegador (docs/PAINEL_SIM.md).
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const Sim = require('./sim_tela.js');
const ler = nome => fs.readFileSync(path.join(__dirname, nome), 'utf8');
const mapa = Sim.abreMapa(JSON.parse(ler('assets/mapa_ceara.json')));
const seg = iso => Date.parse(iso) / 1000;

assert.equal(mapa.formas.size, 184);
assert.equal(mapa.codigo('ORÓS'), '2309508');
assert.equal(mapa.codigo('Deputado Irapuan Pinheiro'), mapa.codigo('Dep. Irapuan Pinheiro'));

// As regras de tipo são as mesmas de sim_painel.py.
const regras = (texto, padrao) => [...texto.matchAll(padrao)].map(([, tipo, regra]) => [tipo, regra]);
assert.deepEqual(
    regras(ler('sim_tela.js'), /\['([PCI])', \/(.+)\/\],/g),
    regras(ler('../sim_painel.py'), /\("([PCI])", r"(.+)"\),/g));
assert.equal(Sim.tipoDe('INSTITUTO DE PREVIDÊNCIA DO MUNICÍPIO DE ACARAPE'), 'I');
assert.equal(Sim.tipoDe('CÂMARA MUNICIPAL DE BARBALHA'), 'C');

// Nome no mapa: dentro da área do mapa, com o mesmo texto do município.
for (const [codigo, [x, y, letra, linhas]] of mapa.rotulos) {
    assert.equal(linhas.join(' '), mapa.formas.get(codigo).nome);
    assert.ok(x > 0 && x < 825 && y > 0 && y < 1000 && letra >= 10);
}
assert.ok(mapa.rotulos.length > 130);
assert.equal(Sim.andamento(Sim.entidades('P1')), 'Já enviou');
assert.equal(Sim.andamento(Sim.entidades('P0C0')), 'Nenhuma das 2 entidades enviou');
assert.equal(Sim.andamento(Sim.entidades('P1C0I0')), '1 de 3 entidades já enviou');
assert.equal(Sim.andamento(Sim.entidades('P1C1I0')), '2 de 3 entidades já enviaram');
assert.equal(Sim.andamento(Sim.entidades('P1C1')), 'As 2 entidades já enviaram');

const oros = '2309508', ico = mapa.codigo('Icó'), sobral = mapa.codigo('Sobral');
const lido = seg('2026-12-24T10:36:00-03:00');
const retrato = { ano: 2026, mes: 11, lido, municipios: { [oros]: 'P1C0', [ico]: 'P0', [sobral]: 'P1C1I1' }, entregas: [[sobral, 'P', seg('2026-12-23T16:23:00-03:00'), 1]], nomes: {} };
const agora = Date.parse('2026-12-24T10:40:00-03:00');
const cria = extra => Sim.criaDados({ mapa, retrato, ...extra });

const dados = cria();
let conta = Sim.resumo(dados.municipios());
assert.deepEqual([conta.total, conta.feitos, conta.c, conta.m, conta.n], [6, 4, 1, 1, 1]);
assert.equal(dados.titulo(), 'Entregas do SIM · novembro de 2026');
assert.deepEqual(dados.pendentes(dados.municipios()).map(p => `${p.nome}: ${p.faltam}`), ['Icó: Prefeitura', 'Orós: Câmara']);

// O robô avisa antes da leitura do servidor: a entrega já conta, uma vez só, e vai para o topo da lista.
const aviso = { id: 'e1', municipio: 'Orós', orgao: 'CAMARA MUNICIPAL DE OROS', em: Date.parse('2026-12-24T10:39:00-03:00') };
dados.avisar(aviso); dados.avisar(aviso);
conta = Sim.resumo(dados.municipios());
assert.deepEqual([conta.feitos, conta.c, conta.m], [5, 2, 0]);
assert.deepEqual(dados.ultimas(agora).map(e => e.nome), ['Orós', 'Sobral']);
// Dez minutos depois, sem a Consulta TCE confirmar, vale a leitura.
assert.ok(dados.receber({ ...retrato, lido: lido + 1200 }));
assert.equal(Sim.resumo(dados.municipios()).feitos, 4);
assert.equal(dados.receber(retrato), false, 'leitura mais velha não volta atrás');
// Com competência manual, o que o robô vê é de outro mês.
const manual = cria({ automatica: false }); manual.avisar(aviso);
assert.equal(Sim.resumo(manual.municipios()).feitos, 4);
// Lista feita à mão: os avisos do robô valem até a próxima leitura, e cabem todos.
const pelaBase = cria();
[...mapa.formas.values()].slice(0, 60).forEach(({ nome }, i) => pelaBase.avisar({ id: `m${i}`, municipio: nome, orgao: 'PREFEITURA', em: agora + i }));
pelaBase.avisar(aviso);
assert.equal(Sim.resumo(pelaBase.municipios()).feitos, 5);

// Só contabilidade: conta apenas as entidades do grupo, e volta a contar todas quando desligado.
const comGrupo = cria({ grupo: [`${oros}P`, `${sobral}PC`] });
assert.equal(comGrupo.temGrupo, true);
assert.equal(Sim.resumo(comGrupo.municipios()).total, 6);
comGrupo.soGrupo = true;
assert.deepEqual([Sim.resumo(comGrupo.municipios()).total, comGrupo.municipios().size, comGrupo.pendentes(comGrupo.municipios()).length], [3, 2, 0]);
assert.equal(Sim.situacao(comGrupo.municipios().get(oros)), 'c');
assert.equal(Sim.situacao(comGrupo.municipios(false).get(oros)), 'm');
comGrupo.avisar({ id: 'g1', municipio: 'Icó', orgao: 'PREFEITURA MUNICIPAL DE ICÓ', em: agora });
comGrupo.avisar({ id: 'g2', municipio: 'Orós', orgao: 'CÂMARA MUNICIPAL DE ORÓS', em: agora });
assert.deepEqual(comGrupo.ultimas(agora).map(e => e.codigo), [sobral]);
assert.equal(comGrupo.ultimas(agora, false).length, 3);
comGrupo.soGrupo = false;
assert.equal(comGrupo.ultimas(agora).length, 3);
assert.equal(cria().temGrupo, false);
assert.equal(cria({ grupo: ['2300101P'] }).temGrupo, false);

// Entregas por dia: 14 dias, terminando hoje, no fuso do Ceará. Sem data em quase todas, não há gráfico.
const entrega = iso => ({ em: Date.parse(iso) });
const datadas = ['2026-12-24T00:10:00-03:00', '2026-12-23T23:50:00-03:00', '2026-12-23T08:00:00-03:00', '2026-12-08T08:00:00-03:00'].map(entrega);
const andar = Sim.ritmo(datadas, 4, agora);
assert.deepEqual([andar.dias.length, andar.dias[0].data, andar.dias.at(-1).data], [14, '2026-12-11', '2026-12-24']);
assert.deepEqual(andar.dias.slice(-2).map(d => d.quantas), [2, 1]);
assert.deepEqual([andar.hoje, andar.maior], [1, 2]);
assert.equal(Sim.ritmo(datadas, 5, agora), null, 'só 80% das entregas têm data');
assert.equal(Sim.ritmo([], 0, agora), null);

const limite = (iso, r = retrato) => { const { dias, titulo } = Sim.prazo(r, 30, Date.parse(iso)); return [dias, titulo]; };
assert.deepEqual(limite('2026-12-24T10:40:00-03:00'), [6, '6 dias']);
assert.deepEqual(limite('2026-12-29T23:59:00-03:00'), [1, '1 dia']);
assert.deepEqual(limite('2026-12-30T08:00:00-03:00'), [0, 'Hoje']);
assert.deepEqual(limite('2026-12-31T08:00:00-03:00'), [-1, 'Encerrado']);
assert.equal(Sim.prazo({ ano: 2027, mes: 1 }, 30, agora).detalhe, 'até o prazo, 28/02');

assert.equal(Sim.quando(Date.parse('2026-12-23T16:23:00-03:00'), true, agora), 'ontem, 16:23');
assert.equal(Sim.quando(Date.parse('2026-12-20T16:23:00-03:00'), false, agora), '20/12');
assert.equal(Sim.frescor(lido * 1000, agora).nivel, 'live');
assert.equal(Sim.frescor(lido * 1000, agora + 6 * 60e3).nivel, 'delayed');
assert.equal(Sim.frescor(lido * 1000, agora + 20 * 60e3).texto, 'Parado desde 10:36');
console.log('Tela do SIM: ok');
