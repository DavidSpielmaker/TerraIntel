'use strict';

const opened = new Set();  // stories showing more than usual, so that they stay open when the list is drawn again
let counts = {}, drawing = 0;

/* What a story is about. A second topic is named only if it is why the story ranks higher. */
function about(story) {
    const [first, second] = story.topics.length ? story.topics : [story.category || 'other'];
    const hot = [first, second].some(topic => levels[topic] === 'priority');
    return [levels[first] !== 'priority' && hot ? `${first} + ${second}` : first, hot];
}

const outlets = story => `${story.source_count > 1 ? plural(story.source_count, 'outlet') : story.outlets[0]}, ${ago(story.last_published)}`;
const outletNames = story => `${story.outlets.join(', ')}. Latest: ${when(story.last_published)}`;
const why = story => story.why_it_matters && h('p', {class: 'why'}, h('b', {}, 'Why it matters: '), story.why_it_matters);

function developments(story) {
    const all = story.developments;
    if (!all.length) return null;
    const list = h('ul', {class: 'rows'});
    const draw = () => {
        const open = opened.has(story.id), short = all.length > 3 && !open;
        show(list, storyRows(short ? all.slice(0, 2) : all, one => leaveEntry(one.id)),
            all.length > 3 && h('li', {}, h('button', {class: 'toggle label', 'aria-expanded': String(open), onclick: () => {
                if (open) opened.delete(story.id); else opened.add(story.id);
                draw();
                $('.toggle', list).focus();
            }}, open ? 'Show fewer' : `Show ${all.length - 2} more`)));
    };
    draw();
    return list;
}

function storyCard(story, position, major = false) {
    const [topic, hot] = about(story);
    return h('article', {class: major ? 'card item major' : 'card item'},
        tagLine(`${position}\u2002${topic}`, story.country, rating(story.significance), hot),
        h('h3', {}, story.developments.length ? story.headline : h('a', {href: `/story/${story.id}`}, story.headline)),
        story.summary && h('p', {}, story.summary),
        why(story),
        developments(story),
        h('div', {class: 'foot'}, h('span', {title: outletNames(story)}, outlets(story)),
            h('a', {class: 'quiet', href: `/story/${story.id}#grouping`}, 'Change grouping')));
}

/* Further down the list a story starts as a headline, and opens in place. */
function smallCard(story, position) {
    const [topic, hot] = about(story);
    const card = h('article', {class: 'card compact'});
    const draw = () => {
        const open = opened.has(story.id);
        show(card, h('h3', {}, h('button', {'aria-expanded': String(open), onclick: () => {
            if (open) opened.delete(story.id); else opened.add(story.id);
            draw();
            $('h3 button', card).focus();
        }}, h('span', {class: hot ? 'label hot' : 'label'}, [`${position}\u2002${topic}`, country(story.country)].filter(Boolean).join(' / ')), story.headline)),
        open && story.summary && h('p', {class: 'more'}, story.summary),
        open && why(story),
        open && story.developments.length > 0 && h('ul', {class: 'rows'}, storyRows(story.developments, one => leaveEntry(one.id))),
        open && h('div', {class: 'buttons links'}, !story.developments.length && h('a', {class: 'quiet', href: `/story/${story.id}`}, 'Open story'),
            h('a', {class: 'quiet', href: `/story/${story.id}#grouping`}, 'Change grouping')),
        h('div', {class: 'foot'}, h('span', {title: outletNames(story)}, outlets(story)), rating(story.significance)));
    };
    draw();
    return card;
}

function glance({overview, overview_at: at}) {
    const fresh = Date.now() - new Date(at) < 24 * 3600 * 1000;
    return h('section', {class: 'card glance'}, h('h2', {class: 'label'}, fresh ? 'Today at a glance' : `At a glance, ${day(at)}`), h('p', {}, overview));
}

const loadStories = () => load('#stories', async () => {
    const mine = ++drawing;
    const query = new URLSearchParams({hours: $('#hours').value, topic: $('#topic').value, country: $('#country').value});
    const data = await api(`/api/stories?${query}`);
    if (mine !== drawing) return;
    const filtered = Boolean($('#topic').value || $('#country').value);
    const position = index => String(index + 1).padStart(2, '0');
    const {stories} = data;
    if (!stories.length) {
        return show('#stories', empty(filtered ? 'No stories match. Choose another topic or place.'
            : 'No stories in this period. Choose “Fetch news” to get some.'));
    }
    show('#stories',
        h('div', {class: 'split'}, storyCard(stories[0], position(0), true), data.overview && !filtered && glance(data)),
        stories.length > 1 && h('div', {class: 'cards'}, stories.slice(1, 9).map((story, i) => storyCard(story, position(i + 1)))),
        stories.length > 9 && [h('h2', {class: 'label section'}, 'More stories'),
            h('div', {class: 'cards small'}, stories.slice(9).map((story, i) => smallCard(story, position(i + 9))))]);
});

function drawPicked() {
    const [first, hidden] = [topicsAt('priority'), topicsAt('hidden')];
    show('#picked', first.length ? first.map(topic => h('span', {class: 'pick'}, capital(topic), h('span', {class: 'num'}, String(counts[topic] || 0))))
        : h('span', {class: 'dim'}, 'None chosen.'),
    hidden.length > 0 && h('span', {class: 'dim'}, `Hidden: ${hidden.map(capital).join(', ')}`));
}

async function loadNumbers() {
    const [stats, {last_run: last}] = await Promise.all([api('/api/stats'), api('/api/status')]);
    counts = stats.topics;
    $('#subhead').textContent = `${plural(stats.recent_stories, 'Story', 'Stories')} / ${plural(stats.recent_articles, 'Article')}`;
    $('#subhead').title = 'In the last 24 hours';
    const troubled = Boolean(last && last.problems.length);
    $('#problems').hidden = !troubled;
    show('#problems', troubled && h('div', {class: last.status === 'failed' ? 'note bad' : 'note warn'},
        h('b', {}, last.status === 'failed' ? 'The last run failed' : 'The last run had problems'),
        h('ul', {}, last.problems.map(problem => h('li', {}, problem)))));
}

function drawTopics() {
    drawPicked();
    show('#chooser', ...topicChooser(counts));
}

$('#change-topics').addEventListener('click', event => {
    const open = $('#chooser').hidden;
    $('#chooser').hidden = !open;
    event.target.setAttribute('aria-expanded', String(open));
    event.target.textContent = open ? 'Done' : 'Change topics';
});
for (const id of ['#hours', '#topic', '#country']) $(id).addEventListener('change', loadStories);
document.addEventListener('regrouped', loadStories);
document.addEventListener('topics-changed', () => { drawPicked(); loadStories(); });
document.addEventListener('run-finished', () => { loadStories(); attempt(async () => { await loadNumbers(); drawTopics(); }); });

$('h1').textContent = new Date().toLocaleDateString([], {weekday: 'long', day: 'numeric', month: 'long'});
attempt(async () => {
    const filters = await api('/api/filters');
    options('#topic', filters.topics, capital);
    options('#country', filters.story_countries, country);
    $('#country').hidden = filters.story_countries.length === 0;
});
attempt(async () => {
    const settings = await api('/api/settings');
    readLevels(settings);
    drawNextRun(settings.schedule);
}).then(() => {
    loadStories();
    attempt(async () => { await loadNumbers(); drawTopics(); });
});
