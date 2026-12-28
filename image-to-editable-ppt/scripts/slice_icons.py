#!/usr/bin/env python3
"""Cut icons / small artwork out of a flat-color sheet into transparent PNGs.

Usage:
    python3 slice_icons.py sheet.png --outdir assets
    python3 slice_icons.py sheet.png --outdir assets --key "#00FF00" --contact assets/contact.png

Input can be either:
  * a chroma-key sheet: icons drawn on a flat pure-color background (the
    background color is taken from the image border unless --key is given);
  * an RGBA image that already has a transparent background (alpha is used
    directly, no color keying).

Every separate blob becomes one icon file (icon_01.png, icon_02.png, ...,
transparent background, trimmed with --pad transparent margin).  Small
blobs closer than --merge-gap pixels are treated as one icon.

Outputs:
    <outdir>/icon_XX.png     transparent cut-outs
    <outdir>/icons.json      manifest: file, pixel size, bbox in px / grid
    <outdir>/contact.png     contact sheet (or the --contact path)

The box_grid in icons.json is on the 0-1000 grid, ready to paste into
spec.json as an "icon" element's x/y/w/h.
"""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw


def hex_to_rgb(value):
    s = str(value).strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        raise SystemExit(f"bad color: {value!r}")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def border_key_color(px, w, h):
    counts = {}
    for x in range(w):
        for y in (0, h - 1):
            c = px[x, y][:3]
            counts[c] = counts.get(c, 0) + 1
    for y in range(h):
        for x in (0, w - 1):
            c = px[x, y][:3]
            counts[c] = counts.get(c, 0) + 1
    return max(counts.items(), key=lambda kv: kv[1])[0]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sheet")
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--key", default="auto", help='"auto" (border color) or #RRGGBB')
    ap.add_argument("--tol", type=float, default=45, help="color distance that still counts as background")
    ap.add_argument("--min-area", type=int, default=30, help="drop blobs smaller than this many pixels")
    ap.add_argument("--merge-gap", type=int, default=4, help="merge blobs whose boxes are this close (px)")
    ap.add_argument("--pad", type=int, default=8, help="transparent padding around each cut-out (px)")
    ap.add_argument("--prefix", default="icon")
    ap.add_argument("--contact", help="path for the contact sheet (default <outdir>/contact.png)")
    args = ap.parse_args()

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    im = Image.open(args.sheet).convert("RGBA")
    w, h = im.size
    px = im.load()

    hist = im.getchannel("A").histogram()
    transparent = sum(hist[:16])
    use_alpha = transparent > 0.05 * w * h

    key = None
    if not use_alpha:
        key = border_key_color(px, w, h) if args.key.lower() == "auto" else hex_to_rgb(args.key)
        kt = args.tol * args.tol

    def is_fg(x, y):
        r, g, b, a = px[x, y]
        if use_alpha:
            return a >= 16
        d = (r - key[0]) ** 2 + (g - key[1]) ** 2 + (b - key[2]) ** 2
        return d > kt

    # label every foreground component (8-neighbourhood)
    comp_id = [-1] * (w * h)
    seen = bytearray(w * h)
    kept = []  # {"box": [x0,y0,x1,y1], "area": n}
    for yy in range(h):
        row_base = yy * w
        for xx in range(w):
            start = row_base + xx
            if seen[start] or not is_fg(xx, yy):
                continue
            stack = [start]
            seen[start] = 1
            pix = []
            x0 = x1 = xx
            y0 = y1 = yy
            while stack:
                j = stack.pop()
                pix.append(j)
                cx = j % w
                cy = j // w
                if cx < x0: x0 = cx
                if cx > x1: x1 = cx
                if cy < y0: y0 = cy
                if cy > y1: y1 = cy
                for dy in (-1, 0, 1):
                    ny = cy + dy
                    if ny < 0 or ny >= h:
                        continue
                    for dx in (-1, 0, 1):
                        if dx == 0 and dy == 0:
                            continue
                        nx = cx + dx
                        if nx < 0 or nx >= w:
                            continue
                        k = ny * w + nx
                        if not seen[k] and is_fg(nx, ny):
                            seen[k] = 1
                            stack.append(k)
            if len(pix) >= args.min_area:
                cid = len(kept)
                for j in pix:
                    comp_id[j] = cid
                kept.append({"box": [x0, y0, x1, y1], "area": len(pix)})

    if not kept:
        raise SystemExit("no foreground blobs found; check --key / --tol / --min-area")

    # merge blobs whose bounding boxes are closer than --merge-gap
    parent = list(range(len(kept)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    gap = args.merge_gap
    for i in range(len(kept)):
        bi = kept[i]["box"]
        for j in range(i + 1, len(kept)):
            bj = kept[j]["box"]
            if (bi[0] - gap <= bj[2] and bj[0] - gap <= bi[2] and
                    bi[1] - gap <= bj[3] and bj[1] - gap <= bi[3]):
                ra, rb = find(i), find(j)
                if ra != rb:
                    parent[rb] = ra

    merged = {}
    for i in range(len(kept)):
        r = find(i)
        g = merged.setdefault(r, {"box": list(kept[i]["box"]), "ids": []})
        b = kept[i]["box"]
        g["box"] = [min(g["box"][0], b[0]), min(g["box"][1], b[1]),
                    max(g["box"][2], b[2]), max(g["box"][3], b[3])]
        g["ids"].append(i)

    items = sorted(merged.values(), key=lambda g: (g["box"][1], g["box"][0]))

    for f in outdir.glob(f"{args.prefix}_*.png"):
        f.unlink()

    manifest = []
    for n, g in enumerate(items, 1):
        gx0, gy0, gx1, gy1 = g["box"]
        cw, ch = gx1 - gx0 + 1, gy1 - gy0 + 1
        ids = set(g["ids"])
        cut = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        cp = cut.load()
        for yy in range(gy0, gy1 + 1):
            for xx in range(gx0, gx1 + 1):
                cid = comp_id[yy * w + xx]
                if cid in ids:
                    r, gg, b, a = px[xx, yy]
                    cp[xx - gx0, yy - gy0] = (r, gg, b, a if use_alpha else 255)

        canvas = Image.new("RGBA", (cw + 2 * args.pad, ch + 2 * args.pad), (0, 0, 0, 0))
        canvas.paste(cut, (args.pad, args.pad))
        fname = f"{args.prefix}_{n:02d}.png"
        canvas.save(outdir / fname)

        manifest.append({
            "file": fname,
            "w_px": canvas.width,
            "h_px": canvas.height,
            "bbox_px": [gx0, gy0, gx1, gy1],
            "box_grid": [round(gx0 / w * 1000, 1), round(gy0 / h * 1000, 1),
                         round(cw / w * 1000, 1), round(ch / h * 1000, 1)],
        })

    (outdir / "icons.json").write_text(json.dumps({
        "sheet": str(Path(args.sheet).resolve()),
        "mode": "alpha" if use_alpha else "chroma-key",
        "key": None if use_alpha else "#%02X%02X%02X" % key,
        "icons": manifest,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    # contact sheet: every cut-out on a checkerboard tile
    contact_path = Path(args.contact) if args.contact else outdir / "contact.png"
    cols = min(6, len(manifest))
    rows = (len(manifest) + cols - 1) // cols
    tile = 150
    sheet = Image.new("RGB", (cols * tile, rows * tile), (255, 255, 255))
    for idx, m in enumerate(manifest):
        cx0 = (idx % cols) * tile
        cy0 = (idx // cols) * tile
        for ty in range(0, tile, 12):
            for tx in range(0, tile, 12):
                col = (235, 235, 235) if ((tx // 12 + ty // 12) % 2 == 0) else (255, 255, 255)
                for py in range(ty, min(ty + 12, tile)):
                    for pxx in range(tx, min(tx + 12, tile)):
                        sheet.putpixel((cx0 + pxx, cy0 + py), col)
        im_i = Image.open(outdir / m["file"]).convert("RGBA")
        im_i.thumbnail((tile - 20, tile - 20))
        sheet.paste(im_i, (cx0 + (tile - im_i.width) // 2, cy0 + (tile - im_i.height) // 2), im_i)
    sheet.save(contact_path)

    print(json.dumps({
        "ok": True,
        "mode": "alpha" if use_alpha else "chroma-key",
        "key": None if use_alpha else "#%02X%02X%02X" % key,
        "count": len(manifest),
        "outdir": str(outdir.resolve()),
        "icons": manifest,
        "contact": str(Path(contact_path).resolve()),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
