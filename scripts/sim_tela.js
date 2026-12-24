/* Tela do SIM e alerta de nova entrega (ver docs/PAINEL_SIM.md).
   Desenha o retrato que o servidor do painel envia (sim_painel.py) e as entregas que o robô avisa.
   Não faz requisições de dados; só carrega o mascote animado, de static/. */
const SimTela = (() => {
    'use strict';

    // ---------- dados ----------
    const tipos = {
        P: { um: 'Prefeitura', varios: 'Prefeituras', falta: 'a Prefeitura' },
        C: { um: 'Câmara', varios: 'Câmaras', falta: 'a Câmara' },
        I: { um: 'Previdência', varios: 'Previdências', falta: 'a Previdência' },
        O: { um: 'Outra entidade', varios: 'Outras', falta: 'outra entidade' },
    };
    // Mesmas regras de sim_painel.py; o teste compara as duas.
    const regras = [
        ['I', /\bprev|seguridade|aposentad|\binst\w* (d\w+ )?serv|\bipm\w*\b|\brpps\b|\bfmp\b/],
        ['C', /\bcamara\b|legislativo|vereador/],
        ['P', /prefeitura|^municipio\b|governo municipal|executivo/],
    ];
    const grafias = { itapage: 'itapaje', 'deputado irapuan pinheiro': 'dep irapuan pinheiro' };
    const meses = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];

    const diasFinais = 3;
    const porPagina = 16;
    const segundosPorPagina = 8;
    const segundosAberto = 30;
    const recentes = 5;
    // A leitura do servidor é a cada minuto: até 5 min é normal, 15 min é parada.
    const atrasada = 5 * 60e3;
    const parada = 15 * 60e3;
    // O robô avisa antes de a leitura do servidor mostrar a entrega. Passado este tempo sem ela aparecer, vale a leitura.
    const confianca = 10 * 60e3;

    const zona = { timeZone: 'America/Fortaleza' };
    const formatoDia = new Intl.DateTimeFormat('en-CA', { ...zona, year: 'numeric', month: '2-digit', day: '2-digit' });
    const formatoHora = new Intl.DateTimeFormat('pt-BR', { ...zona, hour: '2-digit', minute: '2-digit' });

    const dia = instante => formatoDia.format(instante);
    const hora = instante => formatoHora.format(instante);
    const curta = data => `${data.slice(8)}/${data.slice(5, 7)}`;
    const dois = n => String(n).padStart(2, '0');
    const entre = (de, ate) => Math.round((Date.parse(`${ate}T12:00Z`) - Date.parse(`${de}T12:00Z`)) / 864e5);

    const semAcento = texto => String(texto ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '')
        .toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
    const tipoDe = texto => regras.find(([, padrao]) => padrao.test(semAcento(texto)))?.[0] ?? 'O';
    const escapa = texto => String(texto ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
    const lista = itens => itens.length < 2 ? itens.join('') : `${itens.slice(0, -1).join(', ')} e ${itens.at(-1)}`;

    // "P1C0" é a prefeitura que já enviou e a câmara que falta.
    const entidades = texto => Array.from(String(texto).matchAll(/([PCIO])([01])/g), ([, tipo, ok]) => ({ tipo, ok: ok === '1' }));

    // Cor do município: x não acompanhado, n sem envio, m em parte, c completo.
    function situacao(itens) {
        if (!itens?.length) return 'x';
        const feitos = itens.filter(item => item.ok).length;
        return feitos === itens.length ? 'c' : feitos ? 'm' : 'n';
    }

    function andamento(itens) {
        const total = itens.length, feitos = itens.filter(item => item.ok).length;
        if (total === 1) return feitos ? 'Já enviou' : 'Ainda não enviou';
        if (!feitos) return `Nenhuma das ${total} entidades enviou`;
        if (feitos === total) return `As ${total} entidades já enviaram`;
        return `${feitos} de ${total} entidades já ${feitos === 1 ? 'enviou' : 'enviaram'}`;
    }

    function resumo(municipios) {
        const conta = { total: 0, feitos: 0, c: 0, m: 0, n: 0, tipos: {} };
        for (const itens of municipios.values()) {
            conta[situacao(itens)] += 1;
            for (const { tipo, ok } of itens) {
                const t = conta.tipos[tipo] ??= { total: 0, feitos: 0 };
                t.total += 1; conta.total += 1;
                if (ok) { t.feitos += 1; conta.feitos += 1; }
            }
        }
        conta.faltam = conta.total - conta.feitos;
        return conta;
    }

    // A remessa de um mês vence no mês seguinte.
    function prazo({ ano, mes }, diaDoPrazo, agora) {
        const [a, m] = mes === 12 ? [ano + 1, 1] : [ano, mes + 1];
        const ultimo = new Date(Date.UTC(a, m, 0)).getUTCDate();
        const data = `${a}-${dois(m)}-${dois(Math.min(diaDoPrazo, ultimo))}`;
        const dias = entre(dia(agora), data);
        if (dias < 0) return { dias, final: true, titulo: 'Encerrado', detalhe: `o prazo era ${curta(data)}` };
        if (dias === 0) return { dias, final: true, titulo: 'Hoje', detalhe: `é o último dia, ${curta(data)}` };
        return { dias, final: dias <= diasFinais, titulo: dias === 1 ? '1 dia' : `${dias} dias`, detalhe: `até o prazo, ${curta(data)}` };
    }

    function quando(instante, temHora, agora) {
        const dias = entre(dia(instante), dia(agora));
        const nome = dias === 0 ? 'hoje' : dias === 1 ? 'ontem' : curta(dia(instante));
        return temHora ? `${nome}, ${hora(instante)}` : nome;
    }

    // "às 10:52" no mesmo dia; em outro, "ontem às 16:23".
    function momento(instante, agora) {
        const texto = quando(instante, true, agora).replace(', ', ' às ');
        return texto.replace(/^hoje /, '');
    }

    function frescor(lido, agora) {
        const idade = agora - lido;
        if (idade <= atrasada) return { nivel: 'live', texto: `Ao vivo, atualizado às ${hora(lido)}` };
        const desde = dia(lido) === dia(agora) ? hora(lido) : `${curta(dia(lido))} às ${hora(lido)}`;
        return idade <= parada
            ? { nivel: 'delayed', texto: `Última leitura às ${desde}` }
            : { nivel: 'stopped', texto: `Parado desde ${desde}` };
    }

    // ---------- mapa ----------
    // O arquivo guarda centésimos, em números inteiros e relativos, para ficar leve.
    function abreMapa(mapa) {
        const formas = new Map(), porNome = new Map();
        for (const [codigo, [nome, desenho]] of Object.entries(mapa.municipios)) {
            formas.set(codigo, { nome, d: desenho.replace(/-?\d+/g, n => n / 100) });
            porNome.set(semAcento(nome), codigo);
        }
        return { formas, rotulos: Object.entries(mapa.rotulos ?? {}), codigo: nome => porNome.get(grafias[semAcento(nome)] ?? semAcento(nome)) ?? '' };
    }

    // ---------- o que a TV sabe ----------
    function criaDados({ mapa, diaDoPrazo = 30, automatica = true, retrato = null }) {
        const { formas, codigo } = mapa;
        let atual = null, avisos = [];
        const nomeDe = c => formas.get(c)?.nome ?? atual?.nomes?.[c] ?? 'Município';

        function receber(novo) {
            if (!novo?.municipios || (atual && novo.lido < atual.lido)) return false;
            if (atual && (atual.ano !== novo.ano || atual.mes !== novo.mes)) avisos = [];
            atual = novo;
            return true;
        }
        receber(retrato);

        // Entrega avisada pelo robô: { id, municipio, orgao, em }. Só vale para a competência em aberto.
        function avisar({ id, municipio, orgao, em }) {
            const aviso = { id, codigo: codigo(municipio), municipio, tipo: tipoDe(orgao), em };
            if (!avisos.some(outro => outro.id === id)) avisos.push(aviso);
            avisos = avisos.sort((a, b) => b.em - a.em).slice(0, 400);
            return aviso;
        }

        function municipios() {
            const estado = new Map(Object.entries(atual?.municipios ?? {}).map(([c, texto]) => [c, entidades(texto)]));
            if (!automatica) return estado;
            for (const { codigo: c, tipo, em } of avisos) {
                const iguais = estado.get(c)?.filter(item => item.tipo === tipo) ?? [];
                // Com duas entidades do mesmo tipo, a leitura do servidor pode já ter marcado esta: só vale o aviso mais novo que ela.
                const tolera = iguais.length > 1 ? 0 : confianca;
                const pendente = iguais.find(item => !item.ok);
                if (pendente && atual.lido * 1000 < em + tolera) pendente.ok = true;
            }
            return estado;
        }

        function ultimas(agora = Date.now(), quantas = recentes) {
            const inicio = atual && automatica ? Date.parse(`${dia(agora).slice(0, 8)}01T00:00-03:00`) : Infinity;
            const vistas = new Set(), todas = [
                ...avisos.filter(a => a.em >= inicio).map(a => ({ ...a, temHora: true, nome: a.codigo ? nomeDe(a.codigo) : a.municipio })),
                ...(atual?.entregas ?? []).map(([c, tipo, s, temHora]) => ({ codigo: c, tipo, em: s * 1000, temHora: Boolean(temHora), nome: nomeDe(c) })),
            ];
            return todas.filter(({ nome, tipo }) => !vistas.has(nome + tipo) && vistas.add(nome + tipo))
                .sort((a, b) => b.em - a.em).slice(0, quantas);
        }

        function pendentes(estado) {
            return [...estado].flatMap(([c, itens]) => {
                const faltam = itens.filter(item => !item.ok).map(item => tipos[item.tipo].um);
                return faltam.length ? [{ codigo: c, nome: nomeDe(c), situacao: situacao(itens), faltam: lista(faltam) }] : [];
            }).sort((a, b) => a.nome.localeCompare(b.nome, 'pt-BR'));
        }

        return {
            receber, avisar, municipios, ultimas, pendentes, codigo, nomeDe,
            get retrato() { return atual; },
            prazo: agora => atual && prazo(atual, diaDoPrazo, agora),
            titulo: () => atual ? `Entregas do SIM · ${meses[atual.mes - 1]} de ${atual.ano}` : 'Entregas do SIM',
        };
    }

    // ---------- tela ----------
    const largura = 1920, altura = 1032, ladoDoMapa = 1010, escala = .945, dx = 14, dy = 62;
    let quantas = 0;

    const amostra = (classe, meio) => `<svg viewBox="0 0 30 30" aria-hidden="true"><rect x="1" y="1" width="28" height="28" rx="6" class="sim-${classe}"${classe === 'm' ? ` fill="url(#${meio})"` : ''}/></svg>`;

    // Uma tela completa dentro de `lugar`. O painel usa uma; o alerta monta a dele por cima, em qualquer painel.
    function criaTela(lugar, dados, mapa) {
        const id = `sim-meio-${++quantas}`;
        const raiz = document.createElement('div');
        raiz.className = 'sim-tela';
        raiz.innerHTML = `<div class="sim-quadro">
            <section class="sim-mapa">
                <svg class="sim-estado" viewBox="0 0 ${ladoDoMapa} ${altura}" role="img" aria-label="Mapa do Ceará com a situação de cada município">
                    <defs>${['', '-final'].map(fim => `<pattern id="${id}${fim}" patternUnits="userSpaceOnUse" width="12" height="12" patternTransform="rotate(45)"><rect width="12" height="12" class="sim-listra-fundo${fim}"/><rect width="6" height="12" class="sim-listra"/></pattern>`).join('')}</defs>
                    <g transform="translate(${dx} ${dy}) scale(${escala})">
                        <g class="sim-contorno">${[...mapa.formas.values()].map(({ d }) => `<path d="${d}"/>`).join('')}</g>
                        ${[...mapa.formas].map(([c, { d }]) => `<path class="sim-x" data-codigo="${c}" d="${d}"/>`).join('')}
                        <g class="sim-nomes">${mapa.rotulos.map(([c, [x, y, letra, linhas]]) => `<text data-nome="${c}" x="${x}" y="${y}" font-size="${letra}">${linhas.map((texto, i) => `<tspan x="${x}" dy="${((i ? 1.06 : .36 - .53 * (linhas.length - 1)) * letra).toFixed(1)}">${escapa(texto)}</tspan>`).join('')}</text>`).join('')}</g>
                    </g>
                    <g class="sim-aviso"></g>
                </svg>
                <div class="sim-mar"><strong class="sim-placar"></strong><p></p><div class="sim-total"><i></i></div></div>
                <div class="sim-prazo"></div>
                <div class="sim-legenda"></div>
            </section>
            <section class="sim-listas"></section>
            <div class="sim-dica" hidden></div>
        </div>`;
        lugar.appendChild(raiz);
        const um = seletor => raiz.querySelector(seletor);
        const quadro = um('.sim-quadro'), formas = new Map([...raiz.querySelectorAll('[data-codigo]')].map(el => [el.dataset.codigo, el]));
        const nomes = new Map([...raiz.querySelectorAll('[data-nome]')].map(el => [el.dataset.nome, el]));
        let pagina = 0, paginas = 1, u = 1, W = largura, H = altura, aberto = '';

        // A tela é desenhada em 1920 × 1032 e ampliada ou reduzida para a TV; o que sobra vai para as listas.
        // No celular ela vira uma página que rola; o alerta, que não rola, só muda de formato com o aparelho em pé.
        function medir(rola = true) {
            const w = raiz.clientWidth, h = raiz.clientHeight;
            if (!w || !h) return;
            const fone = w <= 720 || (rola && w <= 1000 && h <= 500);
            raiz.classList.toggle('sim-fone', fone);
            u = fone ? 1 : Math.min(w / largura, h / altura); W = w / u; H = h / u;
            quadro.style.cssText = fone ? '' : `width:${W}px;height:${H}px;transform:scale(${u})`;
        }

        function desenhaAviso(ultima) {
            const aviso = um('.sim-aviso'), forma = mapa.formas.get(ultima?.codigo);
            aviso.replaceChildren();
            for (const el of nomes.values()) el.classList.remove('sim-dobrado');
            if (!forma) return;
            aviso.innerHTML = `<path d="${forma.d}" transform="translate(${dx} ${dy}) scale(${escala})"/><text>${escapa(forma.nome)}</text>`;
            const c = aviso.firstChild.getBBox(), nome = aviso.lastChild, w = nome.getComputedTextLength();
            const meio = (c.x + c.width / 2) * escala + dx, abaixo = (c.y + c.height / 2) * escala + dy > 470;
            nome.setAttribute('x', Math.min(Math.max(meio - w / 2, 12), ladoDoMapa - 12 - w));
            nome.setAttribute('y', abaixo ? (c.y + c.height) * escala + dy + 28 : c.y * escala + dy - 12);
            // O nome em destaque substitui o pequeno, e quem ficaria por baixo dele sai.
            const n = nome.getBoundingClientRect();
            const some = [...nomes].filter(([codigo, el]) => {
                const r = el.getBoundingClientRect();
                return codigo === ultima.codigo || (r.width && r.left < n.right && r.right > n.left && r.top < n.bottom && r.bottom > n.top);
            });
            for (const [, el] of some) el.classList.add('sim-dobrado');
        }

        function desenhar({ municipios, ultimas, agora = Date.now() }) {
            const conta = resumo(municipios), limite = dados.prazo(agora);
            const final = Boolean(limite?.final && conta.faltam);
            raiz.classList.toggle('sim-final', final);
            raiz.classList.toggle('sim-vazia', !conta.total);
            for (const [codigo, el] of formas) {
                const s = situacao(municipios.get(codigo));
                el.setAttribute('class', `sim-${s}`);
                if (s === 'm') el.setAttribute('fill', `url(#${id}${final ? '-final' : ''})`); else el.removeAttribute('fill');
                nomes.get(codigo)?.setAttribute('class', `sim-nome-${s}`);
            }
            if (!municipios.has(aberto)) aberto = '';
            desenhaAviso(aberto ? { codigo: aberto } : ultimas[0]);
            if (!conta.total) {
                um('.sim-listas').innerHTML = '<p class="sim-espera">Buscando as entregas no SIM…</p>';
                return;
            }
            const meio = `${id}${final ? '-final' : ''}`, por = n => `${(100 * n).toFixed(2)}%`;
            um('.sim-placar').textContent = final ? conta.faltam : conta.feitos;
            um('.sim-mar p').innerHTML = `de ${conta.total} entidades<br>${final ? 'ainda faltam' : 'já enviaram'}`;
            um('.sim-total i').style.width = por(conta.feitos / conta.total);
            um('.sim-prazo').innerHTML = `<strong>${limite.titulo}</strong>${limite.detalhe}`;
            um('.sim-legenda').innerHTML = `<h2>${municipios.size} municípios</h2>`
                + [['c', conta.c === 1 ? 'completo' : 'completos'], ['m', 'em parte'], ['n', 'sem envio']]
                    .map(([classe, rotulo]) => `${amostra(classe, meio)}<div><b>${conta[classe]}</b> ${rotulo}</div>`).join('')
                + `${amostra('x')}<div class="sim-fraca"><b>${mapa.formas.size - [...municipios.keys()].filter(c => mapa.formas.has(c)).length}</b> não acompanhados</div>`;

            const existentes = Object.keys(tipos).filter(t => conta.tipos[t]);
            const porTipo = `<div class="sim-tipos" style="--tipos:${existentes.length}">${existentes.map(t => {
                const { total, feitos } = conta.tipos[t];
                return `<div><h3>${tipos[t].varios}</h3><p><b>${feitos}</b>de ${total}</p><div class="sim-barra"><i style="width:${por(feitos / total)}"></i></div></div>`;
            }).join('')}</div>`;
            const chegaram = `<div class="sim-bloco sim-chegaram"><header><h2>Últimas entregas</h2></header>${ultimas.length
                ? `<ul>${ultimas.map(e => `<li data-codigo="${e.codigo}"><b>${escapa(e.nome)}</b><span>${tipos[e.tipo].um}</span><time>${quando(e.em, e.temHora, agora)}</time></li>`).join('')}</ul>`
                : '<p>As próximas entregas aparecem aqui assim que o robô avisar.</p>'}</div>`;
            const pendentes = dados.pendentes(municipios);
            paginas = Math.max(1, Math.ceil(pendentes.length / porPagina)); pagina %= paginas;
            const visiveis = raiz.classList.contains('sim-fone') ? pendentes : pendentes.slice(pagina * porPagina, (pagina + 1) * porPagina);
            const linhas = Math.min(porPagina / 2, Math.ceil(pendentes.length / 2));
            const faltam = `<div class="sim-bloco sim-faltam"><header><h2>Quem ainda não enviou</h2>${conta.faltam
                ? `<span>${conta.faltam === 1 ? '1 entidade' : `${conta.faltam} entidades`}${paginas > 1 ? `<i>, página ${pagina + 1} de ${paginas}</i>` : ''}</span>` : ''}</header>${conta.faltam
                ? `<ul style="--linhas:${linhas}">${visiveis.map(p => `<li data-codigo="${p.codigo}">${amostra(p.situacao, meio)}<div><b>${escapa(p.nome)}</b><span>${p.faltam}</span></div></li>`).join('')}</ul>`
                : `<p class="sim-tudo">Todas as ${conta.total} entidades já enviaram.</p>`}</div>`;
            um('.sim-listas').innerHTML = porTipo + (aberto ? desenhaAberto(municipios.get(aberto), agora) : final ? faltam + chegaram : chegaram + faltam);
        }

        // O município em que alguém clicou ocupa o lugar das listas, com o que cada entidade dele já fez.
        function desenhaAberto(itens, agora) {
            const datadas = dados.ultimas(agora, Infinity).filter(e => e.codigo === aberto);
            return `<div class="sim-bloco sim-aberto"><header><h2>${escapa(dados.nomeDe(aberto))}</h2><button type="button" data-fechar>Voltar às listas</button></header>
                <p>${andamento(itens)}</p><ul>${itens.map(({ tipo, ok }) => {
                    const envio = ok && itens.filter(item => item.tipo === tipo).length === 1 && datadas.find(e => e.tipo === tipo);
                    return `<li class="${ok ? 'sim-feito' : ''}">${amostra(ok ? 'c' : 'n')}<b>${tipos[tipo].um}</b><span>${ok ? 'Enviou' : 'Ainda não enviou'}</span><time>${envio ? quando(envio.em, envio.temHora, agora) : ''}</time></li>`;
                }).join('')}</ul></div>`;
        }

        // Nome e andamento junto do mouse; serve também para quem é pequeno demais para ter o nome no mapa.
        function dica(codigo, x = 0, y = 0) {
            const caixa = um('.sim-dica'), itens = codigo && dados.municipios().get(codigo);
            caixa.hidden = !codigo;
            if (!codigo) return;
            caixa.innerHTML = `<b>${escapa(dados.nomeDe(codigo))}</b>${itens ? andamento(itens) : 'Não acompanhado'}`;
            const q = quadro.getBoundingClientRect(), esquerda = (x - q.left) / u + 20, topo = (y - q.top) / u + 22;
            caixa.style.left = `${Math.min(esquerda, W - caixa.offsetWidth - 12)}px`;
            caixa.style.top = `${topo + caixa.offsetHeight > H - 12 ? topo - caixa.offsetHeight - 40 : topo}px`;
        }

        return {
            raiz, um, medir, desenhar, dica,
            get aberto() { return aberto; }, set aberto(codigo) { aberto = codigo; },
            passar() { pagina += 1; return paginas > 1; },
            get pagina() { return pagina; }, set pagina(n) { pagina = n; },
            get medida() { return { u, W, H, fone: raiz.classList.contains('sim-fone') }; },
        };
    }

    // ---------- alerta de nova entrega ----------
    const lim = x => Math.min(1, Math.max(0, x));
    const faixa = (t, a, b) => lim((t - a) / (b - a));
    const sai = x => 1 - (1 - x) ** 4;
    const vai = x => x < .5 ? 4 * x ** 3 : 1 - (-2 * x + 2) ** 3 / 2;
    const salta = x => 1 + 2.2 * (x - 1) ** 3 + 1.2 * (x - 1) ** 2;
    const mistura = (a, b, x) => a + (b - a) * x;
    // Tempo da entrada e da saída, em segundos; o que passar disso é a cena parada, para dar tempo de ler.
    const entrada = 3.6, saida = 1.6, abertura = .4;

    /* O município é recortado do mapa, cresce na tela com o nome e volta para o lugar já com a cor nova.
       `quadro(t)` desenha qualquer instante, então a cena é a mesma na TV, na prévia e nos testes. */
    function criaCena(palco, dados, mapa, { aviso, segundos = 8, cobre = false, parado = false, pagina = 0, mascote, agora = Date.now() }) {
        const raiz = document.createElement('div');
        raiz.className = 'sim-cena';
        palco.appendChild(raiz);
        const tela = criaTela(raiz, dados, mapa);
        tela.um('.sim-mapa').ariaHidden = tela.um('.sim-listas').ariaHidden = 'true';
        tela.pagina = pagina; tela.medir(false);
        const { u, W, H, fone } = tela.medida;
        cobre ||= fone;                                      // no celular a tela de baixo pode estar rolada

        const depois = dados.municipios(), antes = new Map([...depois].map(([c, itens]) => [c, itens.map(item => ({ ...item }))]));
        const entregue = antes.get(aviso.codigo)?.findLast(item => item.tipo === aviso.tipo && item.ok);
        if (entregue) entregue.ok = false;
        const conta = resumo(depois), comDados = conta.total > 0;
        const ultimas = dados.ultimas(agora), semEsta = dados.ultimas(agora, recentes + 1)
            .filter(e => !(e.codigo === aviso.codigo && e.tipo === aviso.tipo)).slice(0, recentes);
        const estados = [{ municipios: antes, ultimas: semEsta, agora }, { municipios: depois, ultimas, agora }];
        const forma = mapa.formas.get(aviso.codigo), nome = forma?.nome ?? aviso.municipio;
        const faltam = (depois.get(aviso.codigo) ?? []).filter(item => !item.ok).map(item => tipos[item.tipo].falta);
        // Sem a entrega confirmada nos dados, a cena não afirma nada sobre o resto do município.
        const resto = !entregue ? '' : !faltam.length ? 'Município completo' : `${faltam.length > 1 ? 'Faltam' : 'Falta'} ${lista(faltam)}`;

        const camada = document.createElement('div');
        camada.className = 'sim-camada';
        camada.innerHTML = `<div class="sim-veu sim-veu-mapa"></div><div class="sim-veu sim-veu-listas"></div>
            ${forma ? `<svg class="sim-voo" aria-hidden="true"><path class="sim-furo" d="${forma.d}"/><path class="sim-sombra" d="${forma.d}"/><path class="sim-peca" d="${forma.d}" pathLength="100"/></svg>` : ''}
            <div class="sim-recado" role="alert">
                <h2><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="11"/><path d="M7 12.4l3.3 3.3L17 9"/></svg>Última entrega confirmada</h2>
                <h1>${escapa(nome)}</h1><p${aviso.tipo === 'O' && aviso.orgao ? ` class="sim-orgao">${escapa(aviso.orgao)}` : `>${tipos[aviso.tipo].um}`}<span>, ${momento(aviso.em, agora)}</span></p>
                <p class="sim-resto">${resto}</p>
            </div>
            ${comDados ? `<div class="sim-soma"><b></b><span>de ${conta.total} entidades já enviaram</span><div><i></i></div></div>` : ''}
            <div class="sim-mascote"></div>`;
        if (fone) camada.style.height = `${H}px`;            // só a parte visível, e não a página que rola
        tela.um('.sim-quadro').appendChild(camada);
        const no = seletor => camada.querySelector(seletor);
        const figura = mascote?.();
        if (figura) no('.sim-mascote').appendChild(figura);
        raiz.classList.toggle('sim-so-mapa', !comDados);

        tela.desenhar(estados[0]);
        const peca = no('.sim-peca'), sombra = no('.sim-sombra'), furo = no('.sim-furo');
        const caixa = peca && (() => { const b = peca.getBBox(); return { x: b.x + b.width / 2, y: b.y + b.height / 2, w: b.width, h: b.height }; })();
        // Onde o mapa está de fato na tela: no celular e em telas altas ele não ocupa o quadro inteiro.
        const base = (() => {
            const m = tela.um('.sim-estado').getBoundingClientRect(), q = tela.um('.sim-quadro').getBoundingClientRect();
            const k = Math.min(m.width / ladoDoMapa, m.height / altura) / u;
            const x = (m.left - q.left + m.width / 2) / u - k * ladoDoMapa / 2, y = (m.top - q.top + m.height / 2) / u - k * altura / 2;
            return { k: k * escala, x: x + k * dx, y: y + k * dy };
        })();
        const alvo = fone ? { x: W / 2, y: H * .25, w: W * .62, h: H * .32 } : { x: 486, y: H / 2 + 6, w: 700, h: Math.min(740, H - 292) };
        const grande = caixa && Math.min(alvo.w / caixa.w, alvo.h / caixa.h);

        // O nome ocupa a maior letra que couber, em até duas linhas.
        const titulo = no('h1');
        const cabe = letra => { titulo.style.fontSize = `${letra}px`; return titulo.scrollWidth <= titulo.clientWidth + 1 && titulo.offsetHeight <= letra * 2.2 && titulo.offsetHeight <= (fone ? 130 : 290); };
        for (let letra = fone ? 64 : 208; letra > 24 && !cabe(letra); letra -= fone ? 4 : 8);

        const total = Math.max(entrada + saida + 1, segundos) + (cobre ? 2 * abertura : 0);
        const fecha = total - saida - (cobre ? abertura : 0);
        const partes = [...camada.querySelectorAll('.sim-recado > *')];
        const some = ['.sim-mar', '.sim-prazo', '.sim-legenda'].map(tela.um);
        const chegou = entregue && ultimas[0]?.codigo === aviso.codigo && ultimas[0].tipo === aviso.tipo;
        let fase = 0;

        function quadro(t) {
            const e = parado ? entrada : t - (cobre ? abertura : 0);        // relógio da entrada
            const s = parado ? 0 : Math.max(0, t - fecha);                  // relógio da saída
            const nova = e >= 2.6 ? 1 : 0;                                  // com a cena fechada, a tela de baixo recebe a entrega
            if (nova !== fase) { fase = nova; tela.desenhar(estados[fase]); }
            raiz.style.opacity = cobre || parado ? faixa(t, 0, abertura) * (1 - faixa(t, total - abertura, total)) : 1;

            const corta = vai(faixa(e, 0, .75)), ergue = vai(faixa(e, .5, .8)), voa = faixa(e, .8, 1.95), volta = comDados && forma ? vai(faixa(s, .1, 1.15)) : 0;
            const ida = voa < 1 ? sai(voa) * (1 + .05 * Math.sin(Math.PI * voa)) : 1, x = ida * (1 - volta);
            no('.sim-veu-mapa').style.opacity = Math.max(.5 * corta, .84 * vai(faixa(e, .8, 1.45))) * (1 - (comDados ? vai(faixa(s, .5, 1.2)) : 0));
            no('.sim-veu-listas').style.opacity = comDados ? vai(faixa(e, .7, 1.3)) * (1 - vai(faixa(s, .4, 1.1))) : 1;
            const visivel = lim(1 - vai(faixa(e, .7, 1.1)) + (comDados ? vai(faixa(s, .7, 1.2)) : 0));
            for (const el of some) el.style.opacity = visivel;
            tela.um('.sim-aviso').style.opacity = lim(1 - corta + (comDados ? faixa(s, 1.15, 1.3) : 0));

            if (peca) {
                const px = caixa.x * base.k + base.x, py = caixa.y * base.k + base.y;
                const flutua = Math.sin((e - 1.95) * 1.25) * 5 * faixa(e, 1.95, 2.55) * (1 - volta);
                const k = Math.exp(mistura(Math.log(base.k * (1 + .16 * ergue * (1 - volta))), Math.log(grande), x));
                const cx = mistura(px, alvo.x, x), cy = mistura(py, alvo.y, x) + flutua;
                const em = (a, b) => `translate(${cx + a} ${cy + b}) scale(${k}) translate(${-caixa.x} ${-caixa.y})`;
                const pousou = comDados ? faixa(s, 1.2, 1.4) : 0, alt = (6 * ergue * (1 - volta) + 22 * x) * (fone ? .5 : 1);
                peca.setAttribute('transform', em(0, 0));
                peca.style.strokeWidth = mistura(fone ? 2 : 3.6, fone ? 4 : 9, x);
                peca.style.strokeDasharray = corta < 1 ? `${100 * corta + .001} 200` : 'none';
                peca.style.fillOpacity = faixa(e, .4, .8);
                peca.style.opacity = 1 - pousou;
                sombra.setAttribute('transform', em(alt * .55, alt));
                sombra.style.opacity = .55 * lim(ergue - volta * .6) * (1 - pousou);
                furo.setAttribute('transform', `translate(${base.x} ${base.y}) scale(${base.k})`);
                furo.style.opacity = faixa(e, .8, 1.15) * (1 - (comDados ? faixa(s, .9, 1.15) : 0));
            }

            const fora = vai(faixa(s, 0, .35)) * (comDados ? 1 : 0);
            partes.forEach((el, i) => {
                const p = sai(faixa(e, 1.4 + i * .14, 2.1 + i * .14));
                el.style.opacity = p * (1 - fora); el.style.transform = `translateY(${(1 - p) * 46}px)`;
            });
            if (comDados) {
                const p = sai(faixa(e, 1.95, 2.55)), soma = no('.sim-soma'), mais = entregue ? 1 : 0, cresce = parado ? 1 : vai(faixa(e, 2.85, 3.45));
                soma.style.opacity = p * (1 - fora); soma.style.transform = `translateY(${(1 - p) * 40}px)`;
                const n = soma.querySelector('b');
                n.textContent = conta.feitos - (parado || e >= 3.15 ? 0 : mais);
                n.style.transform = `scale(${1 + .09 * mais * Math.sin(Math.PI * faixa(e, 3.07, 3.55))})`;
                soma.querySelector('i').style.width = `${100 * (conta.feitos - mais + mais * cresce) / conta.total}%`;
            }
            const m = faixa(e, 1.7, 2.45), pulo = m < 1 ? salta(m) : 1, boneco = no('.sim-mascote');
            boneco.style.opacity = lim(m * 6) * (1 - fora);
            boneco.style.transform = `translateY(${(1 - pulo) * 128 + fora * 20}%) rotate(${(1 - pulo) * -14}deg)`;
            if (m > 0 && figura?.paused) figura.play?.().catch(() => {});

            // De volta à tela, a entrega entra no topo da lista.
            const linha = fase === 1 && chegou && tela.um('.sim-chegaram li');
            if (linha) { const p = parado ? 1 : sai(faixa(s, .95, 1.6)); linha.style.opacity = p; linha.style.transform = `translateX(${(1 - p) * 60}px)`; }
        }

        quadro(0);
        return { raiz, quadro, total, remover: () => { figura?.pause?.(); raiz.remove(); } };
    }

    // ---------- controle usado pelo painel ----------
    /* opcoes: { mapa, diaDoPrazo, automatica, retrato, mascote: { video, imagem, reserva } } */
    function criar(opcoes) {
        const mapa = abreMapa(opcoes.mapa), dados = criaDados({ ...opcoes, mapa });
        const reduzido = window.matchMedia('(prefers-reduced-motion: reduce)');
        let tela = null, observador = null, viraPagina = null, cena = null, video = '', volta = 0;

        const estado = () => { const agora = Date.now(); return { municipios: dados.municipios(), ultimas: dados.ultimas(agora), agora }; };
        const desenhar = () => tela?.desenhar(estado());

        // Clique em um município, no mapa ou nas listas. Sem ninguém por perto, a tela volta sozinha ao normal.
        function abrir(codigo) {
            clearTimeout(volta);
            if (!tela || (!codigo && !tela.aberto)) return;
            tela.aberto = codigo; desenhar();
            if (!tela.aberto) return;
            volta = setTimeout(abrir, segundosAberto * 1000, '');
            if (tela.medida.fone) tela.um('.sim-aberto').scrollIntoView({ block: 'center', behavior: reduzido.matches ? 'auto' : 'smooth' });
        }
        function ouvir(raiz) {
            raiz.addEventListener('click', ({ target }) => {
                const codigo = target.closest('[data-codigo]')?.dataset.codigo;
                tela.dica('');
                if (codigo) abrir(codigo === tela.aberto ? '' : codigo);
                else if (target.closest('[data-fechar], .sim-mapa')) abrir('');
            });
            raiz.addEventListener('pointermove', ({ target, pointerType, clientX, clientY }) => {
                const codigo = pointerType === 'mouse' && target.closest('.sim-estado [data-codigo]')?.dataset.codigo;
                tela.dica(codigo === tela.aberto ? '' : codigo, clientX, clientY);
            });
            raiz.addEventListener('pointerleave', () => tela.dica(''));
        }

        // O vídeo vem depois do primeiro painel. Sem ele (rede, navegador antigo), o alerta usa a imagem parada.
        async function buscarMascote() {
            const { video: endereco } = opcoes.mascote ?? {};
            if (video || !endereco || !document.createElement('video').canPlayType('video/webm; codecs="vp9"')) return;
            const resposta = await fetch(endereco, { signal: AbortSignal.timeout(30000) });
            if (resposta.ok) video = URL.createObjectURL(await resposta.blob());
        }

        function mascote() {
            const { imagem, reserva } = opcoes.mascote ?? {};
            const parada = () => {
                const img = new Image(); img.alt = '';
                img.onerror = () => { img.onerror = null; if (reserva) img.src = reserva; };
                img.src = imagem || reserva || '';
                return img;
            };
            if (!video || reduzido.matches) return imagem || reserva ? parada() : null;
            const filme = document.createElement('video');
            Object.assign(filme, { src: video, muted: true, loop: true, playsInline: true, preload: 'auto' });
            filme.onerror = () => { video = ''; filme.replaceWith(parada()); };
            return filme;
        }

        return {
            dados, buscarMascote,
            get temDados() { return Boolean(dados.retrato); },
            get emCena() { return Boolean(cena); },
            // Com um alerta ou um município aberto, o rodízio dos painéis espera.
            get ocupada() { return Boolean(cena || tela?.aberto); },
            montar(lugar) {
                if (tela) return;
                tela = criaTela(lugar, dados, mapa); ouvir(tela.raiz);
                const ajustar = () => { tela.medir(); desenhar(); };
                observador = new ResizeObserver(ajustar); observador.observe(tela.raiz);
                ajustar();
            },
            receber(retrato) { const mudou = dados.receber(retrato); if (mudou) desenhar(); return mudou; },
            avisar(entrega) { const aviso = dados.avisar(entrega); if (!cena) desenhar(); return aviso; },
            desenhar,
            // Na tela: as páginas de quem falta andam sozinhas. Fora dela, param onde estavam.
            mostrar(visivel) {
                clearInterval(viraPagina); viraPagina = null;
                if (!visivel) abrir('');
                if (!visivel || !tela) return;
                desenhar();
                viraPagina = setInterval(() => { if (!cena && !tela.aberto && tela.passar()) desenhar(); }, segundosPorPagina * 1000);
            },
            frescor: agora => dados.retrato ? frescor(dados.retrato.lido * 1000, agora) : { nivel: 'loading', texto: 'Buscando as entregas' },
            // Mostra o alerta sobre `palco` e avisa quando termina. `cobre`: outro painel está na tela.
            alertar(palco, entrega, { segundos, cobre, aoTerminar }) {
                abrir(''); tela?.dica('');
                const aviso = { ...dados.avisar(entrega), orgao: entrega.orgao };
                const nova = criaCena(palco, dados, mapa, { aviso, segundos, cobre: cobre || !dados.retrato || tela?.medida.fone, parado: reduzido.matches, pagina: tela?.pagina ?? 0, mascote });
                cena = nova; desenhar();
                const inicio = performance.now();
                let quadros = 0;
                const encerrar = () => {
                    if (cena !== nova) return;
                    cancelAnimationFrame(quadros); clearTimeout(limite);
                    cena = null; nova.remover(); aoTerminar?.();
                };
                // Com a aba escondida o navegador não desenha; o tempo do alerta corre mesmo assim.
                const limite = setTimeout(encerrar, nova.total * 1000 + 400);
                const roda = () => {
                    const t = (performance.now() - inicio) / 1000;
                    if (t >= nova.total) return encerrar();
                    try { nova.quadro(t); } catch (erro) { console.error('[Alerta do SIM]', erro); return encerrar(); }
                    quadros = requestAnimationFrame(roda);
                };
                quadros = requestAnimationFrame(roda);
                return { encerrar };
            },
        };
    }

    return { criar, criaDados, criaTela, criaCena, abreMapa, tipoDe, entidades, situacao, andamento, resumo, prazo, quando, frescor };
})();

if (typeof module !== 'undefined' && module.exports) module.exports = SimTela;
