/* Correcting the grouping: moving articles between stories, and stories between entries. */
'use strict';

/* Pages listen for this and load their content again. */
const regrouped = detail => document.dispatchEvent(new CustomEvent('regrouped', {detail}));

/* The change is saved by now. New summaries take Claude a few seconds, so they follow. */
async function rewrite(stories) {
    const result = await attempt(() => api('/api/stories/rewrite', {method: 'POST', body: {stories}}));
    if (!result) return;
    result.problems.forEach(problem => toast(problem, true));
    regrouped({});
}

/* Let the reader choose a story, by likeness or by searching. `extra` goes above the list. */
function chooseStory(title, about, choose, extra) {
    const list = h('div', {class: 'choices'}, h('p', {class: 'text-muted'}, 'Loading…'));
    const search = h('input', {class: 'form-control', type: 'search', placeholder: 'Search stories by headline', 'aria-label': 'Search stories'});
    let latest = 0, typing;
    const find = () => load(list, async () => {
        const mine = ++latest;
        const {stories} = await api(`/api/stories/find?${new URLSearchParams({...about, q: search.value})}`);
        if (mine !== latest) return;
        show(list, stories.length ? stories.map(story => h('button', {class: 'choice', onclick: () => choose(story)},
            h('b', {}, story.headline),
            h('span', {}, `${plural(story.article_count, 'article')} · ${story.outlets.slice(0, 3).join(', ')} · ${ago(story.last_published)}`)))
            : h('p', {class: 'text-muted'}, 'No story from that week matches.'));
    });
    search.addEventListener('input', () => { clearTimeout(typing); typing = setTimeout(find, 250); });
    openDialog(title, h('div', {class: 'stack'}, extra, search, list));
    find();
}

async function sendMove(articles, story, from) {
    const result = await attempt(() => api('/api/articles/move', {method: 'POST', body: {articles, story}}));
    if (!result) return;
    if ($('#dialog').open) $('#dialog').close();
    // Undoing goes back to the old story, or makes it anew if nothing was left of it.
    toast(`${plural(articles.length, 'article')} moved. Later runs will keep this.`, false,
        from && (() => sendMove(articles, result.came_from, null)));
    regrouped({moved: result.story, from, gone: from && result.came_from === null});
    rewrite(result.rewrite);
}

function moveArticles(articles, from, whole = false) {
    const about = {articles: articles.join(',')};
    if (from) about.story = from;
    chooseStory(articles.length === 1 ? 'Where does this article belong?' : `Where do these ${articles.length} articles belong?`,
        about, story => sendMove(articles, story.id, from),
        !whole && h('div', {}, h('button', {class: 'btn btn-secondary', onclick: () => sendMove(articles, null, from)},
            icon('plus-lg'), articles.length === 1 ? ' A story of its own' : ' A new story of their own')));
}

async function shareEntry(story, other) {
    const result = await attempt(() => api(`/api/stories/${story}/entry`, {method: 'POST', body: {with: other}}));
    if (!result) return;
    if ($('#dialog').open) $('#dialog').close();
    toast('These now share an entry in your brief.', false, () => leaveEntry(story));
    regrouped({});
    rewrite(result.rewrite);
}

async function leaveEntry(story) {
    const result = await attempt(() => api(`/api/stories/${story}/entry`, {method: 'POST', body: {with: null}}));
    if (!result) return;
    toast('It now has an entry of its own.', false, () => shareEntry(story, result.others[0]));
    regrouped({});
    rewrite(result.rewrite);
}

const chooseEntry = story => chooseStory('Which story should it share an entry with?', {story}, other => shareEntry(story, other.id));
