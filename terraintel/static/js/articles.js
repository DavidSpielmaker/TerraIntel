'use strict';

const form = $('#filters');
const loadArticles = (page = 1) => load('#articles', async () => {
    const query = new URLSearchParams([...new FormData(form)].filter(([, value]) => value));
    query.set('page', page);
    const data = await api(`/api/articles?${query}`);
    $('#subhead').textContent = `${plural(data.total, 'Article')}${query.size > 1 ? ' found' : ''}`;
    show('#articles', data.articles.length ? articleCards(data.articles) : empty('No articles match.'));
    pager('#pager', data, p => { loadArticles(p); window.scrollTo(0, 0); });
});

let typing;
form.addEventListener('input', () => { clearTimeout(typing); typing = setTimeout(loadArticles, 300); });
form.addEventListener('submit', event => { event.preventDefault(); loadArticles(); });
attempt(async () => {
    const filters = await api('/api/filters');
    options('[name=topic]', filters.topics, capital);
    options('[name=country]', filters.countries, country);
});
loadArticles();
