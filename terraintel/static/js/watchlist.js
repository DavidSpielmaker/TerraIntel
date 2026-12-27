'use strict';

const KINDS = {Person: '👤', Organization: '🏢', Topic: '💬', Location: '📍', Custom: '⭐'};

function itemCard(item) {
    const change = (action, done) => attempt(async () => { await action(); await loadItems(); }, done);
    return h('div', {class: 'col-md-4'}, h('div', {class: item.enabled ? 'card' : 'card dim'}, h('div', {class: 'card-body stack'},
        h('h5', {}, h('a', {href: `/entity/${item.id}`}, `${KINDS[item.category] || '⭐'} ${item.name}`)),
        h('p', {}, plural(item.article_count, 'article'), h('span', {class: 'text-muted'}, ` · ${item.recent_count} in 24 hours`)),
        h('p', {class: 'text-muted'}, h('small', {}, item.search_phrases.join(', '))),
        h('div', {class: 'd-flex gap-2'},
            h('button', {class: 'btn btn-sm btn-outline-secondary', onclick: () => change(
                () => api(`/api/custom-entities/${item.id}/toggle`, {method: 'POST'}))}, item.enabled ? 'Pause' : 'Resume'),
            h('button', {class: 'btn btn-sm btn-outline-danger', onclick: () => {
                if (confirm(`Stop following ${item.name}? Its articles stay.`)) {
                    change(() => api(`/api/custom-entities/${item.id}`, {method: 'DELETE'}), 'Removed');
                }
            }}, 'Remove')))));
}

const loadItems = () => load('#items', async () => {
    const data = await api('/api/custom-entities');
    if (!$('#category').options.length) options('#category', data.categories);
    show('#items', data.entities.length ? data.entities.map(itemCard) : note('Nothing followed yet.'));
});

$('#add').addEventListener('submit', async event => {
    event.preventDefault();
    const name = $('#name').value.trim();
    const phrases = $('#phrases').value.split(',').map(p => p.trim()).filter(Boolean);
    const added = await attempt(() => api('/api/custom-entities', {method: 'POST',
        body: {name, search_phrases: phrases.length ? phrases : [name], category: $('#category').value}}), `Following ${name}`);
    if (added) { event.target.reset(); loadItems(); }
});
loadItems();
