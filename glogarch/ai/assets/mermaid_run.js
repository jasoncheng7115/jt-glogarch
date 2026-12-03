/* jt-glogarch: draws every ```mermaid block of a preview page (AI chat, live preview, case evidence, summary PDF).
 *
 * A reader who asked for a diagram should get the diagram, not an error. A diagram the model wrote is drawn as written;
 * only when that fails are the mistakes models make repaired here and the diagram drawn again (marked as
 * repaired). When nothing helps, the page says so in the reader's language, with the reason and the source,
 * and tells the chat page (postMessage) so it can ask the model once to fix the diagram.
 *
 * Contract with ai/diagrams.py (summary PDF): a drawn diagram is `pre.mermaid svg`, a failed one has `pre.err`.
 * window.JT_MERMAID = {t: title, s: "source" label, h: hint, f: "repaired" note} is set before this file. */
(function () {
    'use strict';
    var W = window.JT_MERMAID || {};

    // a timeline separates a period from its events with ":", so a time inside an event ("23:12 CE ×14")
    // ended the event there (the demo's storage-01 timeline). 23:12 -> 23∶12 (U+2236 RATIO looks the same).
    function fixTimeColons(src) {
        var lines = src.split('\n');
        if (!/^\s*timeline\b/i.test(lines[0] || '')) return null;
        var changed = false;
        for (var i = 1; i < lines.length; i++) {
            var fixed = lines[i].replace(/(\d):(?=\d)/g, function (s, d) { changed = true; return d + '∶'; });
            lines[i] = fixed;
        }
        return changed ? lines.join('\n') : null;
    }

    // a flowchart node label with punctuation and no quotes (A[CPU (socket 0)], B{ok: yes?}) is a parse
    // error: quote it. Only single shapes [..] {..} (..); [[ (( {{ shapes and quoted labels are left alone.
    var OPEN = {'[': ']', '{': '}', '(': ')'};
    var SKIP = /^\s*(%%|subgraph\b|end\b|classDef\b|class\b|style\b|linkStyle\b|click\b|direction\b)/;
    function quoteLabels(src) {
        var lines = src.split('\n');
        if (!/^\s*(flowchart|graph)\b/i.test(lines[0] || '')) return null;
        var changed = false;
        for (var i = 1; i < lines.length; i++) {
            if (SKIP.test(lines[i])) continue;
            var ln = lines[i], out = '', k = 0;
            while (k < ln.length) {
                var m = /[A-Za-z0-9_À-￿-]([\[{(])/.exec(ln.slice(k));
                if (!m) { out += ln.slice(k); break; }
                var at = k + m.index + 1, open = m[1], close = OPEN[open];
                out += ln.slice(k, at + 1);
                if (ln[at + 1] === open || ln[at + 1] === '"' || (open === '(' && ln[at + 1] === '[')) { k = at + 1; continue; }
                var depth = 1, j = at + 1;
                for (; j < ln.length; j++) {
                    if (ln[j] === open) depth++;
                    else if (ln[j] === close && --depth === 0) break;
                }
                if (j >= ln.length) { out += ln.slice(at + 1); k = ln.length; break; }
                var inner = ln.slice(at + 1, j);
                if (/[()\[\]{}:;|<>#&]/.test(inner.replace(/<br\s*\/?>/gi, ''))) {
                    out += '"' + inner.replace(/"/g, '#quot;') + '"';
                    changed = true;
                } else {
                    out += inner;
                }
                out += close;
                k = j + 1;
            }
            lines[i] = out;
        }
        return changed ? lines.join('\n') : null;
    }

    // a quote inside a quoted label written as \" (message:\"Core temperature\", the second demo
    // recording's flowchart): Mermaid has no backslash escape, its quote is #quot;
    function fixEscapedQuotes(src) {
        return src.indexOf('\\"') >= 0 ? src.replace(/\\"/g, '#quot;') : null;
    }

    var FIXES = [fixEscapedQuotes, fixTimeColons, quoteLabels];

    // a label starting with a list marker ("1. Check", "- review") is read by Mermaid 11 as Markdown and drawn
    // as "Unsupported markdown: list" (no error is raised). A no-break space after the marker looks the same and
    // is not a list (measured with the bundled 11.4.1; #46; entities are not decoded at securityLevel strict).
    var LIST_LABEL = /(^|["\[({|>]\s*)(\d{1,3}[.)]|[-*+])[ \t]+(?=\S)/g;
    function fixListLabels(src) {
        var lines = src.split('\n'), changed = false;
        for (var i = 1; i < lines.length; i++) {
            if (SKIP.test(lines[i])) continue;
            var fixed = lines[i].replace(LIST_LABEL, function (s, a, m) { changed = true; return a + m + '\u00a0'; });
            lines[i] = fixed;
        }
        return changed ? lines.join('\n') : null;
    }
    // an e-mail address or a URL in a label (sasl_username=jason@example.com) is turned into a Markdown link and
    // drawn as "Unsupported markdown: link". A zero-width space after "@", "://" or "www." looks the same and is
    // no link any more (entities are not decoded at securityLevel strict, see above).
    function fixLinkLabels(src) {
        var lines = src.split('\n'), changed = false;
        for (var i = 1; i < lines.length; i++) {
            if (SKIP.test(lines[i])) continue;
            var fixed = lines[i].replace(/@(?=[A-Za-z0-9])/g, '@\u200b').replace(/:\/\//g, ':\u200b//')
                .replace(/\bwww\./gi, function (w) { return w.slice(0, 3) + '\u200b.'; });
            if (fixed !== lines[i]) { changed = true; lines[i] = fixed; }
        }
        return changed ? lines.join('\n') : null;
    }
    function fixMarkdownLabels(src) {
        var a = fixListLabels(src), b = fixLinkLabels(a || src);
        return b || a;
    }
    var UNSUPPORTED = /Unsupported markdown/;

    // a flowchart wider than the place it is shown in is squeezed until its text cannot be read (a left-to-right
    // chain in the narrow preview pane): drawn the other way round too, and the narrower drawing kept
    var DIR = /^(\s*(?:flowchart|graph)\s+)(LR|RL|TD|TB|BT)\b/im;
    function turned(src) {
        var m = DIR.exec(src);
        if (!m) return null;
        return src.replace(DIR, m[1] + (/^(LR|RL)$/i.test(m[2]) ? 'TD' : 'LR'));
    }
    function natWidth(svg) {
        var m = /viewBox="[-\d.]+[ ,]+[-\d.]+[ ,]+([\d.]+)[ ,]+([\d.]+)"/.exec(svg || '');
        return m ? parseFloat(m[1]) : 0;
    }
    var n = 0;

    async function draw(src) {
        var id = 'jtmd' + (n++);
        try {
            return {svg: (await mermaid.render(id, src)).svg};
        } catch (e) {
            // only this attempt's leftovers: an earlier drawing is also jtmd<n>
            ['d' + id, 'i' + id, id].forEach(function (x) {
                var el = document.getElementById(x);
                if (el && !el.closest('pre.mermaid')) el.remove();
            });
            return {error: String((e && e.message) || e)};
        }
    }

    function failBox(el, src, error) {
        var b = document.createElement('div');
        b.className = 'mermaid-bad';
        var h = document.createElement('p'); h.className = 'mh'; h.textContent = W.t || '';
        var why = document.createElement('pre'); why.className = 'err';
        why.textContent = error.split('\n').slice(0, 3).join('\n');
        var hint = document.createElement('p'); hint.className = 'ms'; hint.textContent = W.h || '';
        var sl = document.createElement('p'); sl.className = 'ms'; sl.textContent = W.s || '';
        var code = document.createElement('pre'); code.className = 'src'; code.textContent = src;
        b.append(h, why, hint, sl, code);
        el.replaceWith(b);
    }

    async function run() {
        var failed = [];
        var nodes = Array.from(document.querySelectorAll('pre.mermaid'));
        for (var i = 0; i < nodes.length; i++) {
            var el = nodes[i], src = el.textContent, got = await draw(src), first = got.error, cur = src, used = false;
            for (var f = 0; got.error && f < FIXES.length; f++) {
                var cand = FIXES[f](cur);
                if (!cand) continue;
                var again = await draw(cand);
                cur = cand;
                if (!again.error) { got = again; used = true; }
            }
            if (!got.error && UNSUPPORTED.test(got.svg)) {
                var lc = fixMarkdownLabels(cur);
                if (lc) {
                    var lg = await draw(lc);
                    // the fixed source is kept: a diagram turned below is drawn from it, not from the original
                    if (!lg.error && !UNSUPPORTED.test(lg.svg)) { got = lg; cur = lc; used = true; }
                }
            }
            if (!got.error) {
                var room = Math.max(200, (el.getBoundingClientRect().width || document.documentElement.clientWidth) - 8);
                var w0 = natWidth(got.svg), other = turned(cur);
                if (other && w0 > room * 1.15) {
                    var alt = await draw(other);
                    if (!alt.error && natWidth(alt.svg) && natWidth(alt.svg) < w0) { got = alt; cur = other; }
                }
            }
            if (got.error) {
                failBox(el, src, first);
                failed.push(first.split('\n')[0]);
                continue;
            }
            el.innerHTML = got.svg;
            if (used && W.f) {
                var note = document.createElement('p');
                note.className = 'mermaid-fixed';
                note.textContent = W.f;
                el.after(note);
            }
        }
        if (failed.length) {
            try { window.parent.postMessage({jt: 'mermaid-failed', error: failed[0]}, '*'); } catch (e) { /* no parent */ }
        }
    }

    run();
})();
