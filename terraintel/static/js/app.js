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

const icon = name => h('i', {class: `bi bi-${name}`, 'aria-hidden': 'true'});
const badge = (text, kind = 'secondary') => h('span', {class: `badge bg-${kind}`}, text);
const note = (text, kind = 'info') => h('div', {class: `alert alert-${kind}`}, text);
const outside = (url, ...text) => h('a', {href: url, target: '_blank', rel: 'noopener noreferrer'}, ...text);
/* A row of small facts; plain text gets its own element so the spacing works. */
const meta = (...facts) => h('div', {class: 'meta'},
    facts.flat().filter(Boolean).map(fact => fact instanceof Node ? fact : h('span', {}, fact)));
const plural = (n, word, many = word + 's') => `${Number(n).toLocaleString()} ${n === 1 ? word : many}`;
/* A short list of links to stories that belong together. `remove` adds a button to take one out. */
const storyLinks = (stories, remove) => h('ul', {class: 'developments'}, stories.map(story => h('li', {},
    h('a', {href: `/story/${story.id}`}, story.headline),
    h('span', {title: story.outlets.join(', ')},
        ` ${story.source_count > 1 ? plural(story.source_count, 'outlet') : story.outlets[0]}, ${ago(story.last_published)}`),
    remove && h('button', {class: 'take-out', title: 'Does not belong here: give it an entry of its own',
        'aria-label': `Take out: ${story.headline}`, onclick: () => remove(story)}, icon('x-lg')))));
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
        undo && h('button', {class: 'btn btn-sm btn-ghost', onclick: () => { element.remove(); undo(); }}, 'Undo'));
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
        show(target, note(error.message, 'danger'));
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

const TONES = {positive: 'success', negative: 'danger', neutral: 'secondary'};
const toneBadge = s => s && s.overall ? badge(s.overall, TONES[s.overall] || 'secondary') : null;

function articleCard(article) {
    return h('div', {class: 'story', 'data-article': article.id},
        h('h3', {}, h('a', {href: '#', onclick: e => { e.preventDefault(); openArticle(article.id); }}, article.title)),
        article.description && h('p', {}, article.description.length > 320 ? article.description.slice(0, 320) + '…' : article.description),
        meta(badge(article.source || 'unknown', 'info'), toneBadge(article.sentiment),
            article.topics.map(t => badge(t)), country(article.event_country || article.country),
            h('span', {title: when(article.published_at)}, ago(article.published_at)),
            outside(article.url, 'Open original ', icon('box-arrow-up-right'))));
}

function openArticle(id) {
    return attempt(async () => {
        const a = await api(`/api/articles/${id}`);
        const place = [a.city, a.state, country(a.event_country)].filter(Boolean).join(', ');
        openDialog(a.title,
            h('div', {class: 'stack'},
                a.original_title && h('p', {class: 'text-muted'}, `Original headline: ${a.original_title}`),
                meta(badge(a.source || 'unknown', 'info'), toneBadge(a.sentiment), a.topics.map(t => badge(t)),
                    when(a.published_at), a.author && `By ${a.author}`, place && `In ${place}`,
                    a.significance && `Significance ${a.significance}/10`),
                a.description && h('p', {class: 'overview'}, a.description),
                a.entities.length > 0 && h('div', {class: 'chips'}, a.entities.map(e => badge(e.name))),
                a.content && h('details', {}, h('summary', {}, 'Full text'), h('p', {class: 'prose text-muted mt-3'}, a.content)),
                h('div', {class: 'd-flex gap-2'},
                    h('a', {href: a.url, target: '_blank', rel: 'noopener noreferrer', class: 'btn btn-primary'}, 'Open original'),
                    a.story_id && h('a', {href: `/story/${a.story_id}`, class: 'btn btn-secondary'}, 'See the whole story'),
                    a.published_at && h('button', {class: 'btn btn-ghost', onclick: () => moveArticles([a.id], a.story_id)},
                        a.story_id ? 'Wrong story?' : 'Add to a story'))));
    });
}

function pager(target, data, go) {
    show(target, data.pages > 1 && h('div', {class: 'pager'},
        h('button', {class: 'btn btn-sm btn-secondary', disabled: data.page <= 1, onclick: () => go(data.page - 1)}, 'Previous'),
        `Page ${data.page} of ${data.pages.toLocaleString()}`,
        h('button', {class: 'btn btn-sm btn-secondary', disabled: data.page >= data.pages, onclick: () => go(data.page + 1)}, 'Next')));
}

/* The run indicator in the navbar. Clicking it starts a run. */
let wasRunning = false;
async function refreshStatus() {
    const element = $('#run-status');
    let status;
    try { status = await api('/api/status'); } catch { $('.status-text', element).textContent = 'Offline'; return; }
    const last = status.last_run;
    const kind = status.running ? 'active' : !last ? 'warn' : {ok: 'active', partial: 'warn'}[last.status] || 'bad';
    element.className = `status-indicator status-${kind}`;
    $('.status-text', element).textContent = status.running ? `${capital(status.stage || 'starting')}…`
        : last ? `Updated ${ago(last.finished_at)}` : 'Fetch news';
    element.title = status.running ? 'A run is in progress' : 'Fetch news now';
    if (wasRunning && !status.running) document.dispatchEvent(new CustomEvent('run-finished', {detail: last}));
    wasRunning = status.running;
    setTimeout(refreshStatus, status.running ? 2500 : 60000);
}
$('#run-status').addEventListener('click', async () => {
    if (wasRunning) return toast('A run is already in progress');
    await attempt(async () => {
        await api('/api/run', {method: 'POST'});
        wasRunning = true;
        $('.status-text', $('#run-status')).textContent = 'Starting…';
        setTimeout(refreshStatus, 1500);
    }, 'Fetching news. This takes a minute or more.');
});
refreshStatus();
