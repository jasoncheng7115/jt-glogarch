/* jt-glogarch — the two-step sign-in page (added 1.69, web/routes/two_step.py). The page works without this
   file; here are the language, the theme, the copy button and local times. Loaded after i18n.js. */
document.addEventListener('DOMContentLoaded', () => {
    const ls = document.getElementById('lang-select');
    ls.value = getLang();
    ls.addEventListener('change', e => setLang(e.target.value));
    initCustomSelects();
    document.getElementById('theme-toggle').addEventListener('click', toggleTheme);
    document.querySelectorAll('[data-utc]').forEach(el => {
        const d = new Date(el.dataset.utc);
        if (!isNaN(d)) el.textContent = d.toLocaleString(getLang(), {year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false});
    });
    // a second click would send the code again, which is refused as used. The button itself is not disabled:
    // its name and value say what to do
    document.querySelectorAll('.ts-form').forEach(f => {
        let sent = false;
        f.addEventListener('submit', e => { if (sent) e.preventDefault(); sent = true; });
        window.addEventListener('pageshow', () => { sent = false; });      // back to this page with the Back button
    });
    const copy = document.getElementById('ts-copy');
    if (copy) copy.addEventListener('click', async () => {
        const text = [...document.querySelectorAll('#ts-codes code')].map(c => c.textContent).join('\n');
        try { await navigator.clipboard.writeText(text); copy.textContent = t('msg_copied'); }
        catch (e) {     // no clipboard without HTTPS: select them, so that Ctrl+C works
            window.getSelection().selectAllChildren(document.getElementById('ts-codes'));
        }
    });
});
