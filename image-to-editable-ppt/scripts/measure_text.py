#!/usr/bin/env python3
"""Measure a text line inside a box and suggest its font size in points.

Usage:
    python3 measure_text.py input.png --box 330,250,290,120 --text "Part"
    python3 measure_text.py input.png --box "four:410,480,190,100" --text "FOUR" --bg "#FFFFFF"
    python3 measure_text.py input.png --box 330,250,290,120 --fg "#FFFFFF" --tol 25
    python3 measure_text.py input.png --boxes boxes.json

--box takes a 0-1000 grid rectangle x,y,w,h (relative to the whole image,
the same grid used by spec.json). It can be repeated, and may be prefixed
with a name: "name:x,y,w,h".

How ink is found:
  * default: estimate the background from the border of the box, ink is
    everything that differs from it by more than --tol;
  * --bg "#RRGGBB": use that background color instead;
  * --fg "#RRGGBB": treat pixels close to that color as ink (use this for
    white/colored text sitting on a photo).

Font size estimate: font_pt = ink_height_px * 0.75 / em_ratio, where
em_ratio is how much of the em box the ink fills: 0.88 for CJK glyphs,
0.71 for Latin capitals. The result is a starting point, verify by render.

boxes.json format:
    [{"name": "title", "box": [330, 250, 290, 120], "text": "Part",
      "bg": "#FFFFFF", "fg": null, "tol": 40}, ...]
"""
import argparse
import json
from pathlib import Path

from PIL import Image

CJK_RATIO = 0.88
CAPS_RATIO = 0.71


def hex_to_rgb(value):
    s = str(value).strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        raise SystemExit(f"bad color: {value!r}")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def dist(c1, c2):
    return ((c1[0] - c2[0]) ** 2 + (c1[1] - c2[1]) ** 2 + (c1[2] - c2[2]) ** 2) ** 0.5


def median_color(colors):
    out = []
    for k in range(3):
        vals = sorted(c[k] for c in colors)
        out.append(vals[len(vals) // 2])
    return tuple(out)


def has_cjk(text):
    return any("\u4e00" <= ch <= "\u9fff" or "\u3000" <= ch <= "\u303f" for ch in text)


def measure_one(im, box, text=None, bg=None, fg=None, tol=None):
    w, h = im.size
    gx, gy, gw, gh = [float(v) for v in box]
    x0 = max(0, min(w - 1, int(round(gx / 1000.0 * w))))
    y0 = max(0, min(h - 1, int(round(gy / 1000.0 * h))))
    x1 = max(x0 + 1, min(w, int(round((gx + gw) / 1000.0 * w))))
    y1 = max(y0 + 1, min(h, int(round((gy + gh) / 1000.0 * h))))
    crop = im.crop((x0, y0, x1, y1)).convert("RGBA")
    cw, ch = crop.size
    px = crop.load()

    if fg is not None:
        target = hex_to_rgb(fg)
        tol = 40 if tol is None else float(tol)
        def is_ink(c):
            return c[3] >= 128 and dist(c[:3], target) <= tol
    else:
        if bg is not None:
            bgc = hex_to_rgb(bg)
        else:
            ring = []
            for x in range(cw):
                for yy in (0, ch - 1):
                    c = px[x, yy]
                    ring.append(c[:3] if c[3] >= 128 else (255, 255, 255))
            for y in range(1, ch - 1):
                for xx in (0, cw - 1):
                    c = px[xx, y]
                    ring.append(c[:3] if c[3] >= 128 else (255, 255, 255))
            bgc = median_color(ring)
        tol = 60 if tol is None else float(tol)
        def is_ink(c):
            return c[3] >= 128 and dist(c[:3], bgc) > tol

    # ink mask + simple connected-component noise filter (drop specks < 3 px)
    mask = [[False] * cw for _ in range(ch)]
    for y in range(ch):
        for x in range(cw):
            if is_ink(px[x, y]):
                mask[y][x] = True
    seen = [[False] * cw for _ in range(ch)]
    keep = [[False] * cw for _ in range(ch)]
    for sy in range(ch):
        for sx in range(cw):
            if not mask[sy][sx] or seen[sy][sx]:
                continue
            stack = [(sx, sy)]
            seen[sy][sx] = True
            comp = []
            while stack:
                cx, cy = stack.pop()
                comp.append((cx, cy))
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if 0 <= nx < cw and 0 <= ny < ch and mask[ny][nx] and not seen[ny][nx]:
                        seen[ny][nx] = True
                        stack.append((nx, ny))
            if len(comp) >= 3:
                for cx, cy in comp:
                    keep[cy][cx] = True

    xs, ys = [], []
    for y in range(ch):
        for x in range(cw):
            if keep[y][x]:
                xs.append(x)
                ys.append(y)
    if not xs:
        return {"box_px": [x0, y0, x1, y1], "error": "no ink found; try --fg / --bg / bigger --tol"}

    ix0, ix1 = min(xs), max(xs)
    iy0, iy1 = min(ys), max(ys)
    ink_w = ix1 - ix0 + 1
    ink_h = iy1 - iy0 + 1

    pt_cjk = round(ink_h * 0.75 / CJK_RATIO, 1)
    pt_caps = round(ink_h * 0.75 / CAPS_RATIO, 1)
    if text:
        suggested = pt_cjk if has_cjk(text) else pt_caps
    else:
        suggested = pt_cjk

    gx0 = round((x0 + ix0) / w * 1000, 1)
    gy0 = round((y0 + iy0) / h * 1000, 1)
    gw0 = round(ink_w / w * 1000, 1)
    gh0 = round(ink_h / h * 1000, 1)

    return {
        "box_px": [x0, y0, x1, y1],
        "ink_bbox_px": [x0 + ix0, y0 + iy0, x0 + ix1, y0 + iy1],
        "ink_box_grid": [gx0, gy0, gw0, gh0],
        "ink_w_px": ink_w,
        "ink_h_px": ink_h,
        "pt_if_cjk": pt_cjk,
        "pt_if_caps": pt_caps,
        "suggested_pt": suggested,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("image")
    ap.add_argument("--box", action="append", default=[], metavar="[NAME:]X,Y,W,H")
    ap.add_argument("--boxes", help="JSON file with a list of box objects")
    ap.add_argument("--text", help="the text in the box, used to pick CJK / caps ratio")
    ap.add_argument("--bg", help="background color #RRGGBB (default: estimate from box border)")
    ap.add_argument("--fg", help="ink color #RRGGBB; use for white/colored text on a photo")
    ap.add_argument("--tol", type=float, help="color distance tolerance (default 60, or 40 with --fg)")
    args = ap.parse_args()

    im0 = Image.open(args.image)
    im = im0.convert("RGBA")

    items = []
    for b in args.box:
        name = None
        if ":" in b:
            name, b = b.split(":", 1)
        coords = [float(v) for v in b.split(",")]
        if len(coords) != 4:
            raise SystemExit(f"--box needs x,y,w,h, got {b!r}")
        items.append({"name": name, "box": coords, "text": args.text,
                      "bg": args.bg, "fg": args.fg, "tol": args.tol})
    if args.boxes:
        for it in json.loads(Path(args.boxes).read_text(encoding="utf-8")):
            it.setdefault("text", args.text)
            it.setdefault("bg", args.bg)
            it.setdefault("fg", args.fg)
            it.setdefault("tol", args.tol)
            items.append(it)
    if not items:
        raise SystemExit("give at least one --box or --boxes")

    out = []
    for i, it in enumerate(items, 1):
        r = measure_one(im, it["box"], text=it.get("text"), bg=it.get("bg"),
                        fg=it.get("fg"), tol=it.get("tol"))
        r["name"] = it.get("name") or f"box{i}"
        out.append(r)
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
