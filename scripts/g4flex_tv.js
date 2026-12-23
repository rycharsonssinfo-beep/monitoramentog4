/* Painel da TV (Layout S&S): textos de situação, indicadores e gráfico do dia.
   Consome exclusivamente o snapshot já recebido; não faz requisições. */
const G4FlexTv = (() => {
    'use strict';

    const { durationMinutes } = typeof module !== 'undefined' && module.exports
        ? require('./g4flex_escala.js')
        : G4FlexEscala;
    // O robô confirma a leitura a cada 12 s: dois minutos sem nada é parada, não oscilação.
    const stoppedAfter = 120;
    const urgentQueue = 3;
    // Menos que isto não comporta título, barras e horários legíveis de longe.
    const minimumChartHeight = 230;
    const zone = { timeZone: 'America/Fortaleza' };
    const hourFormat = new Intl.DateTimeFormat('pt-BR', { ...zone, hour: '2-digit', minute: '2-digit' });
    const dayFormat = new Intl.DateTimeFormat('pt-BR', { ...zone, day: '2-digit', month: '2-digit' });
    const dateKey = new Intl.DateTimeFormat('en-CA', { ...zone, year: 'numeric', month: '2-digit', day: '2-digit' });

    const svg = content => `<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">${content}</svg>`;
    const icons = {
        queue: svg('<path d="M21 11.5a8.5 8.5 0 0 1-12.4 7.6L3 21l1.9-5.6A8.5 8.5 0 1 1 21 11.5Z"/><path d="M12 7.5v4.2l2.6 1.8"/>'),
        person: svg('<circle cx="10" cy="8" r="4"/><path d="M3 20.5a7 7 0 0 1 12.2-4.7"/><path d="m15.5 18.5 2.2 2.2 4-4.4"/>'),
        pause: svg('<circle cx="12" cy="12" r="9"/><path d="M10 9v6M14 9v6"/>'),
        phone: svg('<path d="M21 16.6v2.7a2 2 0 0 1-2.2 2A17.6 17.6 0 0 1 2.7 5.2a2 2 0 0 1 2-2.2h2.7a1.6 1.6 0 0 1 1.6 1.4c.1.9.3 1.7.6 2.5a1.6 1.6 0 0 1-.4 1.7L8 9.8a13 13 0 0 0 6.2 6.2l1.2-1.2a1.6 1.6 0 0 1 1.7-.4c.8.3 1.6.5 2.5.6a1.6 1.6 0 0 1 1.4 1.6Z"/>'),
        chat: svg('<path d="M21 14.5a2 2 0 0 1-2 2H8l-5 4.5V5.5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2Z"/><path d="M8 8.5h8M8 12h5"/>'),
        warning: svg('<path d="M12 3.5 2.5 20h19Z"/><path d="M12 10v4.5M12 17.4v.1"/>'),
    };

    const duration = minutes => minutes < 60
        ? `${minutes} min`
        : `${Math.floor(minutes / 60)}h${String(minutes % 60).padStart(2, '0')}`;

    // "05h:48min" vira "5h48" e "00:12:55" vira "12 min". Formato desconhecido aparece como veio.
    function shortTime(value) {
        const minutes = durationMinutes(value);
        return minutes === null ? String(value ?? '').trim() || '—' : duration(minutes);
    }

    function returnText(back) {
        if (!back) return 'em pausa';
        if (back.late) return `atraso de ${duration(back.late)}`;
        return `${back.overdue ? 'previsto' : 'volta às'} ${back.time}`;
    }

    function elapsed(seconds) {
        const minutes = Math.floor(seconds / 60);
        if (minutes < 1) return 'menos de 1 min';
        return minutes < 2880 ? duration(minutes) : `${Math.floor(minutes / 1440)} dias`;
    }

    function readableError(error) {
        const [, code] = /^Supabase HTTP (\d{3})/.exec(error) ?? [];
        const text = code ? `O servidor de dados respondeu com erro (HTTP ${code})`
            : /failed to fetch|networkerror|load failed/i.test(error)
                ? 'Sem conexão com o servidor de dados. Confira a internet deste computador'
                : String(error).trim();
        return /[.!?]$/.test(text) ? text : text + '.';
    }

    // Situação da coleta, usada no selo do topo, no aviso vermelho e para apagar o painel.
    function freshness({ row, state, age, error = '', now = Date.now() }) {
        if (!row) {
            return error
                ? { level: 'stopped', label: 'Sem dados', title: 'Sem dados do G4Flex', detail: readableError(error) }
                : { level: 'loading', label: 'Conectando' };
        }
        if (state !== 'offline' && age < stoppedAfter) {
            return state === 'online'
                ? { level: 'live', label: `Ao vivo, atualizado às ${hourFormat.format(new Date(row.recebido_em || row.capturado_em))}` }
                : { level: 'delayed', label: `Sem leitura há ${age} s` };
        }
        const reason = error ? readableError(error)
            : state === 'offline' ? 'O robô do G4Flex foi desligado.' : 'O robô do G4Flex parou de enviar leituras.';
        if (!Number.isFinite(age)) return { level: 'stopped', label: 'Dados parados', title: 'Dados parados', detail: reason };
        const last = new Date(row.recebido_em || row.capturado_em);
        const today = dateKey.format(last) === dateKey.format(now);
        const when = (today ? '' : dayFormat.format(last) + ' às ') + hourFormat.format(last);
        return {
            level: 'stopped',
            label: `Parado desde ${when}`,
            title: `Dados parados há ${elapsed(age)}`,
            detail: `${reason} Abaixo está a última situação recebida, ${today ? 'das' : 'de'} ${when}.`,
        };
    }

    const queueTone = waiting => waiting >= urgentQueue ? 'urgent' : waiting > 0 ? 'attention' : 'calm';

    // Sem leitura o indicador mostra travessão: zero é informação, falta de dado é outra coisa.
    function tiles(items) {
        return items.map(({ icon, tone, label, value, note = '', alert = false }) =>
            `<div class="ss-tile ss-tile--${tone}">${icons[icon]}<span class="ss-tile__label">${label}${
                note ? `<small${alert ? ' class="is-alert"' : ''}>${note}</small>` : ''
            }</span><strong>${value ?? '—'}</strong></div>`).join('');
    }

    const amount = value => {
        const number = Number(value);
        return Number.isFinite(number) ? Math.max(0, number) : 0;
    };

    // Movimento do dia. Matriz coletada em outro dia não entra, porque o título diz "hoje".
    function hourly(row, now = Date.now()) {
        const summary = row?.resumo ?? {};
        const collected = new Date(summary.indicadores_historicos_coletados_em || row?.capturado_em || row?.recebido_em || NaN);
        if (!Array.isArray(summary.matriz_horaria) || !Number.isFinite(collected.getTime()) ||
            dateKey.format(collected) !== dateKey.format(now)) return null;
        const byHour = new Map();
        for (const item of summary.matriz_horaria) {
            const hour = parseInt(item?.horario, 10);
            const answered = amount(item?.atendidas);
            const missed = amount(item?.nao_atendidas);
            if (!(hour >= 0 && hour < 24) || !(answered + missed)) continue;
            const previous = byHour.get(hour) ?? { answered: 0, missed: 0 };
            byHour.set(hour, { answered: previous.answered + answered, missed: previous.missed + missed });
        }
        if (!byHour.size) return null;
        const first = Math.min(8, ...byHour.keys());
        const last = Math.max(17, ...byHour.keys());
        const columns = Array.from({ length: last - first + 1 }, (_, index) => {
            const { answered = 0, missed = 0 } = byHour.get(first + index) ?? {};
            return { hour: first + index, answered, missed, total: answered + missed };
        });
        const sum = key => columns.reduce((total, column) => total + column[key], 0);
        return { columns, answered: sum('answered'), missed: sum('missed'), peak: Math.max(...columns.map(column => column.total)) };
    }

    function hourlyMarkup({ columns, answered, missed, peak }) {
        const bar = (kind, value) => value
            ? `<i class="ss-hourly__bar ss-hourly__bar--${kind}" style="--ss-part:${value}"></i>` : '';
        const part = value => `<span style="--ss-part:${value}">${value}</span>`;
        // Com uma cor só, o total acima da coluna já diz quantas são.
        const parts = column => column.answered && column.missed
            ? `<div class="ss-hourly__parts">${part(column.missed)}${part(column.answered)}</div>` : '';
        const stack = column => column.total ? `<b>${column.total}</b>
                <div class="ss-hourly__stack" style="--ss-share:${(column.total / peak).toFixed(4)}">${
                    bar('missed', column.missed)}${bar('answered', column.answered)}${parts(column)}</div>` : '';
        const opened = answered + missed;
        const plural = value => value === 1 ? '' : 's';
        const describe = column => `${column.hour}h: ${column.answered} atendida${plural(column.answered)} e ${column.missed} não atendida${plural(column.missed)}`;
        const summary = columns.filter(column => column.total).map(describe).join('; ');
        return `<header class="ss-hourly__head"><h3>${opened} conversa${plural(opened)} aberta${plural(opened)} hoje</h3>
            <span class="ss-hourly__key ss-hourly__key--answered">${answered} atendida${plural(answered)}</span>
            <span class="ss-hourly__key ss-hourly__key--missed">${missed} não atendida${plural(missed)}</span></header>
            <div class="ss-hourly__plot" role="img" aria-label="${summary}">${columns.map(column =>
                `<div class="ss-hourly__column" title="${describe(column)}">
                <div class="ss-hourly__bars">${stack(column)}</div>
                <small>${column.hour}h</small></div>`).join('')}</div>`;
    }

    // Os atendentes têm prioridade: o gráfico só ocupa a sobra abaixo do grupo menor.
    function placeHourly(columns, panels, data) {
        let chart = columns[0]?.parentElement?.querySelector('.ss-hourly');
        const free = columns.map((column, index) => column.clientHeight - panels[index].offsetHeight);
        const target = free[1] >= free[0] ? 1 : 0;
        if (!data || !(free[target] >= minimumChartHeight)) {
            chart?.remove();
            return;
        }
        if (!chart) {
            chart = document.createElement('section');
            chart.className = 'ss-hourly';
            chart.title = 'Indicador geral do G4Flex; pode incluir conversas de fora da equipe.';
        }
        if (chart.parentElement !== columns[target]) columns[target].append(chart);
        const markup = hourlyMarkup(data);
        if (chart._markup !== markup) {
            chart.innerHTML = markup;
            chart._markup = markup;
        }
    }

    // Nome sempre inteiro: reduz a letra da lista toda até o nome mais longo caber.
    function fitNames(list, minimum = 13) {
        const names = [...list.querySelectorAll('.ss-list-name strong')];
        if (!names.length) return;
        list.style.removeProperty('--ss-name-size');
        let size = parseFloat(getComputedStyle(names[0]).fontSize);
        for (let attempt = 0; attempt < 4 && size > minimum; attempt += 1) {
            const ratio = Math.min(...names.map(name => name.clientWidth / name.scrollWidth));
            if (!(ratio < 1)) return;
            size = Math.max(minimum, Math.floor(size * ratio * 2) / 2);
            list.style.setProperty('--ss-name-size', size + 'px');
        }
    }

    return { icons, shortTime, returnText, freshness, queueTone, tiles, hourly, hourlyMarkup, placeHourly, fitNames };
})();

if (typeof module !== 'undefined' && module.exports) module.exports = G4FlexTv;
