#!/usr/bin/env python3
"""Inspect an image before writing the layout spec.

Usage:
    python3 probe_image.py image.png
    python3 probe_image.py image.png --at 120,95 --at 500,480

--at takes coordinates on the 0-1000 grid (same grid the spec uses) and
prints the pixel color there. Without --at it only prints size and the
dominant colors.
"""
import argparse
import json

from PIL import Image


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("image")
    ap.add_argument("--at", action="append", default=[], metavar="X,Y",
                    help="sample a point on the 0-1000 grid; repeatable")
    ap.add_argument("--colors", type=int, default=12, help="how many dominant colors to list")
    args = ap.parse_args()

    im0 = Image.open(args.image)
    w, h = im0.size
    mode = im0.mode
    transparent_share = None
    if "A" in im0.getbands():
        hist = im0.convert("RGBA").getchannel("A").histogram()
        transparent_share = round(sum(hist[:16]) / max(1, w * h), 3)
    im = im0.convert("RGB")

    small = im.copy()
    small.thumbnail((400, 400))
    q = small.quantize(colors=args.colors, method=Image.Quantize.MEDIANCUT)
    palette = q.getpalette()
    counts = sorted(q.getcolors(), reverse=True)
    total = sum(c for c, _ in counts)
    dominant = []
    for count, index in counts:
        r, g, b = palette[index * 3: index * 3 + 3]
        dominant.append({"hex": f"#{r:02X}{g:02X}{b:02X}", "share": round(count / total, 3)})

    samples = []
    for item in args.at:
        try:
            nx, ny = [float(v) for v in item.split(",")]
        except ValueError:
            raise SystemExit(f"--at needs X,Y on the 0-1000 grid, got {item!r}")
        px = min(w - 1, max(0, int(round(nx / 1000 * w))))
        py = min(h - 1, max(0, int(round(ny / 1000 * h))))
        r, g, b = im.getpixel((px, py))
        samples.append({"grid": [nx, ny], "px": [px, py], "hex": f"#{r:02X}{g:02X}{b:02X}"})

    print(json.dumps({
        "width_px": w,
        "height_px": h,
        "mode": mode,
        "aspect": round(w / h, 4),
        "transparent_share": transparent_share,
        "dominant_colors": dominant,
        "samples": samples,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
