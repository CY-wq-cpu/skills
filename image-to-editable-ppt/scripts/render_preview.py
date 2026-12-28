#!/usr/bin/env python3
"""Render a PPTX to PNG and compare it against the reference image.

Usage:
    python3 render_preview.py out.pptx --reference input.png --outdir preview

Outputs inside --outdir:
    preview.png          first slide rendered at the reference resolution
    side_by_side.png     original | preview
    overlay.png          50/50 blend of the two
    diff.png             amplified pixel difference

Prints a JSON summary including mean_abs_diff (0-255, lower is closer).

Engine: LibreOffice (soffice) when installed; on Windows without LibreOffice
it falls back to PowerPoint itself (COM export), which is what the user will
actually see.
"""
import argparse
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageChops

PS_EXPORT = r"""
param([string]$Pptx, [string]$Out, [int]$W, [int]$H)
$ErrorActionPreference = 'Stop'
$ppt = New-Object -ComObject PowerPoint.Application
$pres = $ppt.Presentations.Open($Pptx, $true, $false, $false)
try {
    $slide = $pres.Slides.Item(1)
    if ($W -gt 0 -and $H -gt 0) {
        $slide.Export($Out, 'PNG', $W, $H)
    } else {
        $slide.Export($Out, 'PNG')
    }
} finally {
    $pres.Close()
}
"""


def find_soffice():
    for name in ("soffice", "libreoffice"):
        path = shutil.which(name)
        if path:
            return path
    return None


def render_with_libreoffice(pptx_path, out_png, width=None, height=None):
    tmpdir = Path(tempfile.mkdtemp(prefix="ppt_render_"))
    profile = tmpdir / "lo_profile"
    cmd = [
        find_soffice(),
        "--headless",
        f"-env:UserInstallation=file://{profile}",
        "--convert-to", "pdf",
        "--outdir", str(tmpdir),
        str(pptx_path),
    ]
    subprocess.run(cmd, check=True, timeout=180, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pdfs = list(tmpdir.glob("*.pdf"))
    if not pdfs:
        raise SystemExit("LibreOffice produced no PDF; conversion failed")
    prefix = tmpdir / "slide"
    cmd = ["pdftoppm", "-png", "-singlefile", "-f", "1", "-l", "1"]
    if width and height:
        cmd += ["-scale-to-x", str(width), "-scale-to-y", str(height)]
    else:
        cmd += ["-r", "96"]
    cmd += [str(pdfs[0]), str(prefix)]
    subprocess.run(cmd, check=True, timeout=120)
    rendered = Path(str(prefix) + ".png")
    if not rendered.exists():
        raise SystemExit("pdftoppm produced no image")
    shutil.copyfile(rendered, out_png)
    shutil.rmtree(tmpdir, ignore_errors=True)
    return "libreoffice"


def render_with_powerpoint(pptx_path, out_png, width=None, height=None):
    tmpdir = Path(tempfile.mkdtemp(prefix="ppt_render_ps_"))
    ps1 = tmpdir / "export.ps1"
    ps1.write_text(PS_EXPORT, encoding="utf-8-sig")
    exe = shutil.which("powershell") or shutil.which("pwsh")
    if not exe:
        raise SystemExit("PowerPoint fallback needs powershell on PATH")
    args = [exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1),
            "-Pptx", str(Path(pptx_path).resolve()), "-Out", str(Path(out_png).resolve()),
            "-W", str(int(width or 0)), "-H", str(int(height or 0))]
    proc = subprocess.run(args, timeout=180, capture_output=True, text=True)
    if proc.returncode != 0 or not Path(out_png).exists():
        msg = (proc.stderr or proc.stdout or "").strip()[-800:]
        raise SystemExit(f"PowerPoint render failed: {msg}")
    shutil.rmtree(tmpdir, ignore_errors=True)
    return "powerpoint"


def render_first_slide(pptx_path, out_png, width=None, height=None):
    if find_soffice():
        return render_with_libreoffice(pptx_path, out_png, width, height)
    if os.name == "nt":
        return render_with_powerpoint(pptx_path, out_png, width, height)
    raise SystemExit("LibreOffice (soffice) not found in PATH")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("pptx", help="rendered .pptx")
    ap.add_argument("--reference", help="original image to compare against")
    ap.add_argument("--outdir", default="preview")
    args = ap.parse_args()

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    preview = outdir / "preview.png"

    result = {"preview": None}
    if args.reference:
        ref = Image.open(args.reference)
        if ref.mode == "RGBA":
            base = Image.new("RGBA", ref.size, (255, 255, 255, 255))
            ref = Image.alpha_composite(base, ref).convert("RGB")
        else:
            ref = ref.convert("RGB")
        w, h = ref.size
        engine = render_first_slide(args.pptx, preview, w, h)
        prev = Image.open(preview).convert("RGB").resize((w, h), Image.LANCZOS)

        gap = max(8, w // 100)
        canvas = Image.new("RGB", (w * 2 + gap, h), (255, 255, 255))
        canvas.paste(ref, (0, 0))
        canvas.paste(prev, (w + gap, 0))
        canvas.save(outdir / "side_by_side.png")

        blend = Image.blend(ref, prev, 0.5)
        blend.save(outdir / "overlay.png")

        diff = ImageChops.difference(ref, prev).convert("L")
        diff_amp = diff.point(lambda x: min(255, x * 3))
        diff_amp.save(outdir / "diff.png")

        hist = diff.histogram()
        total = sum(hist)
        mean_abs = sum(i * c for i, c in enumerate(hist)) / max(1, total)
        result = {
            "engine": engine,
            "preview": str(preview.resolve()),
            "side_by_side": str((outdir / "side_by_side.png").resolve()),
            "overlay": str((outdir / "overlay.png").resolve()),
            "diff": str((outdir / "diff.png").resolve()),
            "size": [w, h],
            "mean_abs_diff": round(mean_abs, 2),
        }
    else:
        engine = render_first_slide(args.pptx, preview)
        result = {"engine": engine, "preview": str(preview.resolve())}

    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
