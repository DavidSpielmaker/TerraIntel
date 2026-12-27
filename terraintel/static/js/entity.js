'use strict';

/* Each line has a color from the theme and a dash pattern, so color is not the only difference. */
const LINES = {positive: ['--good', []], neutral: ['--dim', [2, 3]], negative: ['--bad', [8, 4]]};
const themed = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
let articles = [];
let chart = null;

const localDay = date => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;

/* The period chosen in one card's controls, as [first day, last day] or null for all time. */
function period(card) {
    const today = new Date();
    if ($(`#${card}-days`).value === 'custom') return [$(`#${card}-start-date`).value, $(`#${card}-end-date`).value];
    const days = Number($(`#${card}-days`).value);
    if (!days) return null;
    const first = new Date(today);
    first.setDate(first.getDate() - days);
    return [localDay(first), localDay(today)];
}

function chosen(card) {
    const range = period(card);
    const [source, tone] = [$(`#${card}-source`).value, $(`#${card}-tone`).value];
    return articles.filter(a => (!range || (a.day >= range[0] && a.day <= range[1])) && (source === 'all' || a.source === source)
        && (tone === 'all' || (a.sentiment && a.sentiment.overall === tone)));
}

function drawChart() {
    if (typeof Chart === 'undefined') return;
    const found = chosen('timeline');
    const range = period('timeline') || [found.length ? found[found.length - 1].day : localDay(new Date()), localDay(new Date())];
    const days = [];
    for (let d = new Date(`${range[0]}T12:00`); localDay(d) <= range[1] && days.length < 3700; d.setDate(d.getDate() + 1)) days.push(localDay(d));
    const wanted = $('#timeline-tone').value;
    const kinds = Object.keys(LINES).filter(k => wanted === 'all' || wanted === k);
    const datasets = kinds.map(kind => {
        const counts = Object.fromEntries(days.map(d => [d, 0]));
        for (const a of found) if (a.sentiment && a.sentiment.overall === kind && a.day in counts) counts[a.day]++;
        const [color, dash] = LINES[kind];
        return {label: capital(kind), data: days.map(d => counts[d]), borderColor: themed(color), backgroundColor: themed(color), borderDash: dash,
            borderWidth: 2, tension: 0.2, pointRadius: days.length > 60 ? 0 : 2};
    });
    const axis = {ticks: {color: themed('--dim'), precision: 0}, grid: {color: themed('--line')}};
    const empty = datasets.every(d => d.data.every(n => n === 0));
    $('#no-tone').hidden = !empty;
    $('#chart').hidden = empty;
    if (chart) chart.destroy();
    chart = null;
    if (empty) return;
    chart = new Chart($('#sentimentTimeline'), {type: 'line',
        data: {labels: days.map(d => new Date(`${d}T12:00`).toLocaleDateString([], {month: 'short', day: 'numeric'})), datasets},
        options: {maintainAspectRatio: false, animation: false, interaction: {mode: 'index', intersect: false},
            plugins: {legend: {labels: {color: themed('--text'), usePointStyle: true, pointStyle: 'line', pointStyleWidth: 32,
                generateLabels: made => Chart.defaults.plugins.legend.labels.generateLabels(made)
                    .map(label => ({...label, lineDash: made.data.datasets[label.datasetIndex].borderDash}))}}},
            scales: {x: axis, y: {...axis, beginAtZero: true}}}});
}

function drawArticles() {
    const found = chosen('articles');
    show('#articles-list', found.length ? articleCards(found.slice(0, 50)) : empty('No articles match.'));
    $('#shown').hidden = found.length <= 50;
    $('#shown').textContent = `Showing 50 of ${found.length.toLocaleString()}`;
}

function connect(card, draw) {
    const [start, end] = [$(`#${card}-start-date`), $(`#${card}-end-date`)];
    const month = new Date();
    month.setDate(month.getDate() - 30);
    start.value = localDay(month);
    end.value = localDay(new Date());
    $(`#${card}-controls`).addEventListener('change', () => {
        start.hidden = end.hidden = $(`#${card}-days`).value !== 'custom';
        draw();
    });
}

connect('timeline', drawChart);
connect('articles', drawArticles);
document.addEventListener('theme-changed', drawChart);

load('#articles-list', async () => {
    ({articles} = await api(`/api/custom-entities/${$('#entity').dataset.id}/articles`));
    for (const a of articles) a.day = localDay(new Date(a.published_at));
    const week = new Date();
    week.setDate(week.getDate() - 7);
    const count = kind => articles.filter(a => a.sentiment && a.sentiment.overall === kind).length.toLocaleString();
    $('#total-mentions').textContent = articles.length.toLocaleString();
    $('#recent-mentions').textContent = articles.filter(a => new Date(a.published_at) >= week).length.toLocaleString();
    $('#subhead').textContent = plural(articles.length, 'Article');
    $('#positive-count').textContent = count('positive');
    $('#negative-count').textContent = count('negative');
    const sources = [...new Set(articles.map(a => a.source).filter(Boolean))].sort();
    options('#timeline-source', sources);
    options('#articles-source', sources);
    drawArticles();
    drawChart();
});
