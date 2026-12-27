'use strict';

const DELIVERY = {cli: 'desktop notification', email: 'email', webhook: 'webhook', slack: 'Slack', discord: 'Discord'};
const FIELDS = {
    keyword: {label: 'Words, separated by commas', field: 'keywords', read: v => v.split(',').map(w => w.trim()).filter(Boolean)},
    entity: {label: 'Name', field: 'entity_name', read: v => v.trim()},
    topic: {label: 'Topic', field: 'topic', read: v => v},
    volume: {label: 'Articles in 24 hours', field: 'threshold', read: v => Number(v)},
};
let topics = [];

function describe(alert) {
    const c = alert.conditions;
    const least = c.min_articles || c.min_mentions || 1;
    const what = {keyword: () => `words: ${[].concat(c.keywords || []).join(', ')}`, entity: () => `mentions of ${c.entity_name}`,
        topic: () => `topic: ${c.topic}`, volume: () => `at least ${c.threshold} articles${c.topic ? ` about ${c.topic}` : ''}`,
        sentiment: () => `${c.sentiment} articles about ${c.entity_or_topic}`}[alert.type];
    return [what ? capital(what()) : alert.type, alert.type !== 'volume' && least > 1 && `at least ${least} articles`,
        `within ${c.time_window_hours || 24} hours`, alert.country && `in ${country(alert.country)}`].filter(Boolean).join(', ');
}

const showHistory = alert => attempt(async () => {
    const {triggers} = await api(`/api/alerts/${alert.id}/triggers`);
    openDialog(`${alert.name}: history`, triggers.length === 0 ? note('It has not fired yet.') : h('div', {class: 'scroll'}, h('table', {},
        h('thead', {}, h('tr', {}, ['When', 'Why', 'Delivered'].map(t => h('th', {}, t)))),
        h('tbody', {}, triggers.map(t => h('tr', {}, h('td', {class: 'nowrap'}, when(t.triggered_at)), h('td', {}, t.reason),
            h('td', {}, t.delivered ? badge('yes', 'good') : badge(t.error || 'no', 'bad'))))))));
});

function alertCard(alert) {
    const change = (action, done) => attempt(async () => { await action(); await loadAlerts(); }, done);
    return h('article', {class: alert.enabled ? 'card item' : 'card item paused'},
        tagLine(DELIVERY[alert.delivery_method] || alert.delivery_method, '', alert.enabled ? 'on' : 'off'),
        h('h3', {}, alert.name), h('p', {}, describe(alert)),
        h('div', {class: 'foot'},
            h('span', {}, [`Fired ${plural(alert.trigger_count, 'time')}`, alert.last_triggered && `last ${ago(alert.last_triggered)}`].filter(Boolean).join(', ')),
            h('div', {class: 'buttons'},
                h('button', {class: 'btn', onclick: () => showHistory(alert)}, 'History'),
                h('button', {class: 'btn', onclick: () => change(
                    () => api(`/api/alerts/${alert.id}/toggle`, {method: 'POST'}))}, alert.enabled ? 'Turn off' : 'Turn on'),
                h('button', {class: 'btn danger', onclick: () => {
                    if (confirm(`Delete the alert "${alert.name}" and its history?`)) {
                        change(() => api(`/api/alerts/${alert.id}`, {method: 'DELETE'}), 'Deleted');
                    }
                }}, 'Delete'))));
}

const loadAlerts = () => load('#alerts', async () => {
    const {alerts} = await api('/api/alerts');
    show('#alerts', alerts.length ? alerts.map(alertCard) : empty('No alerts yet.'));
    $('#subhead').textContent = `${plural(alerts.length, 'Alert')} / ${alerts.filter(alert => alert.enabled).length} on`;
});

function drawValue() {
    const type = $('#type').value;
    $('#value-label').textContent = FIELDS[type].label;
    show('#value-slot', type === 'topic'
        ? h('select', {class: 'select', id: 'value'}, topics.map(t => h('option', {value: t}, capital(t))))
        : h('input', {class: 'input', id: 'value', required: true, type: type === 'volume' ? 'number' : 'text', min: 1}));
}

$('#type').addEventListener('change', drawValue);
$('#add').addEventListener('submit', async event => {
    event.preventDefault();
    const type = $('#type').value;
    const conditions = {time_window_hours: 24, min_articles: 1, [FIELDS[type].field]: FIELDS[type].read($('#value').value)};
    if (await attempt(() => api('/api/alerts', {method: 'POST', body: {name: $('#name').value, type, conditions}}), 'Alert created')) {
        event.target.reset();
        drawValue();
        loadAlerts();
    }
});
drawValue();
attempt(async () => { ({topics} = await api('/api/filters')); drawValue(); });
document.addEventListener('run-finished', loadAlerts);
loadAlerts();
