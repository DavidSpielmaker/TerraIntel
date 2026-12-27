'use strict';

const COLORS = {positive: '#4ade80', neutral: '#8892a0', negative: '#f87171'};
let articles = [];
let tone = 'all';
let chart = null;

const localDay = date => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;

/* The period chosen in one card's controls, as [first day, last day] or null for all time. */
function period(card) {
    const today = new Date();
    if ($(`#${card}-range-type`).value === 'custom') return [$(`#${card}-start-date`).value, $(`#${card}-end-date`).value];
    const days = Number($(`#${card}-days`).value);
    if (!days) return null;
    const first = new Date(today);
    first.setDate(first.getDate() - days);
    return [localDay(first), localDay(today)];
}

function chosen(card) {
    const range = period(card);
    const source = $(`#${card}-source`).value;
    return articles.filter(a => (!range || (a.day >= range[0] && a.day <= range[1])) && (source === 'all' || a.source === source));
}

function drawChart() {
    if (typeof Chart === 'undefined') return;
    const found = chosen('timeline');
    const range = period('timeline') || [found.length ? found[found.length - 1].day : localDay(new Date()), localDay(new Date())];
    const days = [];
    for (let d = new Date(`${range[0]}T12:00`); localDay(d) <= range[1] && days.length < 3700; d.setDate(d.getDate() + 1)) days.push(localDay(d));
    const wanted = $('#timeline-sentiment').value;
    const kinds = Object.keys(COLORS).filter(k => wanted === 'all' || wanted === k);
    const datasets = kinds.map(kind => {
        const counts = Object.fromEntries(days.map(d => [d, 0]));
        for (const a of found) if (a.sentiment && a.sentiment.overall === kind && a.day in counts) counts[a.day]++;
        return {label: capital(kind), data: days.map(d => counts[d]), borderColor: COLORS[kind], backgroundColor: COLORS[kind] + '33', tension: 0.3,
            pointRadius: days.length > 60 ? 0 : 2};
    });
    const axis = {ticks: {color: '#8892a0', precision: 0}, grid: {color: '#252b34'}};
    const empty = datasets.every(d => d.data.every(n => n === 0));
    $('#no-tone').hidden = !empty;
    $('#sentimentTimeline').hidden = empty;
    if (chart) chart.destroy();
    chart = null;
    if (empty) return;
    chart = new Chart($('#sentimentTimeline'), {type: 'line',
        data: {labels: days.map(d => new Date(`${d}T12:00`).toLocaleDateString([], {month: 'short', day: 'numeric'})), datasets},
        options: {interaction: {mode: 'index', intersect: false}, plugins: {legend: {labels: {color: '#e8ebef'}}},
            scales: {x: axis, y: {...axis, beginAtZero: true}}}});
}

function drawArticles() {
    const found = chosen('articles').filter(a => tone === 'all' || (a.sentiment && a.sentiment.overall === tone));
    show('#articles-list', found.length ? found.slice(0, 50).map(articleCard) : h('p', {class: 'text-muted'}, 'No articles match.'),
        found.length > 50 && h('p', {class: 'text-muted mt-3'}, `Showing 50 of ${found.length.toLocaleString()}`));
}

function connect(card, draw) {
    for (const part of ['days', 'start-date', 'end-date', 'source']) $(`#${card}-${part}`).addEventListener('change', draw);
    $(`#${card}-range-type`).addEventListener('change', event => {
        const custom = event.target.value === 'custom';
        const [start, end] = [$(`#${card}-start-date`), $(`#${card}-end-date`)];
        const month = new Date();
        month.setDate(month.getDate() - 30);
        start.value ||= localDay(month);
        end.value ||= localDay(new Date());
        $(`#${card}-days`).style.display = custom ? 'none' : '';
        for (const element of [start, end, $(card === 'timeline' ? '#date-separator' : '#articles-date-separator')]) element.style.display = custom ? '' : 'none';
        draw();
    });
}

connect('timeline', drawChart);
connect('articles', drawArticles);
$('#timeline-sentiment').addEventListener('change', drawChart);
for (const button of $$('[data-tone]')) {
    button.addEventListener('click', () => {
        tone = button.dataset.tone;
        for (const other of $$('[data-tone]')) other.classList.toggle('active', other === button);
        drawArticles();
    });
}

load('#articles-list', async () => {
    ({articles} = await api(`/api/custom-entities/${$('#entity-desc').dataset.id}/articles`));
    for (const a of articles) a.day = localDay(new Date(a.published_at));
    const week = new Date();
    week.setDate(week.getDate() - 7);
    const count = kind => articles.filter(a => a.sentiment && a.sentiment.overall === kind).length.toLocaleString();
    $('#total-mentions').textContent = articles.length.toLocaleString();
    $('#recent-mentions').textContent = articles.filter(a => new Date(a.published_at) >= week).length.toLocaleString();
    $('#positive-count').textContent = count('positive');
    $('#negative-count').textContent = count('negative');
    const sources = [...new Set(articles.map(a => a.source).filter(Boolean))].sort();
    options('#timeline-source', sources);
    options('#articles-source', sources);
    drawArticles();
    drawChart();
});
