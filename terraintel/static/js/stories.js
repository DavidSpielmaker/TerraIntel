'use strict';

function storyRow(story) {
    return h('article', {class: 'story'},
        h('h3', {}, story.developments.length ? story.headline : h('a', {href: `/story/${story.id}`}, story.headline)),
        story.summary && h('p', {}, story.summary),
        story.why_it_matters && h('p', {class: 'why'}, h('b', {}, 'Why it matters: '), story.why_it_matters),
        story.developments.length > 0 && storyLinks(story.developments, one => leaveEntry(one.id)),
        meta(badge(story.category), country(story.country),
            h('span', {title: story.outlets.join(', ')},
                story.source_count > 1 ? plural(story.source_count, 'outlet') : story.outlets[0]),
            story.significance && `Significance ${story.significance}/10`,
            h('span', {title: when(story.last_published)}, ago(story.last_published)),
            !story.developments.length && h('a', {class: 'quiet', href: `/story/${story.id}#grouping`}, 'Change grouping')));
}

const loadStories = () => load('#stories', async () => {
    const query = new URLSearchParams({hours: $('#hours').value, topic: $('#topic').value, country: $('#country').value});
    const data = await api(`/api/stories?${query}`);
    const filtered = $('#topic').value || $('#country').value;
    $('#overview-card').hidden = !data.overview || Boolean(filtered);
    $('#overview').textContent = data.overview || '';
    show('#stories', data.stories.length ? data.stories.map(storyRow)
        : h('p', {class: 'story text-muted'}, filtered ? 'No stories match.' : 'No stories in this period. Use the button at the top right to fetch news.'));
});

async function loadNumbers() {
    const stats = await api('/api/stats');
    $('#recent-stories').textContent = stats.recent_stories.toLocaleString();
    $('#recent-articles').textContent = stats.recent_articles.toLocaleString();
    $('#total-articles').textContent = stats.total_articles.toLocaleString();
    const {last_run: last} = await api('/api/status');
    show('#problems', last && last.problems.length > 0 && h('div', {class: 'alert alert-warning mb-4'},
        h('b', {}, last.status === 'failed' ? 'The last run failed' : 'The last run had problems'),
        h('ul', {style: 'margin: 6px 0 0 18px'}, last.problems.map(p => h('li', {}, p)))));
}

attempt(async () => {
    const filters = await api('/api/filters');
    options('#topic', filters.topics, capital);
    options('#country', filters.story_countries, country);
    $('#country').hidden = filters.story_countries.length === 0;
});
for (const id of ['#hours', '#topic', '#country']) $(id).addEventListener('change', loadStories);
document.addEventListener('regrouped', loadStories);
document.addEventListener('run-finished', () => { loadStories(); attempt(loadNumbers); });
loadStories();
attempt(loadNumbers);
