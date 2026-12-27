'use strict';

const KEY_LINKS = {
    anthropic: ['Anthropic', 'https://platform.claude.com/settings/keys', 'Summaries, topics, places and names. Needs credit on the account.'],
    guardian: ['The Guardian', 'https://open-platform.theguardian.com/access/', 'Full articles. Free.'],
    newsapi: ['NewsAPI', 'https://newsapi.org/account', 'US headlines. Free for personal use.'],
    newsdata: ['NewsData.io', 'https://newsdata.io/api-key', 'Local outlets by country. Free plan.'],
    mediastack: ['Mediastack', 'https://mediastack.com/dashboard', 'More outlets. About 100 free requests a month.'],
};
const NAMES = {rss: 'RSS feeds', guardian: 'The Guardian', newsapi: 'NewsAPI', newsdata: 'NewsData.io', mediastack: 'Mediastack', gdelt: 'GDELT'};
let settings;

function field(name) {
    const value = settings.values[name];
    const choices = settings.choices[name];
    let input;
    if (Array.isArray(value) && choices) {
        input = h('div', {class: 'checks'}, choices.map(choice => h('label', {class: 'check'},
            h('input', {type: 'checkbox', name, value: choice, checked: value.includes(choice)}), NAMES[choice] || capital(choice))));
    } else if (Array.isArray(value)) {
        input = h('input', {class: 'input', name, value: value.join(', '), 'data-list': 'comma'});
    } else if (choices) {
        input = h('select', {class: 'select', name}, choices.map(c => h('option', {value: c, selected: c === value}, c)));
    } else if (typeof value === 'boolean') {
        return h('label', {class: 'check'}, h('input', {type: 'checkbox', name, checked: value}), settings.help[name]);
    } else {
        input = h('input', {class: 'input', type: 'number', name, value});
    }
    // A label around the one input names it. A group of checkboxes needs a group name instead.
    return h(choices && Array.isArray(value) ? 'div' : 'label', {class: 'field', role: choices && Array.isArray(value) && 'group', 'aria-label': choices && Array.isArray(value) && settings.help[name]},
        h('span', {class: 'name'}, settings.help[name]), input);
}

function collect(form) {
    const values = {};
    for (const [name, old] of Object.entries(settings.values)) {
        const inputs = $$(`[name="${name}"]`, form);
        if (!inputs.length) continue;  // the topics have a panel of their own
        if (typeof old === 'boolean') values[name] = inputs[0].checked;
        else if (inputs.length === 1 && inputs[0].dataset.list) values[name] = inputs[0].value;
        else if (Array.isArray(old)) values[name] = inputs.filter(i => i.checked).map(i => i.value);
        else values[name] = inputs[0].value;
    }
    return values;
}

function keyRow([name, [label, link, about]]) {
    const input = h('input', {class: 'input', type: 'password', autocomplete: 'off', placeholder: 'Paste a new key', 'aria-label': `${label} key`});
    return h('form', {onsubmit: async event => {
        event.preventDefault();
        if (await attempt(() => api(`/api/keys/${name}`, {method: 'PUT', body: {value: input.value}}), `${label} key saved`)) drawAll();
    }},
        h('div', {class: 'bar'}, h('b', {}, outside(link, `${label} ↗`)), settings.keys[name] ? badge('set', 'good') : badge('not set')),
        h('p', {class: 'dim small'}, about),
        h('div', {class: 'pair'}, input, h('button', {class: 'btn'}, 'Save')));
}

function drawSchedule() {
    const job = settings.schedule;
    $('#subhead').textContent = job.loaded ? `Daily run at ${job.times.join(', ')} ${job.zone}` : 'Daily run off';
    drawNextRun(job);
    show('#schedule',
        h('p', {}, job.loaded ? `On, every day at ${job.times.join(', ')} ${job.zone}.` : 'Off.', ' ',
            job.last_exit ? h('span', {class: 'bad'}, `The last run ended with an error (${job.last_exit}).`) : null),
        h('p', {class: 'dim small'}, 'Turn it on, or apply a new time, with ', h('code', {}, 'terraintel schedule on'),
            '. Turn it off with ', h('code', {}, 'terraintel schedule off'), '.'),
        h('p', {class: 'dim small'}, 'Your data is in ', h('code', {}, settings.data_folder)));
}

async function drawSources() {
    const {last_run: last} = await api('/api/status');
    if (!last) return show('#sources', h('p', {class: 'dim'}, 'No run yet.'));
    show('#sources', h('p', {class: 'dim'}, `${when(last.started_at)}: ${plural(last.new_articles, 'new article')}`),
        last.sources.map(source => h('div', {}, h('div', {class: 'bar'}, h('b', {}, NAMES[source.name] || source.name),
            badge(source.status === 'ok' ? plural(source.found, 'article') : source.status, {ok: 'good', partial: 'warn', failed: 'bad'}[source.status])),
        source.note && h('p', {class: 'dim small'}, source.note),
        source.feeds.length > 0 && h('details', {}, h('summary', {class: 'dim small'}, plural(source.feeds.length, 'feed')),
            h('div', {class: 'scroll'}, h('table', {}, h('tbody', {}, source.feeds.map(f => h('tr', {}, h('td', {}, f.name), h('td', {class: 'num'}, String(f.items)),
                h('td', {}, f.status === 'ok' ? badge('ok', 'good') : badge(f.note || f.status, 'warn')))))))))),
        last.claude && h('p', {class: 'dim'}, `Claude: ${plural(last.claude.requests, 'request')}, about $${last.claude.cost_usd.toFixed(2)}`));
}

const drawAll = () => load('#fields', async () => {
    settings = await api('/api/settings');
    readLevels(settings);
    show('#fields', Object.keys(settings.values).filter(name => !['topics', 'excluded_topics'].includes(name)).map(field),
        h('button', {class: 'btn primary'}, 'Save'));
    show('#keys', Object.entries(KEY_LINKS).map(keyRow));
    drawSchedule();
    await drawSources();
    show('#chooser', ...topicChooser((await api('/api/stats')).topics));
});

$('#form').addEventListener('submit', async event => {
    event.preventDefault();
    const saved = await attempt(() => api('/api/settings', {method: 'PUT', body: collect(event.target)}), 'Settings saved');
    if (saved) { settings.values = saved.values; }
});
document.addEventListener('run-finished', () => attempt(drawSources));
drawAll();
