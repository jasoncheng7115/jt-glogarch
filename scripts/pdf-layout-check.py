#!/usr/bin/env python3
"""Layout check of a summary PDF: a section title last on its page, and pages left mostly empty.

    python3 pdf-layout-check.py report.pdf [--low 45]

A title is "last on its page" when the bottom-most text of a page (header and footer bands left out) is a
title from the PDF's outline. A page is "low" when its content (text and pictures, the full-page watermark
and the header logo left out) ends above --low percent of the page height; the last page is not counted.
Exit 1 when a title is left alone, 0 otherwise (low pages are reported: a card that cannot be split may
leave room above it, which is a choice, not a fault).
"""
import argparse
import sys


def check(path: str, low: float = 45.0) -> dict:
    import fitz
    doc = fitz.open(path)
    titles = {t[1].strip() for t in doc.get_toc()}
    alone, thin = [], []
    for pn, page in enumerate(doc):
        if pn < 2:                                   # cover and contents
            continue
        h, w = page.rect.height, page.rect.width
        top, bottom = 40, h - 40                     # header and footer bands
        text = [b for b in page.get_text("blocks") if b[4].strip() and b[1] > top and b[3] < bottom]
        pics = [i["bbox"] for i in page.get_image_info()
                if (i["bbox"][2] - i["bbox"][0]) * (i["bbox"][3] - i["bbox"][1]) < 0.8 * w * h and i["bbox"][1] > top]
        ends = [b[3] for b in text] + [min(b[3], bottom) for b in pics]
        if not ends:
            continue
        if text:
            last = max(text, key=lambda b: b[3])
            line = last[4].strip().split("\n")[0]
            if line in titles and last[3] >= max(ends) - 1:
                alone.append({"page": pn + 1, "title": line})
        fill = max(ends) / h * 100
        if fill < low and pn < len(doc) - 1:
            thin.append({"page": pn + 1, "fill": round(fill)})
    return {"pages": len(doc), "alone": alone, "thin": thin}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--low", type=float, default=45.0)
    a = ap.parse_args()
    r = check(a.pdf, a.low)
    for t in r["alone"]:
        print(f"TITLE ALONE page {t['page']}: {t['title']}")
    for t in r["thin"]:
        print(f"low page {t['page']}: content ends at {t['fill']}%")
    print(f"pages {r['pages']}, titles alone {len(r['alone'])}, low pages {len(r['thin'])}")
    sys.exit(1 if r["alone"] else 0)


if __name__ == "__main__":
    main()
