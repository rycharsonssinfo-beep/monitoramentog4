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

    const porPagina = 28;            // quem falta, em duas colunas
    const segundosPorPagina = 8;
    const segundosAberto = 30;       // município aberto; quem falta fica até alguém fechar
    const segundosNoAnterior = 60;
    const semUso = 60e3;             // depois disso, a lista aberta não segura mais o rodízio dos painéis
    const recentes = 9;              // uma em destaque e oito na lista
    const diasNoGrafico = 14;
    // A leitura do servidor é a cada minuto: até 5 min é normal, 15 min é parada.
    const atrasada = 5 * 60e3;
    const parada = 15 * 60e3;
    // Robô: o sinal vem a cada poucos segundos, e a TV o consulta a cada 2 minutos.
    const semSinal = 5 * 60e3;
    const confirma = 150e3;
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

    // Entregas por dia. A API nem sempre diz quando a entidade enviou: sem data em quase todas, o gráfico enganaria.
    function ritmo(entregas, feitos, agora) {
        const conta = new Map(), hoje = dia(agora), meioDia = Date.parse(`${hoje}T12:00-03:00`);
        for (const { em } of entregas) conta.set(dia(em), (conta.get(dia(em)) ?? 0) + 1);
        const dias = Array.from({ length: diasNoGrafico }, (_, i) => dia(meioDia - (diasNoGrafico - 1 - i) * 864e5)).map(data => ({ data, quantas: conta.get(data) ?? 0 }));
        return feitos && entregas.length >= feitos * .9 ? { dias, hoje: conta.get(hoje) ?? 0, maior: Math.max(1, ...dias.map(d => d.quantas)) } : null;
    }

    // A remessa de um mês vence no mês seguinte.
    function prazo({ ano, mes }, diaDoPrazo, agora) {
        const [a, m] = mes === 12 ? [ano + 1, 1] : [ano, mes + 1];
        const ultimo = new Date(Date.UTC(a, m, 0)).getUTCDate();
        const data = `${a}-${dois(m)}-${dois(Math.min(diaDoPrazo, ultimo))}`;
        const dias = entre(dia(agora), data);
        if (dias < 0) return { dias, titulo: 'Encerrado', detalhe: `o prazo era ${curta(data)}` };
        if (dias === 0) return { dias, titulo: 'Hoje', detalhe: `é o último dia, ${curta(data)}` };
        return { dias, titulo: dias === 1 ? '1 dia' : `${dias} dias`, detalhe: `até o prazo, ${curta(data)}` };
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

    // "desde 17:34" no mesmo dia; em outro, "desde 28/12 às 17:34".
    const desde = (instante, agora) => `desde ${dia(instante) === dia(agora) ? '' : `${curta(dia(instante))} às `}${hora(instante)}`;

    /* O robô parou? `sinal` é a linha dele em sim_monitor_status; `semLogin`, quando a TV o viu pela primeira vez sem login.
       A TV consulta a cada 2 minutos: menos que isso ainda pode ser o robô abrindo ou entrando de novo. */
    function robo(sinal, semLogin, agora) {
        if (!sinal) return null;
        const visto = Date.parse(sinal.last_heartbeat), data = quando => Number.isFinite(quando) ? ` ${desde(quando, agora)}` : '';
        if (!(agora - visto <= semSinal) || /^(stopped|error|offline)$/i.test(sinal.status ?? ''))
            return { titulo: `Sem leitura${data(visto)}`, curto: `Robô parado${data(visto)}`, detalhe: sinal.status === 'sem_tce' ? 'O Tribunal de Contas não está respondendo.' : 'O robô do SIM parou.' };
        if (semLogin && agora - semLogin >= confirma)
            return { titulo: `Sem leitura${data(semLogin)}`, curto: `Robô sem login${data(semLogin)}`, detalhe: 'O robô do SIM está sem login na Consulta TCE.' };
        return null;
    }

    function frescor(lido, agora) {
        const idade = agora - lido;
        if (idade <= atrasada) return { nivel: 'live', texto: `Ao vivo, atualizado às ${hora(lido)}` };
        return idade <= parada
            ? { nivel: 'delayed', texto: `Última leitura às ${desde(lido, agora).slice(6)}` }
            : { nivel: 'stopped', texto: `Parado ${desde(lido, agora)}` };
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

    // ---------- competência ----------
    // As entregas de uma competência chegam a partir do dia 1º do mês seguinte.
    const abre = ({ ano, mes }) => Date.UTC(ano, mes, 1, 3);
    const ordem = r => r.ano * 12 + r.mes;
    const nomeDoMes = r => r ? `${meses[r.mes - 1]} de ${r.ano}` : '';

    /* De que mês é cada aviso do robô? Ele não diz. O TCE recebe as competências em ordem, então a entrega vale para a
       mais antiga em aberto: quem ainda devia o mês anterior entregou o mês anterior. `competencia` ('AAAA-MM'), quando vem, decide. */
    function separa(avisos, atual, anterior) {
        const meus = { atual: [], anterior: [] };
        const devendo = new Map(Object.entries(anterior?.municipios ?? {}).flatMap(([c, texto]) =>
            Object.keys(tipos).map(tipo => [c + tipo, entidades(texto).filter(item => item.tipo === tipo && !item.ok).length])));
        for (const aviso of [...avisos].sort((a, b) => a.em - b.em)) {
            const chave = aviso.codigo + aviso.tipo, [ano, mes] = (aviso.competencia ?? '').split('-').map(Number);
            if (mes) {
                const dono = [['atual', atual], ['anterior', anterior]].find(([, r]) => r && r.ano === ano && r.mes === mes);
                if (dono) meus[dono[0]].push(aviso);
                continue;
            }
            if (!anterior || !atual) { if (!atual || aviso.em >= abre(atual)) meus.atual.push(aviso); continue; }
            // A lista do mês anterior pode já ter esta mesma entrega, com a hora dela.
            const jaConsta = anterior.entregas?.some(([c, tipo, s]) => c + tipo === chave && s * 1000 >= aviso.em - confianca);
            const atrasada = aviso.em < abre(atual) || jaConsta || devendo.get(chave) > 0;
            if (atrasada && devendo.get(chave) > 0) devendo.set(chave, devendo.get(chave) - 1);
            meus[atrasada ? 'anterior' : 'atual'].push(aviso);
        }
        return meus;
    }

    // ---------- o que a TV sabe ----------
    function criaDados({ mapa, diaDoPrazo = 30, automatica = true, retrato = null, sistemas = [] }) {
        const { formas, codigo } = mapa;
        let atual = null, avisos = [], sistema = '';
        // Quem usa cada sistema: { id, nome, entidades: ["2309508PC"] }, o município e os tipos de entidade dele que entram.
        const quemUsa = new Map(sistemas.map(({ id, nome, entidades }) => [id, { nome, usa: new Map(entidades.map(texto => [texto.slice(0, 7), texto.slice(7)])) }]));
        const usa = (c, tipo, id = sistema) => Boolean(quemUsa.get(id)?.usa.get(c)?.includes(tipo));
        const nomeDe = c => formas.get(c)?.nome ?? atual?.nomes?.[c] ?? 'Município';

        function receber(novo) {
            if (!novo?.municipios) return false;
            const mudou = atual && ordem(atual) !== ordem(novo);
            if (atual && !mudou && novo.lido < atual.lido) return false;
            if (mudou) avisos = [];
            atual = novo;
            return true;
        }
        receber(retrato);

        // Entrega avisada pelo robô: { id, municipio, orgao, em, competencia? }.
        const le = ({ id, municipio, orgao, em, competencia }) => ({ id, codigo: codigo(municipio), municipio, tipo: tipoDe(orgao), em, competencia });
        function avisar(entrega) {
            const aviso = le(entrega);
            if (!avisos.some(outro => outro.id === aviso.id)) avisos.push(aviso);
            avisos = avisos.sort((a, b) => b.em - a.em).slice(0, 400);
            return aviso;
        }

        function todos() {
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

        // Com um sistema escolhido, a tela inteira conta só as entidades que usam ele. '' são todas.
        function municipios(id = sistema) {
            if (!id) return todos();
            return new Map([...todos()].map(([c, itens]) => [c, itens.filter(({ tipo }) => usa(c, tipo, id))]).filter(([, itens]) => itens.length));
        }

        function ultimas(agora = Date.now(), id = sistema) {
            const inicio = atual && automatica ? abre(atual) : Infinity;
            const vistas = new Set(), todas = [
                ...avisos.filter(a => a.em >= inicio).map(a => ({ ...a, temHora: true, nome: a.codigo ? nomeDe(a.codigo) : a.municipio })),
                ...(atual?.entregas ?? []).map(([c, tipo, s, temHora]) => ({ codigo: c, tipo, em: s * 1000, temHora: Boolean(temHora), nome: nomeDe(c) })),
            ];
            return todas.filter(({ codigo: c, tipo }) => !id || usa(c, tipo, id)).filter(({ nome, tipo }) => !vistas.has(nome + tipo) && vistas.add(nome + tipo))
                .sort((a, b) => b.em - a.em);
        }

        function pendentes(estado) {
            return [...estado].flatMap(([c, itens]) => {
                const faltam = itens.filter(item => !item.ok).map(item => tipos[item.tipo].um);
                return faltam.length ? [{ codigo: c, nome: nomeDe(c), situacao: situacao(itens), faltam: lista(faltam) }] : [];
            }).sort((a, b) => a.nome.localeCompare(b.nome, 'pt-BR'));
        }

        return {
            receber, avisar, le, municipios, ultimas, pendentes, codigo, nomeDe, usa,
            set avisos(lista) { avisos = [...lista].sort((a, b) => b.em - a.em); },
            get temAvisoDepois() { return avisos.some(aviso => aviso.em > atual.lido * 1000); },
            get mes() { return atual ? meses[atual.mes - 1] : ''; }, get competencia() { return nomeDoMes(atual); },
            // Só entram na escolha os sistemas usados por alguém que o painel acompanha.
            get sistemas() { return [...quemUsa].map(([id, { nome }]) => ({ id, nome, municipios: municipios(id) })).filter(item => item.municipios.size); },
            get sistema() { return sistema; }, set sistema(id) { sistema = id; },
            get nomeDoSistema() { return quemUsa.get(sistema)?.nome ?? ''; },
            get retrato() { return atual; },
            prazo: agora => atual && prazo(atual, diaDoPrazo, agora),
            titulo: () => atual ? `Entregas do SIM · ${nomeDoMes(atual)}` : 'Entregas do SIM',
        };
    }

    // ---------- tela ----------
    const largura = 1920, altura = 1032, ladoDoMapa = 1010, escala = .945, dx = 14, dy = 62;

    let quantas = 0;

    // "Em parte" é listrado. Cada tela tem as listras dela: as de uma tela escondida não aparecem nas outras.
    const pintura = (classe, listras) => `class="sim-${classe}"${classe === 'm' ? ` fill="${listras}"` : ''}`;
    const amostra = (classe, listras) => `<svg viewBox="0 0 30 30" aria-hidden="true"><rect x="1" y="1" width="28" height="28" rx="6" ${pintura(classe, listras)}/></svg>`;

    // Uma tela completa dentro de `lugar`. O painel usa uma; o alerta monta a dele por cima, em qualquer painel.
    function criaTela(lugar, dados, mapa) {
        const id = `sim-listras-${++quantas}`;
        const raiz = document.createElement('div');
        raiz.className = 'sim-tela';
        raiz.innerHTML = `<div class="sim-quadro">
            <section class="sim-mapa">
                <svg class="sim-estado" viewBox="0 0 ${ladoDoMapa} ${altura}" role="img" aria-label="Mapa do Ceará com a situação de cada município">
                    <defs>${['', '-falta'].map(fim => `<pattern id="${id}${fim}" patternUnits="userSpaceOnUse" width="12" height="12" patternTransform="rotate(45)"><rect width="12" height="12" class="sim-listra-fundo${fim}"/><rect width="6" height="12" class="sim-listra"/></pattern>`).join('')}</defs>
                    <g transform="translate(${dx} ${dy}) scale(${escala})">
                        <g class="sim-contorno">${[...mapa.formas.values()].map(({ d }) => `<path d="${d}"/>`).join('')}</g>
                        ${[...mapa.formas].map(([c, { d }]) => `<path class="sim-x" data-codigo="${c}" d="${d}"/>`).join('')}
                        <path class="sim-borda"/>
                        <g class="sim-nomes">${mapa.rotulos.map(([c, [x, y, letra, linhas]]) => `<text data-nome="${c}" x="${x}" y="${y}" font-size="${letra}">${linhas.map((texto, i) => `<tspan x="${x}" dy="${((i ? 1.06 : .36 - .53 * (linhas.length - 1)) * letra).toFixed(1)}">${escapa(texto)}</tspan>`).join('')}</text>`).join('')}</g>
                    </g>
                    <text class="sim-aviso"></text>
                </svg>
                <div class="sim-mar"><strong class="sim-placar"></strong><p></p><div class="sim-total"><i></i></div></div>
                <div class="sim-prazo"></div>
                <div class="sim-legenda"></div>
                <div class="sim-botoes"><button type="button" class="sim-botao" data-faltam></button><div class="sim-escolhe" hidden><button type="button" class="sim-botao" data-sistemas aria-expanded="false"><span></span><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 15l6-6 6 6"/></svg></button><div class="sim-menu" role="group" aria-label="Mostrar só quem usa um sistema" hidden></div></div><button type="button" class="sim-botao" data-mes hidden></button></div>
            </section>
            <section class="sim-listas"></section>
            <div class="sim-dica" hidden></div>
        </div>`;
        lugar.appendChild(raiz);
        const um = seletor => raiz.querySelector(seletor);
        const quadro = um('.sim-quadro'), formas = new Map([...raiz.querySelectorAll('[data-codigo]')].map(el => [el.dataset.codigo, el]));
        const nomes = new Map([...raiz.querySelectorAll('[data-nome]')].map(el => [el.dataset.nome, el]));
        let pagina = 0, paginas = 1, u = 1, W = largura, H = altura, aberto = '', faltando = false, pausado = false, listras = '', outroMes = '', antes = false, parado = null, escolhendo = false;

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
            const nome = um('.sim-aviso'), borda = um('.sim-borda'), forma = mapa.formas.get(ultima?.codigo);
            nome.textContent = forma?.nome ?? ''; borda.setAttribute('d', forma?.d ?? '');
            for (const el of nomes.values()) el.classList.remove('sim-dobrado');
            if (!forma) return;
            const c = borda.getBBox(), w = nome.getComputedTextLength();
            const meio = (c.x + c.width / 2) * escala + dx, abaixo = (c.y + c.height / 2) * escala + dy > 470;
            const y = abaixo ? (c.y + c.height) * escala + dy + 28 : c.y * escala + dy - 12;
            // Na altura da legenda, o nome para antes dela.
            nome.setAttribute('x', Math.min(Math.max(meio - w / 2, 12), (y > 585 ? 656 : ladoDoMapa - 12) - w));
            nome.setAttribute('y', y);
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
            const faixaDoRobo = parado && !antes ? `<div class="sim-robo" role="status"><strong>${parado.titulo}</strong><p>${parado.detalhe} O que chegar agora não gera alerta.</p></div>` : '';
            if (!municipios.has(aberto)) aberto = '';
            const pede = faltando && conta.faltam > 0;
            listras = `url(#${id}${pede ? '-falta' : ''})`;
            raiz.classList.toggle('sim-pede', pede);
            raiz.classList.toggle('sim-vazia', !conta.total);
            raiz.classList.toggle('sim-antes', antes);
            for (const [codigo, el] of formas) {
                const s = situacao(municipios.get(codigo));
                el.setAttribute('class', `sim-${s}`);
                if (s === 'm') el.setAttribute('fill', listras); else el.removeAttribute('fill');
                nomes.get(codigo)?.setAttribute('class', `sim-nome-${s}`);
            }
            desenhaAviso(aberto ? { codigo: aberto } : pede ? null : ultimas[0]);
            if (!conta.total) {
                um('.sim-listas').innerHTML = faixaDoRobo + '<p class="sim-espera">Buscando as entregas no SIM…</p>';
                return;
            }
            um('.sim-placar').textContent = pede ? conta.faltam : conta.feitos;
            um('.sim-mar p').innerHTML = `de ${conta.total} entidades<br>${pede ? conta.faltam === 1 ? 'ainda falta' : 'ainda faltam' : 'já enviaram'}`;
            um('.sim-total i').style.width = por(conta.feitos / conta.total);
            um('.sim-prazo').innerHTML = `<strong${limite.dias < 0 ? ' class="sim-fim"' : ''}>${limite.titulo}</strong>${limite.detalhe}`;
            um('.sim-legenda').innerHTML = `<h2>${municipios.size} municípios</h2>`
                + [['c', conta.c === 1 ? 'completo' : 'completos'], ['m', 'em parte'], ['n', 'sem envio']]
                    .map(([classe, rotulo]) => `${amostra(classe, listras)}<div><b>${conta[classe]}</b> ${rotulo}</div>`).join('')
                + `${amostra('x')}<div class="sim-fraca"><b>${mapa.formas.size - [...municipios.keys()].filter(c => mapa.formas.has(c)).length}</b> ${dados.sistema ? 'sem o sistema' : 'não acompanhados'}</div>`;
            const botao = um('[data-faltam]'), escolhe = um('.sim-escolhe'), mes = um('[data-mes]');
            botao.hidden = !conta.faltam;
            botao.textContent = !pede ? 'Ver quem falta' : antes ? 'Ver quem enviou' : 'Voltar às entregas';
            desenhaSistemas(escolhe);
            mes.hidden = !outroMes;
            raiz.classList.toggle('sim-tres', !escolhe.hidden && !mes.hidden);
            mes.textContent = `${antes ? 'Voltar a' : 'Ver'} ${outroMes}`;
            um('.sim-listas').innerHTML = faixaDoRobo + (pede && !aberto ? desenhaFaltam(municipios, conta)
                : (aberto ? desenhaAberto(municipios.get(aberto), ultimas, agora) : desenhaEntregas(municipios, ultimas.slice(0, recentes), agora)) + desenhaRodape(conta, ultimas, agora));
        }

        const por = n => `${(100 * n).toFixed(2)}%`;

        // Um botão só para todos os sistemas: a lista abre por cima da legenda e não toma espaço da tela.
        function desenhaSistemas(escolhe) {
            const { sistemas } = dados, botao = um('[data-sistemas]'), menu = um('.sim-menu');
            escolhe.hidden = !sistemas.length;
            if (!sistemas.length) escolhendo = false;
            botao.querySelector('span').textContent = dados.nomeDoSistema || 'Por sistema';
            botao.classList.toggle('sim-ligado', Boolean(dados.sistema));
            botao.setAttribute('aria-expanded', escolhendo);
            menu.hidden = !escolhendo;
            raiz.classList.toggle('sim-escolhendo', escolhendo);
            if (!escolhendo) return;
            const foco = menu.contains(document.activeElement) ? document.activeElement.dataset.sistema : null;
            menu.innerHTML = [{ id: '', nome: 'Todas as entidades', municipios: dados.municipios('') }, ...sistemas].map(({ id, nome, municipios }) => {
                const { feitos, total } = resumo(municipios);
                return `<button type="button" data-sistema="${escapa(id)}" aria-pressed="${id === dados.sistema}"><b>${escapa(nome)}</b><span><strong>${feitos}</strong> de ${total}</span></button>`;
            }).join('');
            if (foco !== null) menu.querySelector(`[data-sistema="${foco}"]`)?.focus({ preventScroll: true });
        }

        // O contorno do município ao lado do nome, como a peça que o alerta recorta do mapa.
        function destaque(codigo, nome, detalhe, cor, clicavel) {
            const b = formas.get(codigo)?.getBBox(), folga = b && Math.max(b.width, b.height) * .07;
            const recorte = b ? `<svg class="sim-recorte" viewBox="${b.x - folga} ${b.y - folga} ${b.width + 2 * folga} ${b.height + 2 * folga}" aria-hidden="true"><path ${pintura(cor, listras)} d="${mapa.formas.get(codigo).d}"/></svg>` : '';
            return `<div class="sim-destaque"${clicavel ? ` data-codigo="${codigo}"` : ''}>${recorte}<div><strong style="--letra:${Math.max(40, Math.min(66, Math.floor(1000 / nome.length)))}px">${escapa(nome)}</strong><p>${detalhe}</p></div></div>`;
        }

        const selo = () => dados.sistema ? `<em class="sim-selo">${escapa(dados.nomeDoSistema)}</em>` : '';

        function desenhaEntregas(municipios, ultimas, agora) {
            const [nova, ...outras] = ultimas, titulo = `<div class="sim-bloco sim-chegaram"><h2>Últimas entregas${antes ? ` de ${dados.competencia}` : ''}${selo()}</h2>`;
            if (!nova) return `${titulo}<p>As entregas aparecem aqui assim que o robô avisar.</p></div>`;
            // Município completo é com todas as entidades dele, também as que não usam o sistema.
            const itens = municipios.get(nova.codigo), inteiro = dados.municipios('').get(nova.codigo), completo = inteiro?.length > 1 && situacao(inteiro) === 'c';
            return `${titulo}${destaque(nova.codigo, nova.nome, `${tipos[nova.tipo].um}, ${quando(nova.em, nova.temHora, agora).replace(', ', ' às ')}${completo ? '<em>Município completo</em>' : ''}`, situacao(itens) === 'c' ? 'c' : 'm', true)}
                <ul>${outras.map(e => `<li data-codigo="${e.codigo}"><b>${escapa(e.nome)}</b><span>${tipos[e.tipo].um}</span><time>${quando(e.em, e.temHora, agora)}</time></li>`).join('')}</ul></div>`;
        }

        // Embaixo, o ritmo das entregas e o andamento por tipo de entidade.
        function desenhaRodape(conta, ultimas, agora) {
            // O mês anterior já fechou: o que chegou por dia nas últimas duas semanas é do outro mês.
            const andar = antes ? null : ritmo(ultimas, conta.feitos, agora), existentes = Object.keys(tipos).filter(tipo => conta.tipos[tipo]);
            return `<div class="sim-rodape${andar ? '' : ' sim-largo'}">${andar ? `<div class="sim-ritmo">
                <header><h2>${andar.hoje ? `${andar.hoje} ${andar.hoje === 1 ? 'entrega' : 'entregas'} hoje` : 'Nenhuma entrega registrada hoje'}</h2><span>Por dia, desde ${curta(andar.dias[0].data)}</span></header>
                <ol>${andar.dias.map(({ data, quantas }, i) => `<li><b>${quantas || ''}</b><div class="sim-coluna"><i style="height:${por(quantas / andar.maior)}"></i></div><span>${i === andar.dias.length - 1 ? 'hoje' : data.slice(8)}</span></li>`).join('')}</ol></div>` : ''}
                <div class="sim-tipos">${existentes.map(tipo => {
                    const { total, feitos } = conta.tipos[tipo];
                    return `<div><h3>${tipos[tipo].varios}</h3><p><b>${feitos}</b>de ${total}</p><div class="sim-barra"><i style="width:${por(feitos / total)}"></i></div></div>`;
                }).join('')}</div></div>`;
        }

        // Só aparece quando alguém pede, pelo botão.
        function desenhaFaltam(municipios, conta) {
            const pendentes = dados.pendentes(municipios), fone = raiz.classList.contains('sim-fone');
            paginas = Math.max(1, Math.ceil(pendentes.length / porPagina)); pagina = (pagina + paginas) % paginas;
            const visiveis = fone ? pendentes : pendentes.slice(pagina * porPagina, (pagina + 1) * porPagina);
            const linhas = Math.min(porPagina / 2, Math.ceil(pendentes.length / 2));
            return `<div class="sim-bloco sim-faltam"><header><div><h2>Quem ainda não enviou${antes ? ` ${dados.mes}` : ''}${selo()}</h2>
                    <p>${conta.faltam === 1 ? '1 entidade' : `${conta.faltam} entidades`} em ${pendentes.length === 1 ? '1 município' : `${pendentes.length} municípios`}${dados.retrato.zerada ? ', pelos avisos do robô' : ''}</p></div>${paginas > 1 && !fone
                ? `<div class="sim-paginas"><button type="button" class="sim-botao" data-pagina="-1" aria-label="Página anterior">‹</button><span>${pagina + 1} de ${paginas}</span><button type="button" class="sim-botao" data-pagina="1" aria-label="Próxima página">›</button><button type="button" class="sim-botao sim-pausa" data-pausa aria-pressed="${pausado}" aria-label="Pausar a troca de páginas" title="${pausado ? 'Continuar a troca de páginas' : 'Pausar a troca de páginas'}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${pausado ? 'M7 4v16l13-8z' : 'M6 4h4v16H6zM14 4h4v16h-4z'}"/></svg></button></div>` : ''}</header>
                <ul style="--linhas:${linhas}">${visiveis.map(p => `<li data-codigo="${p.codigo}">${amostra(p.situacao, listras)}<div><b>${escapa(p.nome)}</b><span>${p.faltam}</span></div></li>`).join('')}</ul></div>`;
        }

        // O município em que alguém clicou ocupa o lugar das entregas, com o que cada entidade dele já fez.
        function desenhaAberto(itens, ultimas, agora) {
            const datadas = ultimas.filter(e => e.codigo === aberto);
            return `<div class="sim-bloco sim-aberto">${destaque(aberto, dados.nomeDe(aberto), andamento(itens), situacao(itens))}<ul>${itens.map(({ tipo, ok }) => {
                    const envio = ok && itens.filter(item => item.tipo === tipo).length === 1 && datadas.find(e => e.tipo === tipo);
                    return `<li class="${ok ? 'sim-feito' : ''}">${amostra(ok ? 'c' : 'n')}<b>${tipos[tipo].um}</b><span>${ok ? 'Enviou' : 'Ainda não enviou'}</span><time>${envio ? quando(envio.em, envio.temHora, agora) : ''}</time></li>`;
                }).join('')}</ul><button type="button" class="sim-botao" data-fechar>Voltar</button></div>`;
        }

        // Nome e andamento junto do mouse; serve também para quem é pequeno demais para ter o nome no mapa.
        function dica(codigo, x = 0, y = 0) {
            const caixa = um('.sim-dica'), itens = codigo && dados.municipios().get(codigo);
            caixa.hidden = !codigo;
            if (!codigo) return;
            caixa.innerHTML = `<b>${escapa(dados.nomeDe(codigo))}</b>${itens ? andamento(itens) : dados.sistema && dados.municipios('').has(codigo) ? `Sem o sistema: ${escapa(dados.nomeDoSistema)}` : 'Não acompanhado'}`;
            const q = quadro.getBoundingClientRect(), esquerda = (x - q.left) / u + 20, topo = (y - q.top) / u + 22;
            caixa.style.left = `${Math.min(esquerda, W - caixa.offsetWidth - 12)}px`;
            caixa.style.top = `${topo + caixa.offsetHeight > H - 12 ? topo - caixa.offsetHeight - 40 : topo}px`;
        }

        return {
            raiz, um, medir, desenhar, dica,
            get aberto() { return aberto; }, set aberto(codigo) { aberto = codigo; },
            get faltando() { return faltando; }, set faltando(sim) { faltando = sim; pausado = false; if (sim) pagina = 0; },
            get escolhendo() { return escolhendo; }, set escolhendo(sim) { escolhendo = sim; },
            get pausado() { return pausado; }, set pausado(sim) { pausado = sim; },
            // Troca de competência: de quem são os dados, e o nome do mês para onde o botão leva.
            mostrarMes(novos, vendoAnterior, outro) { dados = novos; antes = vendoAnterior; outroMes = outro; },
            set parado(aviso) { parado = aviso; },
            passar(passo = 1) { pagina += passo; return paginas > 1; },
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
    function criaCena(palco, dados, mapa, { aviso, segundos = 8, cobre = false, atrasada = false, parado = false, mascote, agora = Date.now() }) {
        const raiz = document.createElement('div');
        raiz.className = 'sim-cena';
        palco.appendChild(raiz);
        const tela = criaTela(raiz, dados, mapa);
        tela.um('.sim-mapa').ariaHidden = tela.um('.sim-listas').ariaHidden = 'true';
        tela.medir(false);
        const { u, W, H, fone } = tela.medida;
        cobre ||= fone;                                      // no celular a tela de baixo pode estar rolada

        const depois = dados.municipios(), antes = new Map([...depois].map(([c, itens]) => [c, itens.map(item => ({ ...item }))]));
        const entregue = antes.get(aviso.codigo)?.findLast(item => item.tipo === aviso.tipo && item.ok);
        if (entregue) entregue.ok = false;
        const conta = resumo(depois), comDados = conta.total > 0;
        const ultimas = dados.ultimas(agora), semEsta = ultimas.filter(e => !(e.codigo === aviso.codigo && e.tipo === aviso.tipo));
        const estados = [{ municipios: antes, ultimas: semEsta, agora }, { municipios: depois, ultimas, agora }];
        const forma = mapa.formas.get(aviso.codigo), nome = forma?.nome ?? aviso.municipio;
        const faltam = (dados.municipios(false).get(aviso.codigo) ?? []).filter(item => !item.ok).map(item => tipos[item.tipo].falta);
        // Sem a entrega confirmada nos dados, a cena não afirma nada sobre o resto do município.
        const completo = Boolean(entregue) && !faltam.length && dados.municipios(false).get(aviso.codigo).length > 1;
        const resto = !faltam.length || !entregue ? '' : `${faltam.length > 1 ? 'Faltam' : 'Falta'} ${lista(faltam)}`;

        const camada = document.createElement('div');
        camada.className = 'sim-camada';
        camada.innerHTML = `<div class="sim-veu"></div>
            ${forma ? `<svg class="sim-voo" aria-hidden="true"><path class="sim-furo" d="${forma.d}"/><path class="sim-sombra" d="${forma.d}"/><path class="sim-peca" d="${forma.d}" pathLength="100"/></svg>` : ''}
            <div class="sim-recado" role="alert">
                <h2><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="11"/><path d="M7 12.4l3.3 3.3L17 9"/></svg>Última entrega confirmada</h2>
                ${atrasada ? `<p class="sim-atrasada">Entrega atrasada de ${dados.competencia}</p>` : ''}
                <h1>${escapa(nome)}</h1><p${aviso.tipo === 'O' && aviso.orgao ? ` class="sim-orgao">${escapa(aviso.orgao)}` : `>${tipos[aviso.tipo].um}`}<span>, ${momento(aviso.em, agora)}</span></p>
                ${completo ? `<p class="sim-completo"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.6l4.6 4.6L19 7.4"/></svg>Município completo</p>` : ''}
                <p class="sim-resto">${resto}</p>
            </div>
            ${comDados ? `<div class="sim-soma"><b></b><span>de ${conta.total} entidades já enviaram${atrasada ? ` ${dados.mes}` : ''}</span><div><i></i></div></div>` : ''}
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
        const cabe = letra => { titulo.style.fontSize = `${letra}px`; return titulo.scrollWidth <= titulo.clientWidth + 1 && titulo.offsetHeight <= letra * 2.2 && titulo.offsetHeight <= (fone ? 130 : atrasada ? 220 : 290); };
        for (let letra = fone ? 64 : 208; letra > 24 && !cabe(letra); letra -= fone ? 4 : 8);

        const total = Math.max(entrada + saida + 1, segundos) + (cobre ? 2 * abertura : 0);
        const fecha = total - saida - (cobre ? abertura : 0);
        const partes = [...camada.querySelectorAll('.sim-recado > *')];
        const some = ['.sim-mar', '.sim-prazo', '.sim-legenda', '.sim-botoes'].map(tela.um), listas = tela.um('.sim-listas');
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
            no('.sim-veu').style.opacity = Math.max(.5 * corta, .84 * vai(faixa(e, .8, 1.45))) * (1 - (comDados ? vai(faixa(s, .5, 1.2)) : 0));
            listas.style.opacity = 1 - vai(faixa(e, .7, 1.2)) + (comDados ? vai(faixa(s, .6, 1.2)) : 0);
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

            // De volta à tela, a entrega ocupa o destaque.
            const linha = fase === 1 && chegou && tela.um('.sim-destaque');
            if (linha) { const p = parado ? 1 : sai(faixa(s, .95, 1.6)); linha.style.opacity = p; linha.style.transform = `translateX(${(1 - p) * 60}px)`; }
        }

        quadro(0);
        return { raiz, quadro, total, remover: () => { figura?.pause?.(); raiz.remove(); } };
    }

    // ---------- controle usado pelo painel ----------
    /* opcoes: { mapa, diaDoPrazo, automatica, retrato, mascote: { video, imagem, reserva } } */
    function criar(opcoes) {
        const mapa = abreMapa(opcoes.mapa), dados = criaDados({ ...opcoes, mapa }), antigos = criaDados({ ...opcoes, mapa, retrato: opcoes.anterior });
        const escolher = id => { dados.sistema = antigos.sistema = dados.sistemas.some(item => item.id === id) ? id : ''; };
        escolher(opcoes.sistema);
        // Um alerta de quem não usa o sistema escolhido conta sobre todas as entidades.
        const inteiro = base => Object.create(base, { municipios: { value: () => base.municipios('') }, ultimas: { value: agora => base.ultimas(agora, '') }, sistema: { value: '' }, nomeDoSistema: { value: '' } });
        const reduzido = window.matchMedia('(prefers-reduced-motion: reduce)');
        let tela = null, observador = null, viraPagina = null, cena = null, video = '', volta = 0, fechaMenu = 0, mexeu = 0, vendo = false, avisos = [], parado = null;

        const temAnterior = () => Boolean(dados.retrato && antigos.retrato && ordem(antigos.retrato) < ordem(dados.retrato));
        const vista = () => vendo ? antigos : dados;
        const estado = () => { const agora = Date.now(); return { municipios: vista().municipios(), ultimas: vista().ultimas(agora), agora }; };
        function desenhar() {
            if (!tela) return;
            if (!temAnterior()) vendo = false;
            tela.mostrarMes(vista(), vendo, temAnterior() ? (vendo ? dados : antigos).mes : '');
            tela.parado = parado;
            tela.desenhar(estado());
        }

        // Cada aviso entra uma vez só, na competência dele. Quando o mês vira, a divisão é refeita.
        function dividir() {
            const { atual, anterior } = separa(avisos, dados.retrato, temAnterior() ? antigos.retrato : null);
            dados.avisos = atual; antigos.avisos = anterior;
            return anterior;
        }
        function avisar(entrega) {
            const aviso = dados.le(entrega);
            if (!avisos.some(outro => outro.id === aviso.id)) avisos = [...avisos, aviso].sort((a, b) => b.em - a.em).slice(0, 800);
            const atrasadas = dividir();
            return { ...aviso, atrasada: Boolean(aviso.competencia) && atrasadas.some(outro => outro.id === aviso.id) };
        }

        // Clique em um município, ou nos botões. Quem falta fica até alguém voltar; na TV, o município aberto fecha sozinho,
        // e o mês anterior volta ao atual depois de 1 minuto, a não ser com a página em pausa.
        function mostra({ aberto = '', faltando = false, anterior = false } = {}) {
            clearTimeout(volta); mexeu = Date.now();
            if (!tela || (!aberto && !faltando && !anterior && !tela.aberto && !tela.faltando && !vendo)) return;
            const trocou = anterior !== vendo;
            vendo = anterior;
            if (trocou || faltando !== tela.faltando) tela.faltando = faltando;
            tela.aberto = aberto; desenhar();
            if (trocou) opcoes.aoTrocarMes?.();
            if (!tela.aberto && !faltando && !vendo) return;           // quem não é acompanhado não abre
            if (tela.medida.fone) tela.um('.sim-listas').scrollIntoView({ block: 'start', behavior: reduzido.matches ? 'auto' : 'smooth' });
            else if (tela.aberto) volta = setTimeout(mostra, segundosAberto * 1000, { faltando, anterior });
            else if (vendo && !tela.pausado) volta = setTimeout(mostra, segundosNoAnterior * 1000);
        }
        // Ao sair do painel ou com um alerta, o município aberto fecha e a tela volta ao mês atual.
        function fecharAberto() {
            clearTimeout(volta);
            if (vendo && !tela.pausado) mostra();
            else if (tela?.aberto) { tela.aberto = ''; desenhar(); }
        }
        // Fica como a pessoa deixou, sem voltar sozinha: é um painel para acompanhar.
        function trocarSistema(id) {
            escolher(id);
            const { faltando } = tela;
            abrirMenu(false); mostra({ faltando, anterior: vendo });
            opcoes.aoTrocarSistema?.(dados.sistema);
        }
        // A lista de sistemas fecha ao escolher, em outro clique, com Esc ou depois de um tempo esquecida.
        function abrirMenu(sim) {
            clearTimeout(fechaMenu);
            if (!tela) return;
            tela.escolhendo = sim; desenhar();
            if (sim) { mexeu = Date.now(); fechaMenu = setTimeout(abrirMenu, segundosAberto * 1000, false); }
        }
        // As páginas de quem falta passam sozinhas.
        function virar() {
            clearInterval(viraPagina);
            viraPagina = setInterval(() => { if (!cena && tela.faltando && !tela.pausado && !tela.aberto && tela.passar()) desenhar(); }, segundosPorPagina * 1000);
        }
        function ouvir(raiz) {
            raiz.addEventListener('click', ({ target }) => {
                const codigo = target.closest('[data-codigo]')?.dataset.codigo, passo = target.closest('[data-pagina]')?.dataset.pagina, { aberto, faltando } = tela, anterior = vendo;
                const sistema = target.closest('[data-sistema]')?.dataset.sistema;
                tela.dica('');
                if (sistema !== undefined) { trocarSistema(sistema); return tela.um('[data-sistemas]').focus({ preventScroll: true }); }
                if (target.closest('[data-sistemas]') || tela.escolhendo) return abrirMenu(!tela.escolhendo);
                if (passo) { tela.passar(+passo); mostra({ faltando, anterior }); virar(); tela.um(`[data-pagina="${passo}"]`)?.focus({ preventScroll: true }); }
                else if (target.closest('[data-pausa]')) { tela.pausado = !tela.pausado; mostra({ faltando, anterior }); virar(); tela.um('[data-pausa]')?.focus({ preventScroll: true }); }
                else if (target.closest('[data-faltam]')) mostra({ faltando: !faltando, anterior });
                // O mês anterior abre em quem ficou devendo: é para isso que ele serve.
                else if (target.closest('[data-mes]')) mostra({ faltando: !anterior, anterior: !anterior });
                else if (codigo) mostra({ aberto: codigo === aberto ? '' : codigo, faltando, anterior });
                else if (target.closest('[data-fechar], .sim-mapa')) mostra({ faltando, anterior });
            });
            raiz.addEventListener('keydown', evento => {
                if (evento.key !== 'Escape' || !tela.escolhendo) return;
                evento.stopPropagation(); abrirMenu(false); tela.um('[data-sistemas]').focus({ preventScroll: true });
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
            get vista() { return vista(); }, get noAnterior() { return vendo; }, get anterior() { return temAnterior() ? antigos.retrato : null; },
            get temDados() { return Boolean(dados.retrato); },
            get emCena() { return Boolean(cena); },
            // Com um alerta, um município ou a lista de quem falta em uso, ou no mês anterior, o rodízio dos painéis espera.
            get ocupada() { return Boolean(cena || tela?.aberto || tela?.escolhendo || ((tela?.faltando || vendo) && Date.now() - mexeu < semUso)); },
            montar(lugar) {
                if (tela) return;
                tela = criaTela(lugar, dados, mapa); ouvir(tela.raiz);
                const ajustar = () => { tela.medir(); desenhar(); };
                observador = new ResizeObserver(ajustar); observador.observe(tela.raiz);
                ajustar();
            },
            // As duas leituras chegam juntas; na virada do mês, a que era a atual volta como anterior.
            receber(retrato, anterior) {
                const mudou = [dados.receber(retrato), antigos.receber(anterior)].some(Boolean);
                escolher(dados.sistema);
                if (mudou) { dividir(); desenhar(); }
                return mudou;
            },
            avisar(entrega) { const aviso = avisar(entrega); if (!cena) desenhar(); return aviso; },
            desenhar,
            mostrar(visivel) {
                clearInterval(viraPagina);
                if (!visivel) { abrirMenu(false); fecharAberto(); }
                if (!visivel || !tela) return;
                desenhar(); virar();
            },
            frescor: agora => dados.retrato ? frescor(dados.retrato.lido * 1000, agora) : { nivel: 'loading', texto: 'Buscando as entregas' },
            // Aviso de robô parado, ou null com ele trabalhando.
            robo(aviso) {
                if (parado?.curto === aviso?.curto) return;
                parado = aviso; if (!cena) desenhar();
            },
            conferido() {
                const { lido, zerada } = antigos.retrato, em = lido * 1000;
                return { nivel: 'loading', texto: zerada ? `Pelos avisos do robô desde ${curta(dia(em))}` : antigos.temAvisoDepois ? `Lista de ${curta(dia(em))} e avisos do robô` : `Lista de ${curta(dia(em))} às ${hora(em)}` };
            },
            // Mostra o alerta sobre `palco` e avisa quando termina. `cobre`: outro painel está na tela.
            alertar(palco, entrega, { segundos, cobre, aoTerminar }) {
                abrirMenu(false); fecharAberto(); tela?.dica('');
                const { atrasada, ...aviso } = { ...avisar(entrega), orgao: entrega.orgao };
                // A entrega atrasada aparece no mapa do mês dela, então cobre a tela, que está no mês atual.
                const base = atrasada ? antigos : dados, fora = dados.sistema && !dados.usa(aviso.codigo, aviso.tipo);
                const nova = criaCena(palco, fora ? inteiro(base) : base, mapa, { aviso, atrasada, segundos, cobre: cobre || atrasada || fora || vendo || tela?.faltando || !dados.retrato || tela?.medida.fone, parado: reduzido.matches, mascote });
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

    return { criar, criaDados, separa, abre, criaTela, criaCena, abreMapa, tipoDe, entidades, situacao, andamento, resumo, ritmo, prazo, quando, frescor, robo };
})();

if (typeof module !== 'undefined' && module.exports) module.exports = SimTela;
