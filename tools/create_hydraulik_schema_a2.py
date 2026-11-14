from __future__ import annotations

import math
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A2, landscape
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "pdf" / "hydraulik-schema-gesamtanlage-a2-2026-08-14-r20.pdf"

W, H = landscape(A2)

COL = {
    "ink": colors.HexColor("#17212B"),
    "muted": colors.HexColor("#59636E"),
    "grid": colors.HexColor("#C9D0D6"),
    "zone": colors.HexColor("#F5F7F8"),
    "vl": colors.HexColor("#D12F2F"),
    "rl": colors.HexColor("#1E63A7"),
    "well": colors.HexColor("#178A63"),
    "pool": colors.HexColor("#008D9B"),
    "cool": colors.HexColor("#6956B5"),
    "existing": colors.HexColor("#525B64"),
    "new": colors.HexColor("#1673B1"),
    "optional": colors.HexColor("#8554B5"),
    "warning": colors.HexColor("#C47800"),
    "white": colors.white,
}


def register_fonts() -> None:
    candidates = [
        ("Plan", Path(r"C:\Windows\Fonts\arial.ttf")),
        ("Plan-Bold", Path(r"C:\Windows\Fonts\arialbd.ttf")),
        ("Plan", Path(r"C:\Windows\Fonts\segoeui.ttf")),
        ("Plan-Bold", Path(r"C:\Windows\Fonts\segoeuib.ttf")),
    ]
    done: set[str] = set()
    for name, path in candidates:
        if name not in done and path.exists():
            pdfmetrics.registerFont(TTFont(name, str(path)))
            done.add(name)
    if "Plan" not in done or "Plan-Bold" not in done:
        raise RuntimeError("Windows TrueType fonts not found")


def p(v: float) -> float:
    return v * mm


def txt(c: canvas.Canvas, x: float, y: float, text: str, size: float = 3.0,
        bold: bool = False, color=COL["ink"], align: str = "left") -> None:
    c.setFillColor(color)
    c.setFont("Plan-Bold" if bold else "Plan", p(size))
    if align == "center":
        c.drawCentredString(p(x), p(y), text)
    elif align == "right":
        c.drawRightString(p(x), p(y), text)
    else:
        c.drawString(p(x), p(y), text)


def line(c: canvas.Canvas, x1: float, y1: float, x2: float, y2: float,
         color=COL["ink"], width: float = 0.55, dash=None) -> None:
    c.saveState()
    c.setStrokeColor(color)
    c.setLineWidth(p(width))
    if dash:
        c.setDash([p(v) for v in dash])
    c.line(p(x1), p(y1), p(x2), p(y2))
    c.restoreState()


def junction(c: canvas.Canvas, x: float, y: float, color) -> None:
    c.saveState()
    c.setFillColor(color)
    c.circle(p(x), p(y), p(1.05), fill=1, stroke=0)
    c.restoreState()


def horizontal_jump(c: canvas.Canvas, x: float, y: float, color,
                    width: float = 0.85, upward: bool = True) -> None:
    """Show that a horizontal pipe crosses a vertical pipe without connection."""
    sign = 1 if upward else -1
    c.saveState()
    c.setStrokeColor(colors.white)
    c.setLineWidth(p(width + 1.35))
    path = c.beginPath()
    path.moveTo(p(x - 2.4), p(y))
    path.curveTo(p(x - 1.25), p(y + sign * 3.0), p(x + 1.25), p(y + sign * 3.0), p(x + 2.4), p(y))
    c.drawPath(path, fill=0, stroke=1)
    c.setStrokeColor(color)
    c.setLineWidth(p(width))
    c.drawPath(path, fill=0, stroke=1)
    c.restoreState()


def arrow(c: canvas.Canvas, x1: float, y1: float, x2: float, y2: float,
          color, width: float = 0.7, both: bool = False) -> None:
    line(c, x1, y1, x2, y2, color, width)
    angle = math.atan2(y2 - y1, x2 - x1)

    def head(x: float, y: float, a: float) -> None:
        length = 2.6
        spread = 0.52
        path = c.beginPath()
        path.moveTo(p(x), p(y))
        path.lineTo(p(x - length * math.cos(a - spread)), p(y - length * math.sin(a - spread)))
        path.lineTo(p(x - length * math.cos(a + spread)), p(y - length * math.sin(a + spread)))
        path.close()
        c.setFillColor(color)
        c.drawPath(path, fill=1, stroke=0)

    head(x2, y2, angle)
    if both:
        head(x1, y1, angle + math.pi)


def equipment_box(c: canvas.Canvas, x: float, y: float, w: float, h: float,
                  title: str, sub: str = "", status: str = "new", dashed: bool = False) -> None:
    color = COL[status]
    c.saveState()
    c.setFillColor(colors.white)
    c.setStrokeColor(color)
    c.setLineWidth(p(0.55))
    if dashed:
        c.setDash(p(2), p(1.2))
    c.roundRect(p(x), p(y), p(w), p(h), p(1.4), fill=1, stroke=1)
    c.restoreState()
    txt(c, x + w / 2, y + h - 4.3, title, 3.1, True, color, "center")
    if sub:
        parts = sub.split("|")
        yy = y + h - 8.3
        for part in parts:
            txt(c, x + w / 2, yy, part, 2.25, False, COL["muted"], "center")
            yy -= 3.4


def zone(c: canvas.Canvas, x: float, y: float, w: float, h: float,
         title: str, subtitle: str = "") -> None:
    c.saveState()
    c.setFillColor(COL["zone"])
    c.setStrokeColor(COL["grid"])
    c.setLineWidth(p(0.45))
    c.roundRect(p(x), p(y), p(w), p(h), p(2), fill=1, stroke=1)
    c.restoreState()
    txt(c, x + 3, y + h - 5, title, 3.5, True, COL["ink"])
    if subtitle:
        txt(c, x + w - 3, y + h - 4.8, subtitle, 2.25, False, COL["muted"], "right")


def valve(c: canvas.Canvas, x: float, y: float, color=COL["ink"], tag: str | None = None,
          vertical: bool = False) -> None:
    c.saveState()
    c.setStrokeColor(color)
    c.setFillColor(colors.white)
    c.setLineWidth(p(0.45))
    if vertical:
        c.line(p(x), p(y - 3.1), p(x), p(y + 3.1))
        c.line(p(x - 2.1), p(y - 2.0), p(x + 2.1), p(y + 2.0))
        c.line(p(x + 2.1), p(y - 2.0), p(x - 2.1), p(y + 2.0))
    else:
        c.line(p(x - 3.1), p(y), p(x + 3.1), p(y))
        c.line(p(x - 2.0), p(y - 2.1), p(x + 2.0), p(y + 2.1))
        c.line(p(x - 2.0), p(y + 2.1), p(x + 2.0), p(y - 2.1))
    c.restoreState()
    if tag:
        txt(c, x, y + 3.2, tag, 1.85, True, color, "center")


def control_valve(c: canvas.Canvas, x: float, y: float, tag: str) -> None:
    """Two-way modulating valve with actuator, shown in the horizontal pipe."""
    valve(c, x, y, COL["well"])
    c.saveState()
    c.setStrokeColor(COL["well"])
    c.setFillColor(colors.white)
    c.setLineWidth(p(0.45))
    c.rect(p(x - 2.2), p(y + 3.0), p(4.4), p(3.2), fill=1, stroke=1)
    c.line(p(x), p(y + 2.0), p(x), p(y + 3.0))
    c.restoreState()
    txt(c, x, y + 7.0, tag, 1.85, True, COL["well"], "center")


def three_way_valve(c: canvas.Canvas, x: float, y: float, tag: str) -> None:
    c.saveState()
    c.setStrokeColor(COL["ink"])
    c.setLineWidth(p(0.48))
    c.line(p(x - 3.4), p(y), p(x + 3.4), p(y))
    c.line(p(x), p(y), p(x), p(y - 3.4))
    c.line(p(x - 2.2), p(y - 2.0), p(x + 2.2), p(y + 2.0))
    c.line(p(x - 2.2), p(y + 2.0), p(x + 2.2), p(y - 2.0))
    c.restoreState()
    txt(c, x, y + 3.0, tag, 1.85, True, COL["ink"], "center")


def pump(c: canvas.Canvas, x: float, y: float, tag: str, direction: str = "right") -> None:
    c.saveState()
    c.setStrokeColor(COL["ink"])
    c.setFillColor(colors.white)
    c.setLineWidth(p(0.5))
    c.circle(p(x), p(y), p(3.3), fill=1, stroke=1)
    if direction == "right":
        pts = [(x - 1.2, y - 1.6), (x - 1.2, y + 1.6), (x + 1.8, y)]
    else:
        pts = [(x + 1.2, y - 1.6), (x + 1.2, y + 1.6), (x - 1.8, y)]
    path = c.beginPath()
    path.moveTo(p(pts[0][0]), p(pts[0][1]))
    for px, py in pts[1:]:
        path.lineTo(p(px), p(py))
    path.close()
    c.setFillColor(COL["ink"])
    c.drawPath(path, fill=1, stroke=0)
    c.restoreState()
    txt(c, x, y + 4.2, tag, 1.85, True, COL["ink"], "center")


def check_valve(c: canvas.Canvas, x: float, y: float, tag: str,
                direction: str = "right") -> None:
    c.saveState()
    c.setStrokeColor(COL["ink"])
    c.setLineWidth(p(0.45))
    if direction == "right":
        pts = [(x - 2.2, y - 2.0), (x - 2.2, y + 2.0), (x + 1.0, y)]
        stop = x + 1.5
    else:
        pts = [(x + 2.2, y - 2.0), (x + 2.2, y + 2.0), (x - 1.0, y)]
        stop = x - 1.5
    path = c.beginPath()
    path.moveTo(p(pts[0][0]), p(pts[0][1]))
    path.lineTo(p(pts[1][0]), p(pts[1][1]))
    path.lineTo(p(pts[2][0]), p(pts[2][1]))
    path.close()
    c.drawPath(path, fill=0, stroke=1)
    c.line(p(stop), p(y - 2.2), p(stop), p(y + 2.2))
    c.restoreState()
    txt(c, x, y + 3.0, tag, 1.75, True, COL["ink"], "center")


def temp_point(c: canvas.Canvas, x: float, y: float, tag: str, above: bool = True) -> None:
    c.saveState()
    c.setStrokeColor(COL["ink"])
    c.setFillColor(colors.white)
    c.setLineWidth(p(0.4))
    c.circle(p(x), p(y), p(2.0), fill=1, stroke=1)
    c.restoreState()
    txt(c, x, y - 0.8, "T", 1.8, True, COL["ink"], "center")
    txt(c, x, y + (2.8 if above else -4.0), tag, 1.65, False, COL["ink"], "center")


def vent(c: canvas.Canvas, x: float, y: float, tag: str) -> None:
    line(c, x, y - 3.5, x, y, COL["ink"], 0.4)
    c.saveState()
    c.setFillColor(colors.white)
    c.setStrokeColor(COL["ink"])
    c.setLineWidth(p(0.4))
    c.roundRect(p(x - 1.4), p(y), p(2.8), p(4.0), p(0.6), fill=1, stroke=1)
    c.restoreState()
    txt(c, x, y + 5.0, tag, 1.65, True, COL["ink"], "center")


def drain(c: canvas.Canvas, x: float, y: float, tag: str) -> None:
    line(c, x, y, x, y - 3.2, COL["ink"], 0.4)
    line(c, x - 1.8, y - 3.2, x + 1.8, y - 3.2, COL["ink"], 0.4)
    line(c, x - 1.1, y - 4.2, x + 1.1, y - 4.2, COL["ink"], 0.4)
    txt(c, x + 2.3, y - 4.0, tag, 1.6, True, COL["ink"])


def heat_exchanger(c: canvas.Canvas, x: float, y: float, w: float, h: float,
                   tag: str, text: str) -> None:
    c.saveState()
    c.setFillColor(colors.white)
    c.setStrokeColor(COL["ink"])
    c.setLineWidth(p(0.55))
    c.rect(p(x), p(y), p(w), p(h), fill=1, stroke=1)
    for i in range(1, 5):
        xx = x + w * i / 5
        c.line(p(xx - 2), p(y + 2), p(xx + 2), p(y + h - 2))
    c.restoreState()
    txt(c, x + w / 2, y + h + 2.0, tag, 2.2, True, COL["ink"], "center")
    txt(c, x + w / 2, y - 3.2, text, 1.8, False, COL["muted"], "center")


def filter_symbol(c: canvas.Canvas, x: float, y: float, tag: str) -> None:
    c.saveState()
    c.setStrokeColor(COL["ink"])
    c.setLineWidth(p(0.45))
    path = c.beginPath()
    path.moveTo(p(x), p(y + 3.0))
    path.lineTo(p(x + 3.0), p(y))
    path.lineTo(p(x), p(y - 3.0))
    path.lineTo(p(x - 3.0), p(y))
    path.close()
    c.drawPath(path, fill=0, stroke=1)
    c.line(p(x - 1.6), p(y - 1.6), p(x + 1.6), p(y + 1.6))
    c.restoreState()
    txt(c, x, y + 4.0, tag, 1.7, True, COL["ink"], "center")


def manifold(c: canvas.Canvas, x_vl: float, x_rl: float, y1: float, y2: float,
             tag: str, title: str) -> None:
    line(c, x_vl, y1, x_vl, y2, COL["vl"], 2.4)
    line(c, x_rl, y1, x_rl, y2 - 9, COL["rl"], 2.4)
    txt(c, (x_vl + x_rl) / 2, y2 + 7.0, tag, 3.2, True, COL["new"], "center")
    txt(c, (x_vl + x_rl) / 2, y2 + 3.0, title, 2.15, False, COL["muted"], "center")
    txt(c, x_vl, y1 - 4.0, "VL", 2.0, True, COL["vl"], "center")
    txt(c, x_rl, y1 - 4.0, "RL", 2.0, True, COL["rl"], "center")


def branch_right(c: canvas.Canvas, x_vl: float, x_rl: float, y: float,
                 x_end: float, tag: str, title: str, subtitle: str = "",
                 optional: bool = False, consumer: bool = True, vent_tag: str | None = None,
                 terminal: bool = True) -> tuple[float, float]:
    ret_y = y - 11
    dash = [2.0, 1.2] if optional else None
    pipe_end = x_end - 28 if terminal else x_end
    line(c, x_vl, y, pipe_end, y, COL["vl"], 0.85, dash)
    line(c, pipe_end, ret_y, x_rl, ret_y, COL["rl"], 0.85, dash)
    junction(c, x_vl, y, COL["vl"])
    junction(c, x_rl, ret_y, COL["rl"])
    horizontal_jump(c, x_rl, y, COL["vl"], 0.85, True)
    # Components start beyond both manifold rails. This keeps the crossover
    # bridge visually separate from valves and prevents an apparent X.
    valve(c, x_rl + 6, y, COL["ink"], f"KH-{tag}V")
    three_way_valve(c, x_rl + 15, y, f"MV-{tag}")
    line(c, x_rl + 15, y - 3.4, x_rl + 15, ret_y, COL["ink"], 0.45)
    pump(c, x_rl + 24, y, f"P-{tag}", "right")
    temp_point(c, x_rl + 34, y, f"T-{tag}V")
    check_valve(c, x_rl + 24, ret_y, f"RV-{tag}", "left")
    temp_point(c, x_rl + 34, ret_y, f"T-{tag}R", False)
    valve(c, x_rl + 6, ret_y, COL["ink"], f"KH-{tag}R")
    if terminal:
        equipment_box(c, x_end - 28, ret_y - 2, 28, 16, title, subtitle,
                      "optional" if optional else "new", optional)
    else:
        txt(c, x_end - 16, y + 5.5, title, 2.1, True, COL["new"], "center")
        if subtitle:
            txt(c, x_end - 16, y + 2.4, subtitle.replace("|", " · "), 1.65, False, COL["muted"], "center")
    if vent_tag:
        vent(c, x_rl + 44, y + 3.5, vent_tag)
    if consumer:
        arrow(c, x_vl + 48, y, x_vl + 56, y, COL["vl"], 0.65)
        arrow(c, x_vl + 56, ret_y, x_vl + 48, ret_y, COL["rl"], 0.65)
    else:
        arrow(c, x_vl + 56, y, x_vl + 48, y, COL["vl"], 0.65)
        arrow(c, x_vl + 48, ret_y, x_vl + 56, ret_y, COL["rl"], 0.65)
    return y, ret_y


def branch_left(c: canvas.Canvas, x_vl: float, x_rl: float, y: float,
                x_end: float, tag: str, title: str, subtitle: str = "",
                optional: bool = False, consumer: bool = True, vent_tag: str | None = None,
                terminal: bool = True, pump_on_return: bool = False,
                show_arrows: bool = True) -> tuple[float, float]:
    ret_y = y - 11
    dash = [2.0, 1.2] if optional else None
    pipe_end = x_end + 28 if terminal else x_end
    line(c, pipe_end, y, x_vl, y, COL["vl"], 0.85, dash)
    line(c, x_rl, ret_y, pipe_end, ret_y, COL["rl"], 0.85, dash)
    junction(c, x_vl, y, COL["vl"])
    junction(c, x_rl, ret_y, COL["rl"])
    horizontal_jump(c, x_vl, ret_y, COL["rl"], 0.85, False)
    valve(c, x_vl - 6, y, COL["ink"], f"KH-{tag}V")
    three_way_valve(c, x_vl - 15, y, f"MV-{tag}")
    line(c, x_vl - 15, y - 3.4, x_vl - 15, ret_y, COL["ink"], 0.45)
    temp_point(c, x_vl - 34, y, f"T-{tag}V")
    temp_point(c, x_vl - 34, ret_y, f"T-{tag}R", False)
    valve(c, x_vl - 6, ret_y, COL["ink"], f"KH-{tag}R")
    if pump_on_return:
        check_valve(c, x_vl - 24, y, f"RV-{tag}", "right")
        pump(c, x_vl - 24, ret_y, f"P-{tag}", "left")
    else:
        pump(c, x_vl - 24, y, f"P-{tag}", "left" if consumer else "right")
        check_valve(c, x_vl - 24, ret_y, f"RV-{tag}", "right" if consumer else "left")
    if terminal:
        equipment_box(c, x_end, ret_y - 2, 28, 16, title, subtitle,
                      "optional" if optional else "new", optional)
    else:
        txt(c, x_end + 16, y + 5.5, title, 2.1, True, COL["new"], "center")
        if subtitle:
            txt(c, x_end + 16, y + 2.4, subtitle.replace("|", " · "), 1.65, False, COL["muted"], "center")
    if vent_tag:
        vent(c, x_vl - 44, y + 3.5, vent_tag)
    if show_arrows:
        if consumer:
            arrow(c, x_vl - 48, y, x_vl - 56, y, COL["vl"], 0.65)
            arrow(c, x_vl - 56, ret_y, x_vl - 48, ret_y, COL["rl"], 0.65)
        else:
            arrow(c, x_vl - 56, y, x_vl - 48, y, COL["vl"], 0.65)
            arrow(c, x_vl - 48, ret_y, x_vl - 56, ret_y, COL["rl"], 0.65)
    return y, ret_y


def climate_branch(c: canvas.Canvas) -> None:
    """A3 dual-mode loop: mixer/pump -> WT-02 -> cooling devices -> return."""
    x_vl, x_rl = 467, 477
    y, ret_y = 252, 241

    line(c, x_vl, y, 496, y, COL["vl"], 0.85)
    line(c, 496, y, 520, y, COL["cool"], 0.85)
    line(c, 536, y, 550, y, COL["cool"], 0.85)
    line(c, 550, ret_y, x_rl, ret_y, COL["cool"], 0.85)
    junction(c, x_vl, y, COL["vl"])
    junction(c, x_rl, ret_y, COL["rl"])
    horizontal_jump(c, x_rl, y, COL["vl"], 0.85, True)
    valve(c, x_rl + 6, y, COL["ink"], "KH-A3V")
    three_way_valve(c, x_rl + 15, y, "MV-A3")
    line(c, x_rl + 15, y - 3.4, x_rl + 15, ret_y, COL["ink"], 0.45)
    pump(c, x_rl + 24, y, "P-A3", "right")
    valve(c, x_rl + 6, ret_y, COL["ink"], "KH-A3R")
    check_valve(c, x_rl + 24, ret_y, "RV-A3", "left")
    valve(c, 511, y, COL["ink"], "KH-W2E")

    # Four-port plate heat exchanger: closed climate loop horizontal,
    # open well-water side connected from below.
    c.saveState()
    c.setFillColor(colors.white)
    c.setStrokeColor(COL["ink"])
    c.setLineWidth(p(0.55))
    c.rect(p(520), p(244), p(16), p(16), fill=1, stroke=1)
    for xx in (523, 526, 529, 532):
        c.line(p(xx - 1.2), p(246), p(xx + 1.2), p(258))
    c.restoreState()
    txt(c, 528, 262.0, "WT-02", 2.0, True, COL["ink"], "center")
    txt(c, 528, 258.8, "P25 H", 1.55, False, COL["muted"], "center")

    valve(c, 542, y, COL["ink"], "KH-W2A")
    temp_point(c, 547, y, "T-A3V")
    temp_point(c, 530, ret_y, "T-A3R", False)
    equipment_box(c, 550, 239, 28, 16, "KLIMA OG", "Kaltwassergeräte|5 Innengeräte", "new")
    arrow(c, 539, y, 547, y, COL["cool"], 0.65)
    arrow(c, 547, ret_y, 539, ret_y, COL["cool"], 0.65)
    txt(c, 526, 232.0, "P-A3 → WT-02 → Kaltwassergeräte → Rücklauf", 1.8, True, COL["cool"], "center")
    txt(c, 526, 228.5, "geschlossener Kreis · diffusionsdicht dämmen", 1.6, False, COL["muted"], "center")
    drain(c, 539, 244, "FE-W2S")


def draw_title(c: canvas.Canvas) -> None:
    c.setFillColor(COL["ink"])
    c.rect(0, p(405), W, p(15), fill=1, stroke=0)
    txt(c, 12, 411.0, "HYDRAULIKSCHEMA GESAMTANLAGE", 6.2, True, colors.white)
    txt(c, 582, 411.2, "Parkstraße 5 · 19309 Lanz", 3.2, False, colors.white, "right")
    txt(c, 12, 406.8, "Vier Verteilbereiche · 14 Pumpengruppen · 2× 18-kW-WP · Ölkessel · Pool · Brunnenkühlung · Brauchwasser", 2.5, False, colors.HexColor("#D9E0E5"))


def draw_footer(c: canvas.Canvas) -> None:
    y = 6
    h = 38
    c.setStrokeColor(COL["ink"])
    c.setLineWidth(p(0.45))
    c.rect(p(10), p(y), p(574), p(h), fill=0, stroke=1)
    for xx in (205, 400, 510):
        line(c, xx, y, xx, y + h, COL["ink"], 0.35)
    line(c, 510, y + 19, 584, y + 19, COL["ink"], 0.35)

    txt(c, 14, 39, "LEGENDE MEDIEN / STATUS", 2.65, True)
    items = [
        ("Vorlauf Heizwasser", COL["vl"], False),
        ("Rücklauf Heizwasser", COL["rl"], False),
        ("Brunnenwasser, offener Kreis", COL["well"], False),
        ("Poolwasser", COL["pool"], False),
        ("Kaltwasserkreis, geschlossen", COL["cool"], False),
        ("WP2 / BWWP vorbereitet", COL["optional"], True),
    ]
    for i, (label, color, dashed) in enumerate(items):
        col = i // 3
        row = i % 3
        xx = 14 + col * 94
        yy = 33 - row * 6.3
        line(c, xx, yy, xx + 14, yy, color, 1.0, [2, 1] if dashed else None)
        txt(c, xx + 17, yy - 1.0, label, 1.95)

    txt(c, 209, 39, "SYMBOLLEGENDE", 2.65, True)
    yy = 32.5
    valve(c, 217, yy)
    txt(c, 224, yy - 1.0, "Absperrarmatur", 1.85)
    three_way_valve(c, 271, yy, "")
    txt(c, 278, yy - 1.0, "3-Wege-Mischer", 1.85)
    pump(c, 328, yy, "")
    txt(c, 335, yy - 1.0, "Umwälzpumpe", 1.85)
    check_valve(c, 217, 23.8, "")
    txt(c, 224, 22.8, "Rückflussverhinderer", 1.85)
    temp_point(c, 303, 23.8, "", True)
    txt(c, 310, 22.8, "Temperaturmessung", 1.85)
    vent(c, 217, 12.8, "")
    txt(c, 224, 12.8, "Automatikentlüfter", 1.85)
    filter_symbol(c, 303, 14.2, "")
    txt(c, 310, 13.2, "Filter", 1.85)

    txt(c, 404, 39, "PLANHINWEISE", 2.65, True)
    notes = [
        "Normorientierte Symbolik nach DIN EN ISO 10628-2 / ISO 1219-1.",
        "Fließrichtung im Heizbetrieb; C-B kann je aktiver Quelle umkehren.",
        "14 Gruppen: 5× DN32 + 9× DN25, jeweils Pumpe, 3WM und Rückflussverhinderung.",
        "12 Hochpunktentlüfter dargestellt; 16 Stück inklusive Montage-/Änderungsreserve anfragen.",
        "Ausführung, Dimensionierung, MAG/SV und Medienfreigaben fachlich prüfen.",
        "Kein Montage-/Ausführungsfreigabeplan; Vor-Ort-Aufmaß bleibt erforderlich.",
    ]
    for i, note in enumerate(notes):
        txt(c, 404, 34 - i * 5.2, f"• {note}", 1.78)

    txt(c, 513, 39, "PROJEKT", 2.0, True)
    txt(c, 550, 39, "Heizungsumbau Lanz", 2.0, False, COL["ink"], "center")
    txt(c, 513, 34, "ZEICHNUNG", 2.0, True)
    txt(c, 550, 34, "Hydraulikschema Gesamt", 2.0, False, COL["ink"], "center")
    txt(c, 513, 28.5, "FORMAT", 2.0, True)
    txt(c, 550, 28.5, "A2 quer · ohne Maßstab", 2.0, False, COL["ink"], "center")
    txt(c, 513, 20.8, "STAND", 2.0, True)
    txt(c, 550, 20.8, "2026-08-14", 2.0, False, COL["ink"], "center")
    txt(c, 513, 15.3, "REV.", 2.0, True)
    txt(c, 550, 15.3, "2.0 · Gesamtplanung", 2.0, False, COL["ink"], "center")
    txt(c, 513, 9.5, "BLATT", 2.0, True)
    txt(c, 550, 9.5, "1 / 1", 2.0, False, COL["ink"], "center")


def draw_common_system(c: canvas.Canvas) -> None:
    # Main zones and paired headers.
    zone(c, 10, 213, 190, 187, "C · WP-/GEWÄCHSHAUS-VERTEILUNG", "NEU · 3 gemischte Gruppen")
    zone(c, 205, 213, 180, 187, "B · HEIZUNGSRAUM / HAUPTVERTEILUNG", "NEU · 3 gemischte Gruppen")
    zone(c, 390, 213, 194, 187, "A · HAUPTKELLER / WOHNHAUS", "NEU · 3 gemischte Gruppen")
    zone(c, 10, 49, 575, 159, "", "hydraulisch getrennte Medienkreise")
    txt(c, 438, 203, "SONDERKREISE / BESTAND / SICHERHEIT", 3.2, True, COL["ink"], "center")

    manifold(c, 171, 181, 230, 365, "VB-C · DN32", "WP1 · WP2 · Gewächshaus")
    manifold(c, 321, 331, 230, 365, "VB-B · DN32", "Haus · Pool · Nebengebäude")
    manifold(c, 467, 477, 230, 365, "VB-A · DN25", "FBH · Backup · Klima")

    # Roof connection C <-> B, intentionally bidirectional due to sources at C and B.
    line(c, 171, 365, 210, 365, COL["vl"], 1.05)
    line(c, 181, 356, 215, 356, COL["rl"], 1.05)
    line(c, 210, 365, 244, 392, COL["vl"], 1.05)
    line(c, 215, 356, 249, 383, COL["rl"], 1.05)
    line(c, 244, 392, 282, 392, COL["vl"], 1.05)
    line(c, 249, 383, 287, 383, COL["rl"], 1.05)
    line(c, 282, 392, 321, 365, COL["vl"], 1.05)
    line(c, 287, 383, 331, 356, COL["rl"], 1.05)
    junction(c, 171, 365, COL["vl"])
    junction(c, 181, 356, COL["rl"])
    junction(c, 321, 365, COL["vl"])
    junction(c, 331, 356, COL["rl"])
    arrow(c, 225, 380, 231, 385, COL["vl"], 0.65, True)
    arrow(c, 265, 383, 271, 383, COL["rl"], 0.65, True)
    valve(c, 197, 365, COL["ink"], "KH-CB-V")
    valve(c, 202, 356, COL["ink"], "KH-CB-R")
    vent(c, 255, 392, "AV-01")
    vent(c, 275, 383, "AV-02")
    txt(c, 263, 375.5, "VL/RL ca. 22 m über Dachspitz · DN32 für 36 kW · gedämmt", 2.0, True, COL["muted"], "center")
    txt(c, 263, 371.8, "Strömungsrichtung zwischen C und B abhängig von aktiver Wärmequelle", 1.75, False, COL["muted"], "center")

    vent(c, 171, 368.5, "AV-03")
    vent(c, 321, 368.5, "AV-04")
    vent(c, 467, 368.5, "AV-05")
    drain(c, 181, 230, "FE-C")
    drain(c, 331, 230, "FE-B")
    drain(c, 477, 230, "FE-A")

    # Distributor C: two heat sources and one low-temperature consumer.
    branch_left(c, 171, 181, 344, 18, "C1", "WP1", "Monoblock 18 kW|DN32-Gruppe · 1\"-WP", False, False, "AV-06", pump_on_return=True)
    branch_left(c, 171, 181, 298, 18, "C2", "WP2", "Monoblock 18 kW|DN32-Gruppe · 1\"-WP", True, False, "AV-07", pump_on_return=True)
    branch_left(c, 171, 181, 252, 128, "C3", "", "", False, True, "AV-08", terminal=False, show_arrows=False)
    line(c, 128, 252, 119, 252, COL["vl"], 0.85)
    line(c, 119, 252, 119, 195, COL["vl"], 0.85)
    line(c, 128, 241, 126, 241, COL["rl"], 0.85)
    line(c, 126, 241, 126, 195, COL["rl"], 0.85)
    arrow(c, 132, 252, 123, 252, COL["vl"], 0.65)
    arrow(c, 123, 241, 132, 241, COL["rl"], 0.65)
    txt(c, 119, 260.0, "C3 · ZUFÜHRUNG D · DN32", 1.85, True, COL["new"], "center")
    txt(c, 95, 324.5, "Frostschutz WP1/WP2: Pumpenumlauf + 3WM, Außenkreis ≥ 10 °C", 2.0, True, COL["warning"], "center")

    # Distributor B: house feed, pool primary and outbuilding.
    # House branch is represented with the same group, then tied to A header.
    yv, yr = branch_right(c, 321, 331, 344, 455, "B1", "ZUFÜHRUNG HAUS · DN32", "direkt ab VB-B · kein Zusatzentlüfter", terminal=False)
    line(c, 455, yv, 467, yv, COL["vl"], 0.95)
    line(c, 477, yr, 455, yr, COL["rl"], 0.95)
    junction(c, 467, yv, COL["vl"])
    junction(c, 477, yr, COL["rl"])
    arrow(c, 457, yv, 464, yv, COL["vl"], 0.65)
    arrow(c, 464, yr, 457, yr, COL["rl"], 0.65)

    branch_left(c, 321, 331, 298, 214, "B2", "POOL-PRIMÄR", "DN32 · zum WT-01|18 m³ · ≤35 °C", False, True, "AV-09", terminal=False)
    branch_left(c, 321, 331, 252, 214, "B3", "NEBENGEBÄUDE", "DN25 · Heizkreis|Bestandsleitung", False, True, "AV-10")

    # Distributor A: two heating consumers and one dual-mode climate circuit.
    branch_right(c, 467, 477, 344, 552, "A1", "FBH EG", "gemischter Heizkreis")
    branch_right(c, 467, 477, 298, 552, "A2", "HK BACKUP OG", "Heizkörperkreis")
    climate_branch(c)


def draw_oil_and_hot_water(c: canvas.Canvas) -> None:
    # Existing oil boiler feeds the central header separately from the 3 consumer groups.
    line(c, 321, 230, 321, 176, COL["vl"], 1.0)
    line(c, 331, 230, 331, 149, COL["rl"], 1.0)
    equipment_box(c, 220, 157, 38, 27, "ÖLKESSEL K-01", "Ferroli Daphne N|25 kW · Bestand", "existing")
    line(c, 258, 176, 321, 176, COL["vl"], 0.9)
    line(c, 331, 164, 258, 164, COL["rl"], 0.9)
    valve(c, 268, 176, COL["ink"], "KH-KV")
    pump(c, 283, 176, "P-K1")
    check_valve(c, 298, 176, "RV-K1")
    temp_point(c, 309, 176, "T-KV")
    valve(c, 268, 164, COL["ink"], "KH-KR")
    filter_symbol(c, 292, 164, "SA-01")
    temp_point(c, 309, 164, "T-KR", False)
    arrow(c, 302, 176, 314, 176, COL["vl"], 0.65)
    arrow(c, 314, 164, 302, 164, COL["rl"], 0.65)
    txt(c, 275, 153.0, "2× ca. 3 m Flex 1½\" · Übergang auf gemeinsamen Kreis", 1.8, False, COL["muted"], "center")

    # Domestic hot water is a load on the common system so oil and heat pumps can charge it.
    equipment_box(c, 352, 154, 44, 31, "BW-SPEICHER", "Bestand · Lade-WT|Öl + WP möglich", "existing")
    line(c, 321, 194, 374, 194, COL["vl"], 0.75)
    line(c, 374, 149, 331, 149, COL["rl"], 0.75)
    junction(c, 321, 194, COL["vl"])
    junction(c, 331, 149, COL["rl"])
    horizontal_jump(c, 331, 194, COL["vl"], 0.75, True)
    line(c, 374, 194, 374, 185, COL["vl"], 0.75)
    line(c, 374, 154, 374, 149, COL["rl"], 0.75)
    valve(c, 337, 194, COL["ink"], "KH-BWV")
    pump(c, 350, 194, "P-BW")
    check_valve(c, 363, 194, "RV-BW")
    valve(c, 345, 149, COL["ink"], "KH-BWR")
    arrow(c, 365, 194, 371, 194, COL["vl"], 0.6)
    arrow(c, 351, 149, 343, 149, COL["rl"], 0.6)
    equipment_box(c, 402, 160, 34, 20, "BWWP", "später|separat", "optional", True)
    line(c, 396, 169, 402, 169, COL["optional"], 0.55, [2, 1])

    # Central safety and water-quality devices.
    equipment_box(c, 140, 156, 49, 27, "SICHERHEITSGRUPPE", "SV + Manometer|1 Stichanschluss am VL", "new")
    equipment_box(c, 196, 153, 20, 18, "MAG", "einzeln|am RL", "new")

    # Safety and water-treatment devices connect independently to the main
    # distributor. Their routes pass above the boiler and do not run through it.
    line(c, 189, 176, 205, 176, COL["vl"], 0.65)
    line(c, 205, 176, 205, 196, COL["vl"], 0.65)
    line(c, 205, 196, 321, 196, COL["vl"], 0.65)
    junction(c, 321, 196, COL["vl"])

    line(c, 206, 171, 206, 188, COL["rl"], 0.65)
    line(c, 206, 188, 331, 188, COL["rl"], 0.65)
    horizontal_jump(c, 321, 188, COL["rl"], 0.65, True)
    junction(c, 331, 188, COL["rl"])


def draw_pool(c: canvas.Canvas) -> None:
    # Tie B2 separately to WT-01 and route around the central safety block.
    line(c, 214, 298, 207.5, 298, COL["vl"], 0.8)
    line(c, 207.5, 298, 207.5, 214, COL["vl"], 0.8)
    line(c, 207.5, 214, 133, 214, COL["vl"], 0.8)
    line(c, 133, 214, 133, 100, COL["vl"], 0.8)
    line(c, 133, 100, 206, 100, COL["vl"], 0.8)
    line(c, 206, 100, 206, 79, COL["vl"], 0.8)

    line(c, 214, 287, 209.5, 287, COL["rl"], 0.8)
    line(c, 209.5, 287, 209.5, 206, COL["rl"], 0.8)
    line(c, 209.5, 206, 136, 206, COL["rl"], 0.8)
    line(c, 136, 206, 136, 94, COL["rl"], 0.8)
    line(c, 136, 94, 198, 94, COL["rl"], 0.8)
    line(c, 198, 94, 198, 65, COL["rl"], 0.8)
    junction(c, 214, 298, COL["vl"])
    junction(c, 214, 287, COL["rl"])
    line(c, 206, 79, 221, 79, COL["vl"], 0.8)
    line(c, 221, 65, 198, 65, COL["rl"], 0.8)
    valve(c, 181, 79, COL["ink"], "KH-W1V")
    valve(c, 181, 65, COL["ink"], "KH-W1R")
    heat_exchanger(c, 221, 58, 21, 28, "WT-01", "BEHNCKE PWT 910 P19 H · V2A/EPDM")
    temp_point(c, 216, 79, "T-W1V")
    temp_point(c, 216, 65, "T-W1R", False)
    drain(c, 218, 62, "FE-W1A")

    # Existing pool circulation side, hydraulically separated.
    equipment_box(c, 45, 56, 48, 27, "POOL 18 m³", "Bestand|Soll bis ca. 35 °C", "existing")
    line(c, 93, 77, 221, 77, COL["pool"], 0.8)
    horizontal_jump(c, 198, 77, COL["pool"], 0.8, True)
    line(c, 221, 63, 93, 63, COL["pool"], 0.8)
    pump(c, 114, 77, "P-POOL", "right")
    filter_symbol(c, 132, 77, "F-POOL")
    valve(c, 151, 77, COL["ink"], "KH-PV")
    valve(c, 151, 63, COL["ink"], "KH-PR")
    temp_point(c, 171, 77, "T-PV")
    temp_point(c, 171, 63, "T-PR", False)
    arrow(c, 184, 77, 194, 77, COL["pool"], 0.65)
    arrow(c, 194, 63, 184, 63, COL["pool"], 0.65)
    txt(c, 136, 52, "Poolseite: vorhandene Filterpumpe · Werkstofffreigabe für reale Wasserchemie bestätigen", 1.75, False, COL["muted"], "center")


def draw_well_cooling(c: canvas.Canvas) -> None:
    # Open well-water primary. WT-02 itself is drawn in series in the A3 supply.
    equipment_box(c, 255, 72, 35, 20, "BRUNNEN OST", "Förderung|druckgeregelt", "existing")
    line(c, 290, 82, 524, 82, COL["well"], 0.85)
    line(c, 524, 82, 524, 244, COL["well"], 0.85)
    filter_symbol(c, 315, 82, "F-W BEST.")
    control_valve(c, 344, 82, "SV-W1 0–100 %")
    txt(c, 344, 74.5, "BELIMO R2025-25-S2+LRF24-SR", 1.55, False, COL["well"], "center")
    txt(c, 344, 71.5, "24 V · 2–10 V · stromlos geschlossen", 1.55, False, COL["muted"], "center")
    valve(c, 382, 82, COL["ink"], "KH-WO")
    temp_point(c, 421, 82, "T-WO")
    arrow(c, 430, 82, 442, 82, COL["well"], 0.65)
    arrow(c, 524, 229, 524, 240, COL["well"], 0.65)
    drain(c, 518, 239, "FE-W2P")

    line(c, 532, 244, 532, 82, COL["well"], 0.85)
    line(c, 532, 82, 542, 82, COL["well"], 0.85)
    temp_point(c, 508, 82, "T-WW")
    valve(c, 520, 82, COL["ink"], "KH-WW")
    equipment_box(c, 542, 72, 34, 20, "BRUNNEN WEST", "Rückleitung|in die Erde", "existing")
    arrow(c, 532, 240, 532, 229, COL["well"], 0.65)
    arrow(c, 532, 82, 539, 82, COL["well"], 0.65)
    txt(c, 450, 98.0, "Brunnen Ost → Schutzfilter Bestand → SV-W1 (0–100 %) → WT-02 → Brunnen West", 1.85, True, COL["well"], "center")
    txt(c, 450, 94.5, "offener Kreis · WT-02: BEHNCKE PWT 910 P25 H · V2A/EPDM", 1.65, False, COL["muted"], "center")


def draw_service_notes(c: canvas.Canvas) -> None:
    # Flush point at the secondary side of WT-01.
    drain(c, 246, 62, "FE-W1B")


def draw_greenhouse_distribution(c: canvas.Canvas) -> None:
    """Downstream greenhouse distributor with five independently controlled groups."""
    x_vl, x_rl = 119, 126
    y_top, y_bottom = 195, 106

    c.saveState()
    c.setFillColor(colors.Color(0.975, 0.985, 0.99))
    c.setStrokeColor(COL["new"])
    c.setLineWidth(p(0.5))
    c.roundRect(p(15), p(102), p(116), p(97), p(1.5), fill=1, stroke=1)
    c.restoreState()
    txt(c, 18, 195.0, "D · GEWÄCHSHAUS · VB-D DN32", 2.55, True, COL["new"])
    txt(c, 18, 191.7, "6-fach-Verteiler: 5× DN25 belegt, 1× Reserve verschlossen", 1.65, False, COL["muted"])

    line(c, x_vl, y_bottom, x_vl, y_top, COL["vl"], 1.45)
    line(c, x_rl, y_bottom, x_rl, y_top, COL["rl"], 1.45)
    junction(c, x_vl, y_top, COL["vl"])
    junction(c, x_rl, y_top, COL["rl"])
    vent(c, x_vl, 196.5, "AV-11")
    vent(c, x_rl, 196.5, "AV-12")

    groups = [
        (185.0, "D1", "TISCH 1"),
        (168.5, "D2", "TISCH 2"),
        (152.0, "D3", "TISCH 3"),
        (135.5, "D4", "FUSSBODEN"),
        (119.0, "D5", "LUFTERHITZER"),
    ]
    for y, tag, title in groups:
        ret_y = y - 7.0
        line(c, 67, y, x_vl, y, COL["vl"], 0.6)
        line(c, x_rl, ret_y, 67, ret_y, COL["rl"], 0.6)
        junction(c, x_vl, y, COL["vl"])
        junction(c, x_rl, ret_y, COL["rl"])
        horizontal_jump(c, x_vl, ret_y, COL["rl"], 0.6, False)
        valve(c, 113, y, COL["ink"], f"KH-{tag}V")
        three_way_valve(c, 105, y, f"MV-{tag}")
        line(c, 105, y - 3.0, 105, ret_y, COL["ink"], 0.35)
        pump(c, 92, y, f"P-{tag}", "left")
        check_valve(c, 92, ret_y, "", "right")
        txt(c, 92, ret_y - 3.5, f"RV-{tag}", 1.55, True, COL["ink"], "center")
        temp_point(c, 76, y, f"T-{tag}V")
        temp_point(c, 76, ret_y, f"T-{tag}R", False)
        equipment_box(c, 20, ret_y - 1.5, 47, 12.0, f"{tag} · {title}", "eigener VL-Sollwert", "new")
        arrow(c, 72, y, 68, y, COL["vl"], 0.45)
        arrow(c, 68, ret_y, 72, ret_y, COL["rl"], 0.45)

    txt(c, 73, 104.3, "C3 DN32-Zubringer · je D-Gruppe: 3WM · Pumpe · RV · VL/RL · Soll/Ist", 1.48, True, COL["muted"], "center")


def make_pdf() -> Path:
    register_fonts()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(OUT), pagesize=landscape(A2), pageCompression=1)
    c.setTitle("Hydraulikschema Gesamtanlage Parkstrasse 5 Lanz")
    c.setAuthor("Planungsstand Heizungssteuerung")
    c.setSubject("A2 Hydraulikschema mit normorientierten Symbolen")

    draw_title(c)
    draw_common_system(c)
    draw_oil_and_hot_water(c)
    draw_pool(c)
    draw_well_cooling(c)
    draw_greenhouse_distribution(c)
    draw_service_notes(c)
    draw_footer(c)

    c.showPage()
    c.save()
    return OUT


if __name__ == "__main__":
    print(make_pdf())
