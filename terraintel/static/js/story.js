'use strict';

const storyId = Number($('#story').dataset.id);
const chosen = new Set();
let correcting = location.hash === '#grouping';

const CORRECTIONS = {
    different: 'Kept as a separate story from', related: 'Always shares an entry with', unrelated: 'Never shares an entry with',
};

function groupingCard(story) {
    const all = story.articles.map(a => a.id);
    const button = (text, action, attributes = {}) => h('button', {class: 'btn', onclick: action, ...attributes}, text);
    return h('section', {class: 'card topics', id: 'grouping'}, h('h2', {class: 'label hot'}, 'Change grouping'), h('div', {class: 'stack'},
        h('div', {class: 'buttons'},
            button('Merge with another story…', () => moveArticles(all, storyId, true)),
            button('Share an entry with…', () => chooseEntry(storyId)),
            story.related.length > 0 && button('Give it an entry of its own', () => leaveEntry(storyId))),
        h('p', {class: 'dim small'}, 'Merge when both report the same event. Share an entry when they are developments in one situation.'),
        all.length > 1 && h('div', {class: 'bar'}, h('p', {}, 'To take articles out, tick the ones below that do not belong.'),
            button('Move ticked articles…', () => moveArticles([...chosen], storyId), {id: 'move-chosen', disabled: true})),
        story.corrections.length > 0 && h('div', {}, h('b', {}, 'Your corrections'),
            h('ul', {class: 'rows'}, story.corrections.map(one => h('li', {class: 'row'},
                h('span', {}, `${CORRECTIONS[one.kind]} `, h('a', {class: 'link', href: `/story/${one.id}`}, one.headline)),
                h('button', {class: 'quiet', onclick: () => forget(one)}, 'Forget this')))))));
}

async function forget(one) {
    const done = await attempt(() => api(`/api/stories/${storyId}/corrections/${one.id}`, {method: 'DELETE'}),
        'Forgotten. Later runs will decide for themselves.');
    if (done) loadStory();
}

function tickable(article) {
    const box = h('input', {type: 'checkbox', class: 'tick', onchange: () => {
        if (box.checked) chosen.add(article.id); else chosen.delete(article.id);
        $('#move-chosen').disabled = chosen.size === 0 || chosen.size === $$('.tick').length;
    }});
    return articleCard(article, h('label', {class: 'check'}, box, 'Does not belong here'));
}

const loadStory = () => load('#story', async () => {
    const story = await api(`/api/stories/${storyId}`);
    chosen.clear();
    $('h1').textContent = story.headline;
    $('#subhead').textContent = [story.topics.slice(0, 2).map(capital).join(' + '), country(story.country)].filter(Boolean).join(' / ');
    const fact = (name, value, title) => value && h('div', {}, h('span', {class: 'label'}, name), h('b', {title}, value));
    const several = story.articles.length > 1;
    show('#story',
        h('section', {class: 'card stats'},
            h('div', {class: 'figures'},
                fact('Significance', story.significance && [String(story.significance), h('small', {}, '/10')]),
                fact('Outlets', story.source_count.toLocaleString()), fact('Articles', story.article_count.toLocaleString()),
                fact('First seen', ago(story.first_published), when(story.first_published)),
                fact('Latest', ago(story.last_published), when(story.last_published))),
            h('button', {class: 'btn', 'aria-expanded': String(correcting), onclick: () => { correcting = !correcting; loadStory(); }},
                correcting ? 'Done' : 'Change grouping')),
        correcting && groupingCard(story),
        (story.summary || story.why_it_matters || story.coverage_note || story.entities.length > 0) && h('section', {class: 'card stack'},
            story.summary && h('p', {class: 'lead'}, story.summary),
            story.why_it_matters && h('p', {class: 'why'}, h('b', {}, 'Why it matters: '), story.why_it_matters),
            story.coverage_note && h('p', {class: 'why'}, h('b', {}, 'How coverage differs: '), story.coverage_note),
            story.entities.length > 0 && h('div', {class: 'badges names'}, story.entities.map(e => badge(e.name)))),
        story.related.length > 0 && h('section', {class: 'card'}, h('h2', {class: 'label'}, 'Related stories'), h('ul', {class: 'rows'}, storyRows(story.related))),
        h('h2', {class: 'label section'}, 'Coverage, newest first'),
        h('div', {class: 'cards'}, correcting && several ? story.articles.map(tickable) : articleCards(story.articles)));
});

document.addEventListener('regrouped', ({detail}) => {
    if (detail.gone && detail.from === storyId) location.href = `/story/${detail.moved}`;
    else loadStory();
});
loadStory();
