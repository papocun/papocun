"""Turn every SVG <text> into Urbanist outlines, so GitHub renders the font for every viewer."""
import functools
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

FONT_FILE = Path(__file__).resolve().parent / "fonts" / "Urbanist.ttf"
NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)


@functools.lru_cache(maxsize=None)
def font(weight: int) -> TTFont:
    return instantiateVariableFont(TTFont(FONT_FILE), {"wght": weight})


def glyphs(text: str, size: float, weight: int, spacing: float):
    """Yield (glyph name or None, advance in px) per character. None marks the arrow Urbanist lacks."""
    f = font(weight)
    scale = size / f["head"].unitsPerEm
    cmap = f.getBestCmap()
    for ch in text:
        name = cmap.get(ord(ch))
        if name is None:
            if ch != "\u2197":
                raise ValueError(f"Urbanist has no glyph for {ch!r}")
            yield None, size * 0.8 + spacing
        else:
            yield name, f["hmtx"][name][0] * scale + spacing


def text_width(text: str, size: float, weight: int = 400, spacing: float = 0.0) -> float:
    return sum(adv for _, adv in glyphs(text, size, weight, spacing))


def runs(node):
    """Flatten <text> and its <tspan> children into (text, fill, weight) runs."""
    fill, weight = node.get("fill"), int(node.get("font-weight", 400))
    if node.text:
        yield node.text, fill, weight
    for span in node:
        yield span.text or "", span.get("fill", fill), int(span.get("font-weight", weight))
        if span.tail:
            yield span.tail, fill, weight


def outline_node(node) -> ET.Element:
    size = float(node.get("font-size"))
    spacing = float(node.get("letter-spacing", 0))
    x, y = float(node.get("x")), float(node.get("y"))
    parts = list(runs(node))
    total = sum(text_width(t, size, w, spacing) for t, _, w in parts)
    x -= {"middle": total / 2, "end": total}.get(node.get("text-anchor"), 0)
    group = ET.Element(f"{{{NS}}}g")
    for key in ("class", "fill-opacity"):
        if node.get(key):
            group.set(key, node.get(key))
    for text, fill, weight in parts:
        f = font(weight)
        gs, scale = f.getGlyphSet(), size / f["head"].unitsPerEm
        pen = SVGPathPen(gs, lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
        for name, adv in glyphs(text, size, weight, spacing):
            if name is None:
                a, b = size * 0.68, size * 0.08
                ET.SubElement(group, f"{{{NS}}}path", d=f"M{x + b:.2f} {y - b:.2f}L{x + a:.2f} {y - a:.2f}M{x + size * 0.24:.2f} {y - a:.2f}H{x + a:.2f}V{y - size * 0.24:.2f}",
                              fill="none", stroke=fill, **{"stroke-width": f"{size * 0.11:.2f}"})
            else:
                gs[name].draw(TransformPen(pen, (scale, 0, 0, -scale, x, y)))
            x += adv
        if pen.getCommands():
            ET.SubElement(group, f"{{{NS}}}path", d=pen.getCommands(), fill=fill)
    return group


def outline(svg: str) -> str:
    root = ET.fromstring(svg)
    for parent in list(root.iter()):
        for i, child in enumerate(list(parent)):
            if child.tag == f"{{{NS}}}text":
                parent[i] = outline_node(child)
                parent[i].tail = child.tail
    return ET.tostring(root, encoding="unicode")
