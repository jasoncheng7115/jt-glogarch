/* jt-glogarch — a row of tabs stays one row (added 1.68).
 * On a wide screen the tabs that do not fit go behind a "More" button at the end of the row; the open tab is
 * always in the row itself. On a phone the row scrolls sideways and the open tab is brought into view.
 * The buttons stay in the page: choosing one from the menu clicks it. */

const TAB_ROWS = '#sec-tabs, #al-tabs, #ops-tabs, #ofs-tabs, #pk-tabs';
const TAB_PHONE = 768;
let _tabMut = null;

function tabIntoView(sel) {
    const row = document.querySelector(sel), b = row && row.querySelector('.arch-tab.active');
    tabsFit(row);
    if (!b || row.scrollWidth <= row.clientWidth) return;
    row.scrollLeft += b.getBoundingClientRect().left - row.getBoundingClientRect().left - 24;
}

const _tabsOf = row => [...row.querySelectorAll(':scope > .arch-tab:not(.tab-more)')];

function tabsFit(row) {
    if (!row || !row.clientWidth) return;       // its page is not open
    let more = row.querySelector(':scope > .tab-more');
    const tabs = _tabsOf(row);
    tabs.forEach(b => b.classList.remove('tab-over'));
    if (more) more.classList.add('hidden');
    const shown = tabs.filter(b => b.offsetWidth);
    const gap = parseFloat(getComputedStyle(row).columnGap) || 0;
    const w = new Map(shown.map(b => [b, b.getBoundingClientRect().width + gap]));
    const sum = l => l.reduce((n, b) => n + w.get(b), 0);
    if (innerWidth > TAB_PHONE && sum(shown) - gap > row.clientWidth) {
        if (!more) {
            more = document.createElement('button');
            more.type = 'button';
            more.className = 'arch-tab tab-more';
            more.dataset.act = 'tabMenu';
            more.setAttribute('data-act-event', '');
            more.setAttribute('aria-haspopup', 'menu');
            row.appendChild(more);
        }
        const open = shown.find(b => b.classList.contains('active'));
        let keep = shown.slice(), over = [];
        const label = () => {
            const waiting = over.some(b => b.querySelector('.blk-n'));
            more.innerHTML = `${esc(t('tabs_more').replace('{n}', over.length))}${waiting ? '<span class="tab-dot"></span>' : ''}${icon('chevron_down', 14)}`;
        };
        more.classList.remove('hidden');
        do {
            const i = keep.length - (keep[keep.length - 1] === open ? 2 : 1);
            if (i < 0) break;
            over.unshift(...keep.splice(i, 1));
            label();
        } while (sum(keep) + more.getBoundingClientRect().width > row.clientWidth);
        over.forEach(b => b.classList.add('tab-over'));
    }
    if (_tabMut) _tabMut.takeRecords();         // its own changes are not a reason to measure again
}

function tabMenuClose() {
    const m = document.getElementById('tab-menu');
    if (m) m.remove();
}

// The tabs that did not fit, in a menu under the button.
function tabMenu(ev) {
    const btn = ev.target.closest('.tab-more');
    const was = document.getElementById('tab-menu');
    tabMenuClose();
    if (was && was._btn === btn) return;
    const m = document.createElement('div');
    m.id = 'tab-menu';
    m.className = 'tab-menu';
    m._btn = btn;
    m.setAttribute('role', 'menu');
    _tabsOf(btn.parentElement).filter(b => b.classList.contains('tab-over')).forEach(b => {
        const i = document.createElement('button');
        i.type = 'button';
        i.setAttribute('role', 'menuitem');
        i.innerHTML = b.innerHTML;              // the same icon, name and number as in the row
        i.addEventListener('click', () => { tabMenuClose(); b.click(); });
        m.appendChild(i);
    });
    document.body.appendChild(m);
    const r = btn.getBoundingClientRect();
    m.style.top = `${r.bottom + scrollY + 4}px`;
    m.style.left = `${Math.max(8, Math.min(r.right - m.offsetWidth, innerWidth - m.offsetWidth - 8)) + scrollX}px`;
    m.firstChild.focus({preventScroll: true});
}

document.addEventListener('click', e => { if (!e.target.closest('#tab-menu, .tab-more')) tabMenuClose(); });
document.addEventListener('keydown', e => {
    const m = document.getElementById('tab-menu');
    if (!m) return;
    if (e.key === 'Escape') { tabMenuClose(); m._btn.focus(); return; }
    const step = {ArrowDown: 1, ArrowUp: -1}[e.key];
    if (!step) return;
    e.preventDefault();
    const l = [...m.children];
    l[(l.indexOf(document.activeElement) + step + l.length) % l.length].focus();
});

// A page that opens, a window that changes, another language, a number on a tab: measure again.
document.addEventListener('DOMContentLoaded', () => {
    const rows = [...document.querySelectorAll(TAB_ROWS)];
    const size = new ResizeObserver(l => l.forEach(x => { tabMenuClose(); tabsFit(x.target); }));
    _tabMut = new MutationObserver(l => new Set(l.map(x => (x.target.closest ? x.target : x.target.parentElement).closest(TAB_ROWS)))
        .forEach(tabsFit));
    rows.forEach(r => { size.observe(r); _tabMut.observe(r, {childList: true, subtree: true, characterData: true}); tabsFit(r); });
});
