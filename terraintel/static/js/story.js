'use strict';

load('#story', async () => {
    const story = await api(`/api/stories/${$('#story').dataset.id}`);
    show('#story',
        meta(story.topics.map(t => badge(t)), country(story.country),
            plural(story.source_count, 'outlet'), plural(story.article_count, 'article'),
            story.significance && `Significance ${story.significance}/10`,
            `First seen ${when(story.first_published)}`),
        story.summary && h('p', {class: 'overview'}, story.summary),
        story.why_it_matters && h('p', {class: 'overview'}, h('b', {class: 'text-primary'}, 'Why it matters: '), story.why_it_matters),
        story.coverage_note && h('p', {class: 'overview'}, h('b', {class: 'text-primary'}, 'How coverage differs: '), story.coverage_note),
        story.entities.length > 0 && h('div', {class: 'chips'}, story.entities.map(e => badge(e.name))),
        story.related.length > 0 && h('div', {class: 'card mt-4'}, h('div', {class: 'card-header'}, icon('link-45deg'), ' Related stories'),
            h('div', {class: 'story'}, storyLinks(story.related))),
        h('div', {class: 'card mt-4'}, h('div', {class: 'card-header'}, icon('newspaper'), ' Coverage, newest first'),
            story.articles.map(articleCard)));
});
