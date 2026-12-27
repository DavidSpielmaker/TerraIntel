/* Choosing which topics come first and which stay out. Every change is saved at once. */
'use strict';

const LEVELS = {priority: 'Priority', normal: 'Normal', hidden: 'Hide'};
let levels = {}, savedLevels = {}, saving = Promise.resolve();

const topicsAt = level => Object.keys(levels).filter(topic => levels[topic] === level);

function readLevels({values, choices}) {
    savedLevels = levels = Object.fromEntries(choices.topics.map(topic => [topic,
        values.excluded_topics.includes(topic) ? 'hidden' : values.topics.includes(topic) ? 'priority' : 'normal']));
}

function drawLevels() {
    for (const button of $$('[data-level]')) button.setAttribute('aria-pressed', String(levels[button.dataset.topic] === button.dataset.level));
}

/* Saves go one after another, so the last choice is the one that stays. Pages listen for topics-changed. */
function setLevel(topic, level) {
    if (levels[topic] === level) return;
    levels = {...levels, [topic]: level};
    drawLevels();
    const wanted = levels;
    const body = {topics: topicsAt('priority'), excluded_topics: topicsAt('hidden')};
    saving = saving.then(async () => {
        try {
            await api('/api/settings', {method: 'PUT', body});
            savedLevels = wanted;
        } catch (error) {
            toast(`Not saved. ${error.message}`, true);
            levels = savedLevels;
            drawLevels();
        }
        document.dispatchEvent(new CustomEvent('topics-changed'));
    });
}

function topicChooser(counts) {
    return [h('p', {}, 'Priority topics rank higher and are labeled in orange. Hidden topics stay out of your brief. ',
        'The numbers count stories from the last 24 hours. Changes are saved at once.'),
    h('div', {class: 'topic-grid'}, Object.keys(levels).map(topic => h('div', {class: 'topic', role: 'group', 'aria-label': capital(topic)},
        h('b', {}, `${capital(topic)} `, h('span', {class: 'num'}, String(counts[topic] || 0))),
        h('span', {}, Object.entries(LEVELS).map(([level, text]) => h('button', {type: 'button', class: 'btn', 'data-topic': topic,
            'data-level': level, 'aria-pressed': String(levels[topic] === level), onclick: () => setLevel(topic, level)}, text))))))];
}
