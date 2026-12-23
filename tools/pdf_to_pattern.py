"""
pdf_to_pattern.py - convert a "Knitting Chart for iOS" PDF export into a
pattern .xlsx (one cell = one stitch, top sheet row = top chart row,
chart row 1 = bottom sheet row, cell = short code + matching fill).

The PDF is vector: every coloured stitch is a filled square and the chart
has a thick border, so stitches are read exactly from geometry (no image
guessing). The result is then cross-checked against a high-resolution
render of the page and a confidence report is printed.

Usage:
    python pdf_to_pattern.py INPUT.pdf [-o OUTPUT.xlsx] [--key-sheet] [--no-preview]

Requires: pymupdf, openpyxl, pillow, numpy
    python -m pip install --user pymupdf openpyxl pillow numpy
"""
import argparse, re, sys
from collections import Counter
from pathlib import Path

import numpy as np
import pymupdf
from openpyxl import Workbook
from openpyxl.styles import PatternFill, Alignment, Font
from openpyxl.utils import get_column_letter
from PIL import Image, ImageDraw


def hexcol(rgb):
    return "".join(f"{round(c * 255):02X}" for c in rgb)


def find_frame(page):
    """Chart border = largest stroked rectangle (the app draws it twice: thin + 2pt)."""
    best = None
    for d in page.get_drawings():
        if d["type"] not in ("s", "fs"):
            continue
        r = d["rect"]
        if r.width < 20 or r.height < 20:
            continue
        # grid path = straight lines/rects only (skips circles, stray marks)
        if all(it[0] in ("re", "qu", "l") for it in d["items"]):
            if best is None or r.width * r.height > best.width * best.height:
                best = r
    return best


def num_words(page):
    out = []
    for w in page.get_text("words"):
        if re.fullmatch(r"\d{1,4}", w[4]):
            out.append((int(w[4]), (w[0] + w[2]) / 2, (w[1] + w[3]) / 2, w))
    return out


def read_page(page):
    frame = find_frame(page)
    if frame is None:
        return None
    draws = page.get_drawings()
    # stitch squares: filled, square, inside frame
    cells = []
    for d in draws:
        if d["type"] != "f" or not d.get("fill"):
            continue
        r = d["rect"]
        if abs(r.width - r.height) > 0.05 or r.width < 1:
            continue
        cx, cy = (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2
        if frame.x0 < cx < frame.x1 and frame.y0 < cy < frame.y1:
            cells.append((r, d["fill"]))
    if not cells:
        return None
    size = Counter(round(r.width, 3) for r, _ in cells).most_common(1)[0][0]
    ncols = round(frame.width / size)
    nrows = round(frame.height / size)
    cw, ch = frame.width / ncols, frame.height / nrows
    warn = []
    if abs(cw - size) > 0.02 or abs(ch - size) > 0.02:
        warn.append(f"cell size {size} does not divide frame evenly ({cw:.3f} x {ch:.3f})")

    grid = np.full((nrows, ncols), None, dtype=object)  # display orientation
    for r, fill in cells:
        c = (r.x0 - frame.x0) / cw
        rr = (r.y0 - frame.y0) / ch
        ci, ri = round(c), round(rr)
        if abs(c - ci) > 0.1 or abs(rr - ri) > 0.1:
            warn.append(f"off-grid square at {r}")
            continue
        grid[ri, ci] = hexcol(fill)

    # chart numbering from labels: row numbers left/right of frame, col numbers above
    nums = num_words(page)
    rowlab = {}
    for n, x, y, w in nums:
        if (w[2] <= frame.x0 + 1 or w[0] >= frame.x1 - 1) and frame.y0 - ch < y < frame.y1 + ch:
            rowlab.setdefault(int((y - frame.y0) // ch), set()).add(n)
    collab = {}
    for n, x, y, w in nums:
        if w[3] <= frame.y0 + 1 and frame.x0 - cw < x < frame.x1 + cw and frame.y0 - y < 40:
            collab.setdefault(int((x - frame.x0) // cw), set()).add(n)

    def fit(lab, n):
        pts = [(i, v) for i, s in lab.items() for v in s if 0 <= i < n]
        if len(pts) < 2:
            return None
        votes = Counter((v + i, -1) for i, v in pts) + Counter((v - i, 1) for i, v in pts)
        (a, b), k = votes.most_common(1)[0]
        return a, b, k / len(pts)   # number = a + b*index

    rf = fit(rowlab, nrows)
    cf = fit(collab, ncols)
    return dict(frame=frame, grid=grid, nrows=nrows, ncols=ncols, cw=cw, ch=ch,
                rowfit=rf, colfit=cf, warn=warn, page=page)


def verify_render(info, bg, dpi=288):
    """Render page and sample each cell centre; compare to vector result."""
    page, fr = info["page"], info["frame"]
    pix = page.get_pixmap(dpi=dpi, clip=fr)
    img = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[..., :3]
    sx, sy = pix.width / fr.width, pix.height / fr.height
    mism = []
    for r in range(info["nrows"]):
        for c in range(info["ncols"]):
            px = int((c + 0.5) * info["cw"] * sx)
            py = int((r + 0.5) * info["ch"] * sy)
            got = img[py, px].astype(int)
            want = info["grid"][r, c] or bg
            w = np.array([int(want[i:i + 2], 16) for i in (0, 2, 4)])
            if np.abs(got - w).max() > 40:
                mism.append((r, c, want, "%02X%02X%02X" % tuple(got)))
    return mism


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("-o", "--out")
    ap.add_argument("--key-sheet", action="store_true",
                    help="add a second 'Key' sheet (leave off if your tool reads every sheet)")
    ap.add_argument("--no-preview", action="store_true")
    ap.add_argument("--background", default="FFFFFF", help="colour of empty cells (hex)")
    a = ap.parse_args()

    src = Path(a.pdf)
    out = Path(a.out) if a.out else src.with_name(src.stem + "_pattern.xlsx")
    doc = pymupdf.open(src)
    title = doc[0].get_text().split("\n")
    pages = [p for p in (read_page(pg) for pg in doc) if p]
    if not pages:
        sys.exit("No chart found in PDF.")

    # ---- assemble (multi-page charts are placed by their row/col labels) ----
    if len(pages) == 1:
        G = pages[0]["grid"]
    else:
        placed = []
        same_width = len({p["ncols"] for p in pages}) == 1
        for p in pages:
            rf, cf = p["rowfit"], p["colfit"]
            if not cf and same_width:
                # the app prints column numbers overlapping; when unreadable assume
                # the pages split by rows only, cols numbered right-to-left
                cf = (p["ncols"], -1, 0)
            if not rf or not cf:
                sys.exit(f"Page {p['page'].number + 1}: cannot read row/column labels to place it.")
            top_row = rf[0] + rf[1] * 0                 # chart row number of display row 0
            left_col = cf[0] + cf[1] * 0
            placed.append((p, top_row, rf[1], left_col, cf[1]))
        maxrow = max(t for _, t, *_ in placed)
        maxcol = max(l for *_, l, _ in placed)
        G = np.full((maxrow, maxcol), None, dtype=object)
        for p, t, rb, l, cb in placed:
            for r in range(p["nrows"]):
                for c in range(p["ncols"]):
                    rown = t + rb * r
                    coln = l + cb * c
                    G[maxrow - rown, maxcol - coln] = p["grid"][r, c]

    nrows, ncols = G.shape
    bg = a.background.upper()
    flat = [v or bg for v in G.ravel()]
    cnt = Counter(flat)
    order = [bg] + [h for h, _ in cnt.most_common() if h != bg]
    codes = {h: ("MC" if i == 0 else f"CC{i}") for i, h in enumerate(order)}

    # ---- checks ----
    report = []
    for p in pages:
        report += [f"page {p['page'].number + 1}: {w}" for w in p["warn"]]
        rf, cf = p["rowfit"], p["colfit"]
        if rf:
            bottom = rf[0] + rf[1] * (p["nrows"] - 1)
            report.append(f"page {p['page'].number + 1}: rows labelled {rf[0]}..{bottom} "
                          f"({rf[2]:.0%} of labels agree), grid has {p['nrows']} rows")
        if not cf:
            report.append(f"page {p['page'].number + 1}: column numbers not machine-readable; "
                          f"{p['ncols']} columns taken from the chart border (numbered right to left)")
        if cf:
            right = cf[0] + cf[1] * (p["ncols"] - 1)
            report.append(f"page {p['page'].number + 1}: cols labelled {cf[0]}..{right} "
                          f"({cf[2]:.0%} of labels agree), grid has {p['ncols']} cols")
        mism = verify_render(p, bg)
        report.append(f"page {p['page'].number + 1}: render cross-check "
                      f"{p['nrows'] * p['ncols'] - len(mism)}/{p['nrows'] * p['ncols']} cells match")
        for m in mism[:10]:
            report.append(f"   mismatch display row {m[0]}, col {m[1]}: vector {m[2]} vs render {m[3]}")

    # ---- write xlsx ----
    wb = Workbook()
    ws = wb.active
    ws.title = "Chart"
    fills = {h: PatternFill("solid", start_color=h, end_color=h) for h in order}
    fonts = {}
    for h in order:
        lum = sum(int(h[i:i + 2], 16) * w for i, w in ((0, .299), (2, .587), (4, .114)))
        fonts[h] = Font(size=8, color="FFFFFF" if lum < 140 else "000000")
    center = Alignment(horizontal="center", vertical="center")
    for r in range(nrows):
        for c in range(ncols):
            h = G[r, c] or bg
            cell = ws.cell(row=r + 1, column=c + 1, value=codes[h])
            cell.fill, cell.font, cell.alignment = fills[h], fonts[h], center
    for c in range(1, ncols + 1):
        ws.column_dimensions[get_column_letter(c)].width = 3.5
    for r in range(1, nrows + 1):
        ws.row_dimensions[r].height = 18
    if a.key_sheet:
        ks = wb.create_sheet("Key")
        ks.append(["Code", "Hex", "Stitches"])
        for h in order:
            ks.append([codes[h], "#" + h, cnt[h]])
            ks.cell(row=ks.max_row, column=1).fill = fills[h]
            ks.cell(row=ks.max_row, column=1).font = fonts[h]
    wb.save(out)

    if not a.no_preview:
        s = 8
        im = Image.new("RGB", (ncols * s + 1, nrows * s + 1), "#888")
        dr = ImageDraw.Draw(im)
        for r in range(nrows):
            for c in range(ncols):
                dr.rectangle([c * s + 1, r * s + 1, c * s + s - 1, r * s + s - 1], fill="#" + (G[r, c] or bg))
        im.save(out.with_name(out.stem + "_preview.png"))

    print(f"Wrote {out}  ({ncols} wide x {nrows} rows)")
    print("Key: " + ", ".join(f"{codes[h]}=#{h} ({cnt[h]})" for h in order))
    print("\n".join(report))


if __name__ == "__main__":
    main()
