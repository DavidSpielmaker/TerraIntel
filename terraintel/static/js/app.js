/* Shared helpers. Pages build their content with h(), which only ever inserts
   text, so a headline containing markup is shown rather than run. */
'use strict';

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

/* h('a', {href, class, onclick}, 'text', child, ...) makes an element. */
function h(tag, attributes = {}, ...children) {
    const element = document.createElement(tag);
    for (const [name, value] of Object.entries(attributes || {})) {
        if (value === null || value === undefined || value === false) continue;
        if (name.startsWith('on')) element.addEventListener(name.slice(2), value);
        else if (name === 'href' || name === 'src') element.setAttribute(name, safeUrl(value));
        else element.setAttribute(name, value === true ? '' : value);
    }
    element.append(...children.flat(Infinity).filter(c => c !== null && c !== undefined && c !== false && c !== ''));
    return element;
}

/* Only web links and paths on this site: never javascript: or data: URLs. */
function safeUrl(url) {
    return /^(https?:\/\/|\/(?!\/))/i.test(String(url).trim()) ? url : '#';
}

/* `kind` is good, bad or warn. */
const badge = (text, kind = '') => h('span', {class: `badge ${kind}`}, text);
const note = (text, kind = '') => h('div', {class: `note ${kind}`}, text);
const empty = text => h('p', {class: 'card empty'}, text);
const outside = (url, ...text) => h('a', {href: url, target: '_blank', rel: 'noopener noreferrer'}, ...text);
const plural = (n, word, many = word + 's') => `${Number(n).toLocaleString()} ${n === 1 ? word : many}`;
/* Links to stories that belong together. `remove` adds a button to take one out. */
const storyRows = (stories, remove) => stories.map(story => h('li', {class: 'row'},
    h('a', {href: `/story/${story.id}`}, story.headline),
    h('span', {class: 'num dim', title: `${story.outlets.join(', ')}, ${ago(story.last_published)}`}, plural(story.article_count, 'article')),
    remove && h('button', {class: 'take-out', title: 'Does not belong here: give it an entry of its own',
        'aria-label': `Take out: ${story.headline}`, onclick: () => remove(story)}, '×')));
const capital = text => text ? text[0].toUpperCase() + text.slice(1) : '';

function show(target, ...content) {
    (typeof target === 'string' ? $(target) : target).replaceChildren(...content.flat(Infinity).filter(Boolean));
}

async function api(path, options = {}) {
    const request = {method: options.method || 'GET', headers: {'X-TerraIntel': '1'}};
    if (options.body !== undefined) {
        request.headers['Content-Type'] = 'application/json';
        request.body = JSON.stringify(options.body);
    }
    let response;
    try {
        response = await fetch(path, request);
    } catch {
        throw new Error('The dashboard is not running');
    }
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
    return data;
}

/* `undo`, if given, adds a button that calls it. */
function toast(text, bad = false, undo = null) {
    const element = h('div', {class: bad ? 'toast bad' : 'toast', role: 'status'}, text,
        undo && h('button', {class: 'btn', onclick: () => { element.remove(); undo(); }}, 'Undo'));
    $('#toasts').append(element);
    setTimeout(() => element.remove(), undo ? 15000 : bad ? 8000 : 4000);
}

/* Run something that may fail, and say so if it does. */
async function attempt(action, success) {
    try {
        const result = await action();
        if (success) toast(success);
        return result;
    } catch (error) {
        toast(error.message, true);
        return undefined;
    }
}

async function load(target, action) {
    try {
        await action();
    } catch (error) {
        show(target, note(error.message, 'bad'));
    }
}

function openDialog(title, ...content) {
    $('#dialog-title').textContent = title;
    show('#dialog-body', ...content);
    if (!$('#dialog').open) $('#dialog').showModal();
    $('#dialog').scrollTop = 0;
}
$('#dialog-close').addEventListener('click', () => $('#dialog').close());
$('#dialog').addEventListener('click', event => { if (event.target === $('#dialog')) $('#dialog').close(); });

const when = value => value ? new Date(value).toLocaleString([], {dateStyle: 'medium', timeStyle: 'short'}) : 'unknown';
const day = value => value ? new Date(value).toLocaleDateString([], {dateStyle: 'medium'}) : '';
function ago(value) {
    if (!value) return 'never';
    const minutes = Math.round((Date.now() - new Date(value)) / 60000);
    if (minutes < 1) return 'just now';
    if (minutes < 60) return `${minutes}m ago`;
    if (minutes < 48 * 60) return `${Math.round(minutes / 60)}h ago`;
    return `${Math.round(minutes / 1440)}d ago`;
}

const names = new Intl.DisplayNames(['en'], {type: 'region'});
function country(code) {
    try { return code ? names.of(code.toUpperCase()) : ''; } catch { return code.toUpperCase(); }
}
function options(select, values, label = v => v) {
    $(select).append(...values.map(v => h('option', {value: v}, label(v))));
}

const TONES = {positive: 'good', negative: 'bad'};
const toneBadge = s => s && s.overall ? badge(s.overall, TONES[s.overall]) : null;

/* The top line of a card: what it is about on the left, and one more fact on the right. */
const tagLine = (about, place, fact, hot = false) => h('div', {class: 'tag'},
    h('span', {class: hot ? 'hot' : ''}, [about, country(place)].filter(Boolean).join(' / ')), fact);

/* Claude's rating of a story, as a bar and in figures. */
function rating(value) {
    if (!value) return null;
    const fill = h('span');
    fill.style.width = `${value * 10}%`;
    return h('span', {class: 'level', title: 'Significance, out of 10'}, h('span', {class: 'meter', 'aria-hidden': 'true'}, fill), `${value}/10`);
}

/* `extra` goes above the headline. */
function articleCard(article, extra) {
    const text = article.description || '';
    const tone = article.sentiment && article.sentiment.overall;
    return h('article', {class: 'card item', 'data-article': article.id},
        tagLine(article.topics.slice(0, 2).join(' + '), article.event_country || article.country,
            tone && h('span', {class: TONES[tone] || ''}, tone)),
        extra,
        h('h3', {}, h('button', {onclick: () => openArticle(article.id)}, article.title)),
        text && h('p', {}, text.length > 320 ? text.slice(0, 320) + '…' : text),
        h('div', {class: 'foot'},
            h('span', {title: when(article.published_at)}, `${article.source || 'Unknown'}, ${ago(article.published_at)}`),
            h('a', {class: 'quiet', href: article.url, target: '_blank', rel: 'noopener noreferrer'}, 'Open original')));
}
const articleCards = articles => articles.map(article => articleCard(article));

function openArticle(id) {
    return attempt(async () => {
        const a = await api(`/api/articles/${id}`);
        const place = [a.city, a.state, country(a.event_country)].filter(Boolean).join(', ');
        openDialog(a.title,
            h('div', {class: 'stack'},
                a.original_title && h('p', {class: 'dim'}, `Original headline: ${a.original_title}`),
                h('p', {class: 'num dim'}, [a.source, when(a.published_at), a.author && `by ${a.author}`, place && `in ${place}`,
                    a.significance && `significance ${a.significance}/10`].filter(Boolean).join(', ')),
                (a.topics.length > 0 || a.sentiment) && h('div', {class: 'badges'}, a.topics.map(t => badge(t)), toneBadge(a.sentiment)),
                a.description && h('p', {class: 'prose'}, a.description),
                a.entities.length > 0 && h('div', {class: 'badges names'}, a.entities.map(e => badge(e.name))),
                a.content && h('details', {}, h('summary', {}, 'Full text'), h('p', {class: 'prose dim'}, a.content)),
                h('div', {class: 'buttons'},
                    h('a', {href: a.url, target: '_blank', rel: 'noopener noreferrer', class: 'btn primary'}, 'Open original'),
                    a.story_id && h('a', {href: `/story/${a.story_id}`, class: 'btn'}, 'Whole story'),
                    a.published_at && h('button', {class: 'btn', onclick: () => moveArticles([a.id], a.story_id)},
                        a.story_id ? 'Wrong story?' : 'Add to a story'))));
    });
}

function pager(target, data, go) {
    show(target, data.pages > 1 && h('div', {class: 'pager'},
        h('button', {class: 'btn', disabled: data.page <= 1, onclick: () => go(data.page - 1)}, 'Previous'),
        `Page ${data.page} of ${data.pages.toLocaleString()}`,
        h('button', {class: 'btn', disabled: data.page >= data.pages, onclick: () => go(data.page + 1)}, 'Next')));
}

/* The panel about runs, on the pages that have one. Every page watches for the end of a run. */
let wasRunning = false, statusTimer;
const clock = value => {
    const date = new Date(value);
    return Date.now() - date < 24 * 3600 * 1000 ? date.toLocaleTimeString([], {hour: '2-digit', minute: '2-digit', hourCycle: 'h23'})
        : date.toLocaleDateString([], {day: 'numeric', month: 'short'});
};

function drawRun({running, stage, last_run: last}) {
    if (!$('#run')) return;
    $('#fetch').disabled = running;
    $('#fetch').textContent = running ? 'Fetching…' : 'Fetch news';
    $('#run-label').textContent = running ? 'Running now' : last && last.status === 'failed' ? 'Last run failed' : 'Last run';
    $('#run-time').textContent = running ? capital(stage || 'starting') : last ? clock(last.finished_at) : 'Never';
    $('#run-time').title = last && !running ? when(last.finished_at) : '';
    $('#run-time').className = last && !running && last.status === 'failed' ? 'bad' : '';
    if (!last) return;
    const read = last.sources.filter(s => s.status !== 'skipped').flatMap(s => s.feeds.length ? s.feeds : [s]);
    $('#run-new').textContent = last.new_articles.toLocaleString();
    show('#run-sources', String(read.filter(s => s.status === 'ok').length), h('small', {}, `/${read.length}`));
}

function drawNextRun({loaded, times}) {
    const now = new Date().toTimeString().slice(0, 5);
    $('#run-next').textContent = loaded && times.length ? times.find(t => t > now) || times[0] : 'Off';
}

async function refreshStatus() {
    clearTimeout(statusTimer);
    let status;
    try {
        status = await api('/api/status');
    } catch {
        if ($('#run')) $('#run-label').textContent = 'Dashboard offline';
        statusTimer = setTimeout(refreshStatus, 60000);
        return;
    }
    drawRun(status);
    if (wasRunning && !status.running) document.dispatchEvent(new CustomEvent('run-finished', {detail: status.last_run}));
    wasRunning = status.running;
    clearTimeout(statusTimer);
    statusTimer = setTimeout(refreshStatus, status.running ? 2500 : 60000);
}

if ($('#run')) {
    $('#fetch').addEventListener('click', () => attempt(async () => {
        $('#fetch').disabled = true;
        try {
            await api('/api/run', {method: 'POST'});
        } catch (error) {
            $('#fetch').disabled = false;
            throw error;
        }
        wasRunning = true;
        $('#run-label').textContent = 'Running now';
        $('#run-time').textContent = 'Starting';
        clearTimeout(statusTimer);
        statusTimer = setTimeout(refreshStatus, 1500);
    }, 'Fetching news. This takes a minute or more.'));
}
refreshStatus();
