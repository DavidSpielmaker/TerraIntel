/* Day or night. This runs before the page is drawn, so the chosen one shows from the start. */
'use strict';

function useTheme(name) {
    const theme = name === 'day' ? 'day' : 'night';
    document.documentElement.dataset.theme = theme;
    for (const button of document.querySelectorAll('[data-theme-choice]')) {
        button.setAttribute('aria-pressed', String(button.dataset.themeChoice === theme));
    }
    document.dispatchEvent(new CustomEvent('theme-changed'));
}

/* Storage can be blocked in the browser. The switch then lasts until the page closes. */
function savedTheme() {
    try { return localStorage.getItem('theme'); } catch { return null; }
}

useTheme(savedTheme());
document.addEventListener('DOMContentLoaded', () => {
    useTheme(document.documentElement.dataset.theme);
    for (const button of document.querySelectorAll('[data-theme-choice]')) {
        button.addEventListener('click', () => {
            useTheme(button.dataset.themeChoice);
            try { localStorage.setItem('theme', button.dataset.themeChoice); } catch { /* see above */ }
        });
    }
});
window.addEventListener('storage', event => { if (event.key === 'theme') useTheme(event.newValue); });
