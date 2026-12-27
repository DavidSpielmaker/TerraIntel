'use strict';

function itemCard(item) {
    const change = (action, done) => attempt(async () => { await action(); await loadItems(); }, done);
    return h('article', {class: item.enabled ? 'card item' : 'card item paused'},
        tagLine(item.category, '', !item.enabled && 'paused'),
        h('h3', {}, h('a', {href: `/entity/${item.id}`}, item.name)),
        h('p', {}, item.search_phrases.join(', ')),
        h('div', {class: 'foot'}, h('span', {}, `${plural(item.article_count, 'article')}, ${item.recent_count} in 24 hours`),
            h('div', {class: 'buttons'}, h('button', {class: 'btn', onclick: () => change(
                () => api(`/api/custom-entities/${item.id}/toggle`, {method: 'POST'}))}, item.enabled ? 'Pause' : 'Resume'),
            h('button', {class: 'btn danger', onclick: () => {
                if (confirm(`Stop following ${item.name}? Its articles stay.`)) {
                    change(() => api(`/api/custom-entities/${item.id}`, {method: 'DELETE'}), 'Removed');
                }
            }}, 'Remove'))));
}

const loadItems = () => load('#items', async () => {
    const data = await api('/api/custom-entities');
    if (!$('#category').options.length) options('#category', data.categories);
    show('#items', data.entities.length ? data.entities.map(itemCard) : empty('Nothing followed yet.'));
    $('#subhead').textContent = `${data.entities.length} followed`;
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
