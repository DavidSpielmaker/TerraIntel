'use strict';

const LABELS = {PERSON: 'person', ORG: 'organization', GPE: 'place', EVENT: 'event', PRODUCT: 'product'};
const form = $('#filters');

const showEntity = entity => attempt(async () => {
    const data = await api(`/api/articles?entity=${entity.id}&per_page=30`);
    openDialog(entity.name, h('p', {class: 'text-muted mb-3'}, plural(data.total, 'article')), data.articles.map(articleCard));
});

const loadEntities = (page = 1) => load('#entities', async () => {
    const query = new URLSearchParams([...new FormData(form)].filter(([, value]) => value));
    query.set('page', page);
    const data = await api(`/api/entities?${query}`);
    $('#count-all').textContent = Object.values(data.counts).reduce((a, b) => a + b, 0).toLocaleString();
    for (const kind of ['PERSON', 'ORG', 'GPE']) $(`#count-${kind}`).textContent = (data.counts[kind] || 0).toLocaleString();
    $('#old').hidden = !data.old_extractor || data.total === 0;
    show('#entities', data.entities.length === 0 ? h('p', {class: 'text-muted'}, 'No entities match.')
        : h('table', {class: 'table'},
            h('thead', {}, h('tr', {}, ['Name', 'Kind', 'Articles', 'Mentions', 'First seen', 'Last seen'].map(t => h('th', {}, t)))),
            h('tbody', {}, data.entities.map(e => h('tr', {},
                h('td', {}, h('a', {href: '#', onclick: event => { event.preventDefault(); showEntity(e); }}, e.name)),
                h('td', {}, badge(LABELS[e.type] || e.type)), h('td', {}, e.article_count.toLocaleString()),
                h('td', {}, e.total_mentions.toLocaleString()), h('td', {class: 'nowrap'}, day(e.first_seen)),
                h('td', {class: 'nowrap'}, day(e.last_seen)))))));
    pager('#pager', data, loadEntities);
});

let typing;
form.addEventListener('input', () => { clearTimeout(typing); typing = setTimeout(loadEntities, 300); });
form.addEventListener('submit', event => { event.preventDefault(); loadEntities(); });
loadEntities();
