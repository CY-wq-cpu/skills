#!/usr/bin/env python3
"""Build an editable PPTX (one slide) from a layout spec JSON.

Usage:
    python3 build_pptx.py spec.json -o out.pptx

All coordinates in the spec use a 0-1000 grid over the original image
(x right, y down, x/y = top-left corner, w/h = size). See
references/layout-spec.md for the full schema.
"""
import argparse
import json
import sys
from pathlib import Path

from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

EMU_PER_INCH = 914400
MAX_SLIDE_IN = 55.0
DEFAULT_FONT = "Microsoft YaHei"

ALIGN = {
    "left": PP_ALIGN.LEFT,
    "center": PP_ALIGN.CENTER,
    "right": PP_ALIGN.RIGHT,
    "justify": PP_ALIGN.JUSTIFY,
}
ANCHOR = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}
SHAPES = {
    "rect": MSO_SHAPE.RECTANGLE,
    "round_rect": MSO_SHAPE.ROUNDED_RECTANGLE,
    "ellipse": MSO_SHAPE.OVAL,
    "triangle": MSO_SHAPE.ISOSCELES_TRIANGLE,
    "diamond": MSO_SHAPE.DIAMOND,
    "chevron": MSO_SHAPE.CHEVRON,
    "pentagon": MSO_SHAPE.PENTAGON,
}
DASH = {
    "dash": MSO_LINE_DASH_STYLE.DASH,
    "dot": MSO_LINE_DASH_STYLE.ROUND_DOT,
    "long_dash": MSO_LINE_DASH_STYLE.LONG_DASH,
}


def parse_color(value):
    if value is None:
        return None
    s = str(value).strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        raise ValueError(f"bad color value: {value!r}")
    return RGBColor.from_string(s.upper())


def resolve(spec_dir, path):
    p = Path(path)
    return str(p if p.is_absolute() else (Path(spec_dir) / p))


def set_east_asian_font(run, name):
    rPr = run._r.get_or_add_rPr()
    for tag in ("a:ea", "a:cs"):
        el = rPr.find(qn(tag))
        if el is None:
            el = etree.SubElement(rPr, qn(tag))
        el.set("typeface", name)


def style_run(run, name=None, size=None, bold=None, italic=None, color=None,
              letter_spacing=None, scale=1.0, underline=None):
    f = run.font
    if name:
        f.name = name
        set_east_asian_font(run, name)
    if size is not None:
        f.size = Pt(round(float(size) * scale, 2))
    if bold is not None:
        f.bold = bool(bold)
    if italic is not None:
        f.italic = bool(italic)
    if underline is not None:
        f.underline = bool(underline)
    if color:
        f.color.rgb = parse_color(color)
    if letter_spacing:
        rPr = run._r.get_or_add_rPr()
        rPr.set("spc", str(int(round(float(letter_spacing) * 100 * scale))))


def set_shape_alpha(shape, transparency_pct):
    """Set solid-fill transparency (0 = opaque, 100 = invisible)."""
    try:
        transparency_pct = float(transparency_pct or 0)
    except (TypeError, ValueError):
        return
    if transparency_pct <= 0:
        return
    val = max(0, min(100000, int(round((100.0 - transparency_pct) * 1000))))
    spPr = shape.fill._xPr
    solid = spPr.find(qn("a:solidFill"))
    if solid is None:
        return
    srgb = solid.find(qn("a:srgbClr"))
    if srgb is None:
        return
    for old in srgb.findall(qn("a:alpha")):
        srgb.remove(old)
    alpha = etree.SubElement(srgb, qn("a:alpha"))
    alpha.set("val", str(val))


def strip_theme_style(shape):
    """Drop the theme style reference (p:style) so no theme shadow/outline leaks in."""
    el = shape._element
    style = el.find(qn("p:style"))
    if style is not None:
        el.remove(style)


def add_line_arrow(conn, arrow):
    ln = conn.line._get_or_add_ln()
    kind = "triangle" if arrow is True else str(arrow)
    tail = etree.SubElement(ln, qn("a:tailEnd"))
    tail.set("type", kind)
    tail.set("w", "med")
    tail.set("len", "med")


def box_geom(el, emu_w, emu_h):
    x = int(round(el.get("x", 0) / 1000 * emu_w))
    y = int(round(el.get("y", 0) / 1000 * emu_h))
    w = max(1, int(round(el.get("w", 0) / 1000 * emu_w)))
    h = max(1, int(round(el.get("h", 0) / 1000 * emu_h)))
    return Emu(x), Emu(y), Emu(w), Emu(h)


def add_text_element(slide, el, geom, scale, default_font, idx):
    tb = slide.shapes.add_textbox(*geom)
    tb.name = el.get("name") or f"文本 {idx}"
    tf = tb.text_frame
    tf.word_wrap = bool(el.get("wrap", True))
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = ANCHOR.get(str(el.get("valign", "top")).lower(), MSO_ANCHOR.TOP)

    base = el
    paragraphs = el.get("paragraphs")
    if not paragraphs:
        paragraphs = [{"text": t} for t in str(el.get("text", "")).split("\n")]

    for i, para in enumerate(paragraphs):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        align = para.get("align", base.get("align", "left"))
        p.alignment = ALIGN.get(str(align).lower(), PP_ALIGN.LEFT)
        ls = para.get("line_spacing", base.get("line_spacing"))
        if ls is not None:
            try:
                ls = float(ls)
                p.line_spacing = Pt(ls * scale) if ls > 4 else ls
            except (TypeError, ValueError):
                pass
        p.space_before = Pt(float(para.get("space_before", base.get("space_before", 0))) * scale)
        p.space_after = Pt(float(para.get("space_after", base.get("space_after", 0))) * scale)

        runs = para.get("runs")
        if not runs:
            runs = [{"text": para.get("text", "")}]
        for r in runs:
            run = p.add_run()
            run.text = str(r.get("text", ""))
            style_run(
                run,
                name=r.get("font") or para.get("font") or base.get("font") or default_font,
                size=r.get("size", para.get("size", base.get("size"))),
                bold=r.get("bold", para.get("bold", base.get("bold"))),
                italic=r.get("italic", para.get("italic", base.get("italic"))),
                color=r.get("color", para.get("color", base.get("color"))),
                letter_spacing=r.get("letter_spacing", para.get("letter_spacing", base.get("letter_spacing"))),
                underline=r.get("underline", para.get("underline", base.get("underline"))),
                scale=scale,
            )
    return tb


def _apply_shape_paint(shp, el):
    fill = el.get("fill", el.get("color"))
    if fill is None:
        shp.fill.background()
    else:
        shp.fill.solid()
        shp.fill.fore_color.rgb = parse_color(fill)
        set_shape_alpha(shp, el.get("fill_transparency", el.get("transparency", 0)))

    line = el.get("line")
    dash = None
    if line is None:
        shp.line.fill.background()
    else:
        if isinstance(line, str):
            shp.line.color.rgb = parse_color(line)
            line_w = el.get("line_width", 1.0)
        else:
            shp.line.color.rgb = parse_color(line.get("color", "#000000"))
            line_w = line.get("width", el.get("line_width", 1.0))
            dash = line.get("dash")
        shp.line.width = Pt(float(line_w))
        dash = el.get("line_dash", dash)
        if dash in DASH:
            shp.line.dash_style = DASH[dash]

    shp.shadow.inherit = False
    strip_theme_style(shp)


def add_shape_element(slide, el, geom, emu_w, emu_h, idx):
    shape_type = SHAPES.get(el.get("type"))
    if shape_type is None:
        raise ValueError(f"unsupported shape type: {el.get('type')}")
    shp = slide.shapes.add_shape(shape_type, *geom)
    shp.name = el.get("name") or f"{el.get('type')} {idx}"
    _apply_shape_paint(shp, el)

    if el.get("rotation"):
        shp.rotation = float(el["rotation"])

    if el.get("type") == "round_rect":
        radius = float(el.get("radius", 0) or 0)
        if radius > 0:
            radius_emu = radius / 1000 * emu_w
            shorter = min(geom[2], geom[3])
            adj = min(0.5, radius_emu / shorter) if shorter else 0.0
            try:
                shp.adjustments[0] = adj
            except Exception:
                pass
    return shp


def add_picture_element(slide, el, geom, spec_dir, idx):
    if el.get("path"):
        pic = slide.shapes.add_picture(resolve(spec_dir, el["path"]), *geom)
    elif el.get("src") and el.get("crop"):
        pic = slide.shapes.add_picture(resolve(spec_dir, el["src"]), *geom)
        cx, cy, cw, ch = [float(v) / 1000.0 for v in el["crop"]]
        pic.crop_left = cx
        pic.crop_top = cy
        pic.crop_right = max(0.0, 1.0 - cx - cw)
        pic.crop_bottom = max(0.0, 1.0 - cy - ch)
    else:
        raise ValueError(f"picture element #{idx} needs either 'path' or 'src'+'crop'")
    pic.name = el.get("name") or f"图片 {idx}"
    if el.get("rotation"):
        pic.rotation = float(el["rotation"])
    return pic


def add_icon_element(slide, el, geom, spec_dir, idx):
    """Transparent icon/artwork PNG, fitted inside its box with aspect kept."""
    path = resolve(spec_dir, el["path"])
    x, y, w, h = (int(v) for v in geom)
    with Image.open(path) as im:
        iw, ih = im.size
    if iw <= 0 or ih <= 0:
        raise ValueError(f"icon element #{idx}: bad image size {iw}x{ih}")
    if str(el.get("fit", "contain")).lower() == "fill":
        nw, nh, left, top = w, h, x, y
    else:
        s = min(w / iw, h / ih)
        nw, nh = max(1, int(round(iw * s))), max(1, int(round(ih * s)))
        left, top = x + (w - nw) // 2, y + (h - nh) // 2
    pic = slide.shapes.add_picture(path, Emu(left), Emu(top), Emu(nw), Emu(nh))
    pic.name = el.get("name") or f"图标 {idx}"
    if el.get("rotation"):
        pic.rotation = float(el["rotation"])
    return pic


def add_polygon_element(slide, el, emu_w, emu_h, idx):
    """Arbitrary polygon / triangle / freeform from 0-1000 grid points."""
    pts = el.get("points") or []
    if len(pts) < 3:
        raise ValueError(f"polygon element #{idx} needs at least 3 [x,y] points")
    xy = [(int(round(float(p[0]) / 1000 * emu_w)), int(round(float(p[1]) / 1000 * emu_h)))
          for p in pts]
    builder = slide.shapes.build_freeform(xy[0][0], xy[0][1], scale=1.0)
    builder.add_line_segments(xy[1:], close=True)
    shp = builder.convert_to_shape()
    shp.name = el.get("name") or f"多边形 {idx}"
    _apply_shape_paint(shp, el)
    if el.get("rotation"):
        shp.rotation = float(el["rotation"])
    return shp


def add_line_element(slide, el, emu_w, emu_h, idx):
    x1 = Emu(int(round(el.get("x1", 0) / 1000 * emu_w)))
    y1 = Emu(int(round(el.get("y1", 0) / 1000 * emu_h)))
    x2 = Emu(int(round(el.get("x2", 0) / 1000 * emu_w)))
    y2 = Emu(int(round(el.get("y2", 0) / 1000 * emu_h)))
    conn = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, x1, y1, x2, y2)
    conn.name = el.get("name") or f"线 {idx}"
    conn.line.color.rgb = parse_color(el.get("color", "#000000"))
    conn.line.width = Pt(float(el.get("width", 1.0)))
    dash = el.get("dash")
    if dash in DASH:
        conn.line.dash_style = DASH[dash]
    if el.get("arrow"):
        add_line_arrow(conn, el["arrow"])
    conn.shadow.inherit = False
    strip_theme_style(conn)
    return conn


def build(spec_path, out_path):
    spec_path = Path(spec_path).resolve()
    spec_dir = str(spec_path.parent)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))

    # Canvas size: explicit width_px/height_px, otherwise read from source image.
    width_px = spec.get("width_px") or spec.get("canvas", {}).get("width_px")
    height_px = spec.get("height_px") or spec.get("canvas", {}).get("height_px")
    src_img = spec.get("image") or spec.get("source_image")
    if (not width_px or not height_px) and src_img:
        with Image.open(resolve(spec_dir, src_img)) as im:
            width_px, height_px = im.size
    if not width_px or not height_px:
        raise SystemExit("spec needs width_px/height_px or an 'image' path to read them from")

    width_in = width_px / 96.0
    k = min(1.0, MAX_SLIDE_IN / width_in)
    slide_w_in, slide_h_in = width_in * k, height_px / 96.0 * k
    emu_w = int(round(slide_w_in * EMU_PER_INCH))
    emu_h = int(round(slide_h_in * EMU_PER_INCH))

    prs = Presentation()
    prs.slide_width = Emu(emu_w)
    prs.slide_height = Emu(emu_h)
    # The python-pptx default template keeps type="screen4x3" on <p:sldSz>.
    # Once cx/cy are changed to a custom size that leftover attr no longer
    # matches the real dimensions and can make PowerPoint refuse the file.
    # PowerPoint itself writes <p:sldSz cx cy> without a type attr.
    sldSz = prs.part._element.find(qn("p:sldSz"))
    if sldSz is not None:
        sldSz.attrib.pop("type", None)
    slide = prs.slides.add_slide(prs.slide_layouts[6])

    bg = spec.get("background")
    if bg:
        btype = bg.get("type", "solid")
        if btype == "solid":
            fill = slide.background.fill
            fill.solid()
            fill.fore_color.rgb = parse_color(bg.get("color", "#FFFFFF"))
        elif btype == "image":
            pic = slide.shapes.add_picture(resolve(spec_dir, bg["path"]), 0, 0, Emu(emu_w), Emu(emu_h))
            pic.name = "背景底板"
    default_font = spec.get("default_font") or DEFAULT_FONT

    counts = {}
    for i, el in enumerate(spec.get("elements", []), start=1):
        etype = el.get("type")
        counts[etype] = counts.get(etype, 0) + 1
        if etype == "text":
            add_text_element(slide, el, box_geom(el, emu_w, emu_h), k, default_font, i)
        elif etype == "line":
            add_line_element(slide, el, emu_w, emu_h, i)
        elif etype == "picture":
            add_picture_element(slide, el, box_geom(el, emu_w, emu_h), spec_dir, i)
        elif etype == "icon":
            add_icon_element(slide, el, box_geom(el, emu_w, emu_h), spec_dir, i)
        elif etype == "polygon":
            add_polygon_element(slide, el, emu_w, emu_h, i)
        elif etype in SHAPES:
            add_shape_element(slide, el, box_geom(el, emu_w, emu_h), emu_w, emu_h, i)
        else:
            print(f"warning: skipped unknown element type {etype!r} at index {i}", file=sys.stderr)

    out_path = Path(out_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_path))
    return {
        "ok": True,
        "pptx": str(out_path),
        "slide_in": [round(slide_w_in, 3), round(slide_h_in, 3)],
        "scale": round(k, 4),
        "elements": counts,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("spec", help="layout spec JSON")
    ap.add_argument("-o", "--output", required=True, help="output .pptx path")
    args = ap.parse_args()
    info = build(args.spec, args.output)
    print(json.dumps(info, ensure_ascii=False))


if __name__ == "__main__":
    main()
