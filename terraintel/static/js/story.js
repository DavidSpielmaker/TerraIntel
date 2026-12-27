'use strict';

const storyId = Number($('#story').dataset.id);
const chosen = new Set();
let correcting = location.hash === '#grouping';

const CORRECTIONS = {
    different: 'Kept as a separate story from', related: 'Always shares an entry with', unrelated: 'Never shares an entry with',
};

function groupingCard(story) {
    const all = story.articles.map(a => a.id);
    const button = (text, action, attributes = {}) => h('button', {class: 'btn btn-sm btn-secondary', onclick: action, ...attributes}, text);
    return h('div', {class: 'card mt-4', id: 'grouping'},
        h('div', {class: 'card-header'}, icon('diagram-3'), ' Change grouping'),
        h('div', {class: 'story stack'},
            all.length > 1 && h('div', {}, h('p', {}, 'Tick the articles below that do not belong in this story.'),
                h('div', {class: 'd-flex gap-2 flex-wrap mt-3'},
                    button('Move ticked articles…', () => moveArticles([...chosen], storyId), {id: 'move-chosen', disabled: true}))),
            h('div', {class: 'd-flex gap-2 flex-wrap'},
                button('Merge with another story…', () => moveArticles(all, storyId, true)),
                button('Share an entry with…', () => chooseEntry(storyId)),
                story.related.length > 0 && button('Give it an entry of its own', () => leaveEntry(storyId))),
            h('p', {class: 'text-muted'}, 'Merge when both report the same event. Share an entry when they are developments in one situation.'),
            story.corrections.length > 0 && h('div', {}, h('b', {}, 'Your corrections'),
                h('ul', {class: 'developments'}, story.corrections.map(one => h('li', {}, `${CORRECTIONS[one.kind]} `,
                    h('a', {href: `/story/${one.id}`}, one.headline), ' ',
                    h('button', {class: 'quiet', onclick: () => forget(one)}, 'Forget this')))))));
}

async function forget(one) {
    const done = await attempt(() => api(`/api/stories/${storyId}/corrections/${one.id}`, {method: 'DELETE'}),
        'Forgotten. Later runs will decide for themselves.');
    if (done) loadStory();
}

function tickable(article) {
    const card = articleCard(article);
    const box = h('input', {type: 'checkbox', class: 'tick', 'aria-label': `Tick: ${article.title}`, onchange: () => {
        if (box.checked) chosen.add(article.id); else chosen.delete(article.id);
        $('#move-chosen').disabled = chosen.size === 0 || chosen.size === $$('.tick').length;
    }});
    card.classList.add('has-tick');
    card.prepend(box);
    return card;
}

const loadStory = () => load('#story', async () => {
    const story = await api(`/api/stories/${storyId}`);
    chosen.clear();
    $('h1').textContent = story.headline;
    const several = story.articles.length > 1;
    show('#story',
        meta(story.topics.map(t => badge(t)), country(story.country),
            plural(story.source_count, 'outlet'), plural(story.article_count, 'article'),
            story.significance && `Significance ${story.significance}/10`,
            `First seen ${when(story.first_published)}`,
            h('button', {class: 'quiet', 'aria-expanded': String(correcting), onclick: () => { correcting = !correcting; loadStory(); }},
                correcting ? 'Done changing' : 'Change grouping')),
        story.summary && h('p', {class: 'overview'}, story.summary),
        story.why_it_matters && h('p', {class: 'overview'}, h('b', {class: 'text-primary'}, 'Why it matters: '), story.why_it_matters),
        story.coverage_note && h('p', {class: 'overview'}, h('b', {class: 'text-primary'}, 'How coverage differs: '), story.coverage_note),
        story.entities.length > 0 && h('div', {class: 'chips'}, story.entities.map(e => badge(e.name))),
        correcting && groupingCard(story),
        story.related.length > 0 && h('div', {class: 'card mt-4'}, h('div', {class: 'card-header'}, icon('link-45deg'), ' Related stories'),
            h('div', {class: 'story'}, storyLinks(story.related))),
        h('div', {class: 'card mt-4'}, h('div', {class: 'card-header'}, icon('newspaper'), ' Coverage, newest first'),
            story.articles.map(correcting && several ? tickable : articleCard)));
});

document.addEventListener('regrouped', ({detail}) => {
    if (detail.gone && detail.from === storyId) location.href = `/story/${detail.moved}`;
    else loadStory();
});
loadStory();
