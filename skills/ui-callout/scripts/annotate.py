#!/usr/bin/env python3
"""High-contrast UI screenshot annotation engine for the ui-callout skill.

Draws CleanShot-X-style rounded boxes, circles, leader arrows, numbered step
badges, CJK-ready callout pills, and optional spotlight dimming onto screenshots.
Also provides a 0..1000 coordinate grid helper for vision-grounded positioning.

Runs via CLI (`python3 scripts/annotate.py` or `uv run --with pillow python ...`)
or imported directly from Python (requires Pillow).
"""

from __future__ import annotations

import argparse
import glob
import json
import math
import os
import sys
from pathlib import Path
from typing import Any

# Auto-reexec with Hermes bundled Python if invoked via system python without PIL
try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    candidates = sorted(
        glob.glob(os.path.expanduser("~/.hermes/tools/python-*/bin/python3")),
        reverse=True,
    )
    for py in candidates:
        if os.path.realpath(py) != os.path.realpath(sys.executable):
            os.execv(py, [py, *sys.argv])
    raise SystemExit(
        "Pillow (PIL) is required. Install with `pip install pillow` or run via "
        "`uv run --with pillow python scripts/annotate.py ...`."
    )

COLORS: dict[str, tuple[int, int, int]] = {
    "red": (255, 59, 48),       # Apple System Red
    "orange": (255, 149, 0),    # Apple System Orange
    "blue": (0, 122, 255),      # Apple System Blue
    "green": (52, 199, 89),     # Apple System Green
    "purple": (175, 82, 222),   # Apple System Purple
    "yellow": (255, 204, 0),    # Apple System Yellow
    "cyan": (0, 180, 216),
    "pink": (255, 45, 85),
}

CJK_FONT_CANDIDATES = [
    # macOS user & system fonts
    "~/Library/Fonts/HarmonyOS_SansSC_Bold.ttf",
    "~/Library/Fonts/NotoSansCJKsc-Bold.otf",
    "~/Library/Fonts/HarmonyOS_SansSC_Medium.ttf",
    "~/Library/Fonts/NotoSansCJKsc-Medium.otf",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    # Linux fonts
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
    # Windows fonts
    "C:/Windows/Fonts/msyhbd.ttc",
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simhei.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    # Generic Latin fallbacks
    "/System/Library/Fonts/SFNS.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def _resolve_color(color: str | list[int] | tuple[int, int, int] | None) -> tuple[int, int, int]:
    if color is None:
        return COLORS["red"]
    if isinstance(color, (list, tuple)) and len(color) >= 3:
        return (int(color[0]), int(color[1]), int(color[2]))
    s = str(color).strip().lower()
    if s in COLORS:
        return COLORS[s]
    if s.startswith("#"):
        h = s[1:]
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        if len(h) == 6:
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    return COLORS["red"]


def _text_color_for_bg(rgb: tuple[int, int, int]) -> tuple[int, int, int, int]:
    # Relative luminance check so yellow/light pills get dark text
    r, g, b = rgb
    luma = 0.299 * r + 0.587 * g + 0.114 * b
    return (24, 24, 28, 255) if luma > 180 else (255, 255, 255, 255)


def _find_font_path() -> str | None:
    for p in CJK_FONT_CANDIDATES:
        ep = os.path.expanduser(p)
        if os.path.exists(ep):
            return ep
    # macOS AssetsV2 PingFang fallback
    for p in sorted(glob.glob("/System/Library/AssetsV2/**/PingFang.ttc", recursive=True)):
        if os.path.exists(p):
            return p
    return None


_FONT_CACHE: dict[int, ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}
_FONT_PATH: str | None = None
_FONT_SEARCHED = False


def _get_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    global _FONT_PATH, _FONT_SEARCHED
    size = max(10, int(round(size)))
    if size in _FONT_CACHE:
        return _FONT_CACHE[size]
    if not _FONT_SEARCHED:
        _FONT_PATH = _find_font_path()
        _FONT_SEARCHED = True
    if _FONT_PATH:
        try:
            font = ImageFont.truetype(_FONT_PATH, size=size)
            _FONT_CACHE[size] = font
            return font
        except Exception:
            pass
    font = ImageFont.load_default()
    _FONT_CACHE[size] = font
    return font


def _map_point(
    x: float,
    y: float,
    img_w: int,
    img_h: int,
    coord_space: str,
    window_bounds: list[float] | None = None,
    viewport: list[float] | None = None,
    dpr: float | None = None,
) -> tuple[float, float]:
    cs = (coord_space or "px").lower()
    if cs == "px":
        return float(x), float(y)
    if cs == "norm1000":
        return (x / 1000.0) * img_w, (y / 1000.0) * img_h
    if cs == "norm1":
        return x * img_w, y * img_h
    if cs == "window":
        if not window_bounds or len(window_bounds) != 4:
            raise ValueError("coord_space='window' requires window_bounds=[wx, wy, ww, wh]")
        wx, wy, ww, wh = [float(v) for v in window_bounds]
        return (x - wx) * img_w / ww, (y - wy) * img_h / wh
    if cs == "css":
        if viewport and len(viewport) == 2:
            vw, vh = float(viewport[0]), float(viewport[1])
            return x * img_w / vw, y * img_h / vh
        scale = float(dpr or 2.0)
        return x * scale, y * scale
    raise ValueError(f"Unsupported coord_space: {coord_space}")


def _map_rect(
    item: dict[str, Any],
    img_w: int,
    img_h: int,
    coord_space: str,
    window_bounds: list[float] | None,
    viewport: list[float] | None,
    dpr: float | None,
) -> tuple[float, float, float, float] | None:
    if "bbox" in item and item["bbox"] is not None:
        x1, y1, x2, y2 = [float(v) for v in item["bbox"]]
        p1 = _map_point(x1, y1, img_w, img_h, coord_space, window_bounds, viewport, dpr)
        p2 = _map_point(x2, y2, img_w, img_h, coord_space, window_bounds, viewport, dpr)
        return (min(p1[0], p2[0]), min(p1[1], p2[1]), max(p1[0], p2[0]), max(p1[1], p2[1]))
    if "rect" in item and item["rect"] is not None:
        rx, ry, rw, rh = [float(v) for v in item["rect"]]
        p1 = _map_point(rx, ry, img_w, img_h, coord_space, window_bounds, viewport, dpr)
        p2 = _map_point(rx + rw, ry + rh, img_w, img_h, coord_space, window_bounds, viewport, dpr)
        return (min(p1[0], p2[0]), min(p1[1], p2[1]), max(p1[0], p2[0]), max(p1[1], p2[1]))
    if "center" in item and item["center"] is not None:
        cx, cy = [float(v) for v in item["center"]]
        r = float(item.get("radius", 24))
        p1 = _map_point(cx - r, cy - r, img_w, img_h, coord_space, window_bounds, viewport, dpr)
        p2 = _map_point(cx + r, cy + r, img_w, img_h, coord_space, window_bounds, viewport, dpr)
        return (min(p1[0], p2[0]), min(p1[1], p2[1]), max(p1[0], p2[0]), max(p1[1], p2[1]))
    return None


def _overlap_area(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ix1 = max(a[0], b[0])
    iy1 = max(a[1], b[1])
    ix2 = min(a[2], b[2])
    iy2 = min(a[3], b[3])
    if ix2 <= ix1 or iy2 <= iy1:
        return 0.0
    return (ix2 - ix1) * (iy2 - iy1)


def _clamp_box(
    x1: float, y1: float, w: float, h: float, img_w: float, img_h: float, margin: float
) -> tuple[float, float, float, float]:
    x1 = max(margin, min(x1, img_w - margin - w))
    y1 = max(margin, min(y1, img_h - margin - h))
    return (x1, y1, x1 + w, y1 + h)


def _measure_text(text: str, font: ImageFont.FreeTypeFont | ImageFont.ImageFont) -> tuple[float, float, float, float]:
    # Returns (width, height, offset_x, offset_y)
    dummy = Image.new("RGBA", (1, 1))
    d = ImageDraw.Draw(dummy)
    b = d.textbbox((0, 0), text, font=font)
    return (b[2] - b[0], b[3] - b[1], b[0], b[1])


def _draw_arrow(
    draw: ImageDraw.ImageDraw,
    start: tuple[float, float],
    end: tuple[float, float],
    color: tuple[int, int, int],
    stroke: float,
    head_len: float,
    head_width: float,
    halo: bool = True,
) -> None:
    sx, sy = start
    ex, ey = end
    dx, dy = ex - sx, ey - sy
    dist = math.hypot(dx, dy)
    if dist < 4:
        return
    ux, uy = dx / dist, dy / dist
    px, py = -uy, ux

    # Pull shaft end slightly inside arrowhead base so tip stays sharp
    eff_head = min(head_len, dist * 0.45)
    eff_hw = head_width * (eff_head / head_len) if head_len > 0 else head_width
    bx = ex - ux * eff_head
    by = ey - uy * eff_head
    shaft_end_x = ex - ux * (eff_head * 0.72)
    shaft_end_y = ey - uy * (eff_head * 0.72)

    p_tip = (ex, ey)
    p_left = (bx + px * eff_hw * 0.5, by + py * eff_hw * 0.5)
    p_right = (bx - px * eff_hw * 0.5, by - py * eff_hw * 0.5)

    if halo:
        halo_w = max(2, int(round(stroke * 1.9)))
        halo_color = (255, 255, 255, 235)
        draw.line([(sx, sy), (shaft_end_x, shaft_end_y)], fill=halo_color, width=halo_w)
        # Round end cap on start
        r_cap = halo_w / 2.0
        draw.ellipse([sx - r_cap, sy - r_cap, sx + r_cap, sy + r_cap], fill=halo_color)
        # Slightly expanded triangle for white halo
        pad_h = stroke * 0.65
        h_tip = (ex + ux * pad_h * 1.2, ey + uy * pad_h * 1.2)
        h_left = (
            p_left[0] - ux * pad_h * 0.7 + px * pad_h * 0.9,
            p_left[1] - uy * pad_h * 0.7 + py * pad_h * 0.9,
        )
        h_right = (
            p_right[0] - ux * pad_h * 0.7 - px * pad_h * 0.9,
            p_right[1] - uy * pad_h * 0.7 - py * pad_h * 0.9,
        )
        draw.polygon([h_tip, h_left, h_right], fill=halo_color)

    sw = max(2, int(round(stroke)))
    c = (*color, 255)
    draw.line([(sx, sy), (shaft_end_x, shaft_end_y)], fill=c, width=sw)
    r_s = sw / 2.0
    draw.ellipse([sx - r_s, sy - r_s, sx + r_s, sy + r_s], fill=c)
    draw.polygon([p_tip, p_left, p_right], fill=c)


def _draw_pill(
    draw: ImageDraw.ImageDraw,
    box: tuple[float, float, float, float],
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    color: tuple[int, int, int],
    radius: float,
    border_w: float,
    shadow_offset: float,
) -> None:
    x1, y1, x2, y2 = box
    # Soft drop shadow
    draw.rounded_rectangle(
        [x1 + shadow_offset, y1 + shadow_offset * 1.3, x2 + shadow_offset, y2 + shadow_offset * 1.3],
        radius=radius,
        fill=(0, 0, 0, 110),
    )
    # White outer border + solid fill
    draw.rounded_rectangle(
        [x1 - border_w, y1 - border_w, x2 + border_w, y2 + border_w],
        radius=radius + border_w,
        fill=(255, 255, 255, 245),
    )
    draw.rounded_rectangle([x1, y1, x2, y2], radius=radius, fill=(*color, 255))

    tw, th, ox, oy = _measure_text(text, font)
    tx = (x1 + x2 - tw) / 2.0 - ox
    ty = (y1 + y2 - th) / 2.0 - oy
    draw.text((tx, ty), text, font=font, fill=_text_color_for_bg(color))


def _draw_step_badge(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    step_text: str,
    radius: float,
    color: tuple[int, int, int],
    border_w: float,
    shadow_offset: float,
) -> tuple[float, float, float, float]:
    # Shadow
    draw.ellipse(
        [
            cx - radius + shadow_offset * 0.7,
            cy - radius + shadow_offset,
            cx + radius + shadow_offset * 0.7,
            cy + radius + shadow_offset,
        ],
        fill=(0, 0, 0, 120),
    )
    # White halo border
    br = radius + border_w
    draw.ellipse([cx - br, cy - br, cx + br, cy + br], fill=(255, 255, 255, 250))
    # Colored circle
    draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=(*color, 255))

    font_size = int(round(radius * (1.25 if len(step_text) <= 1 else 1.0)))
    font = _get_font(font_size)
    tw, th, ox, oy = _measure_text(step_text, font)
    draw.text((cx - tw / 2.0 - ox, cy - th / 2.0 - oy), step_text, font=font, fill=_text_color_for_bg(color))
    return (cx - br, cy - br, cx + br, cy + br)


def _closest_edge_points(
    src: tuple[float, float, float, float],
    dst: tuple[float, float, float, float],
    gap: float,
) -> tuple[tuple[float, float], tuple[float, float]]:
    scx, scy = (src[0] + src[2]) / 2.0, (src[1] + src[3]) / 2.0
    dcx, dcy = (dst[0] + dst[2]) / 2.0, (dst[1] + dst[3]) / 2.0

    # Clamp center of src onto dst rect, and vice versa, to find clean shortest ray
    dx = max(dst[0], min(scx, dst[2]))
    dy = max(dst[1], min(scy, dst[3]))
    sx = max(src[0], min(dx, src[2]))
    sy = max(src[1], min(dy, src[3]))

    vx, vy = dx - sx, dy - sy
    dist = math.hypot(vx, vy)
    if dist < 1e-3:
        vx, vy = dcx - scx, dcy - scy
        dist = math.hypot(vx, vy) or 1.0
    ux, uy = vx / dist, vy / dist
    # Pull back slightly from target border so arrowhead kisses outside of box
    pull_end = min(gap, max(0.0, dist - 8.0))
    pull_start = min(gap * 0.4, max(0.0, dist - pull_end - 8.0))
    return (sx + ux * pull_start, sy + uy * pull_start), (dx - ux * pull_end, dy - uy * pull_end)


def _pick_label_box(
    target: tuple[float, float, float, float],
    pill_w: float,
    pill_h: float,
    img_w: float,
    img_h: float,
    gap: float,
    margin: float,
    preferred: str | list[float] | None,
    avoid_boxes: list[tuple[float, float, float, float]],
) -> tuple[float, float, float, float]:
    tx1, ty1, tx2, ty2 = target
    tcx, tcy = (tx1 + tx2) / 2.0, (ty1 + ty2) / 2.0

    if isinstance(preferred, (list, tuple)) and len(preferred) == 2:
        px, py = float(preferred[0]), float(preferred[1])
        return _clamp_box(px - pill_w / 2.0, py - pill_h / 2.0, pill_w, pill_h, img_w, img_h, margin)

    candidates: dict[str, tuple[float, float]] = {
        "bottom": (tcx - pill_w / 2.0, ty2 + gap),
        "top": (tcx - pill_w / 2.0, ty1 - gap - pill_h),
        "right": (tx2 + gap, tcy - pill_h / 2.0),
        "left": (tx1 - gap - pill_w, tcy - pill_h / 2.0),
        "bottom-right": (tx2 + gap * 0.7, ty2 + gap * 0.7),
        "bottom-left": (tx1 - gap * 0.7 - pill_w, ty2 + gap * 0.7),
        "top-right": (tx2 + gap * 0.7, ty1 - gap * 0.7 - pill_h),
        "top-left": (tx1 - gap * 0.7 - pill_w, ty1 - gap * 0.7 - pill_h),
    }

    pref = str(preferred or "auto").strip().lower()
    if pref in candidates:
        x1, y1 = candidates[pref]
        return _clamp_box(x1, y1, pill_w, pill_h, img_w, img_h, margin)

    # Auto scoring: prefer inside canvas, no overlap with targets or other pills, slight bias toward image center
    icx, icy = img_w / 2.0, img_h / 2.0
    best_box = None
    best_score = float("inf")
    order = ["bottom", "top", "right", "left", "bottom-left", "bottom-right", "top-left", "top-right"]
    for idx, name in enumerate(order):
        rx, ry = candidates[name]
        # Measure how much clamping was needed (out-of-bounds penalty)
        clamped = _clamp_box(rx, ry, pill_w, pill_h, img_w, img_h, margin)
        oob_shift = abs(clamped[0] - rx) + abs(clamped[1] - ry)
        overlap = sum(_overlap_area(clamped, ab) for ab in avoid_boxes)
        # Distance toward image center (prefer open interior when target is near an edge)
        pcx, pcy = (clamped[0] + clamped[2]) / 2.0, (clamped[1] + clamped[3]) / 2.0
        center_dist = math.hypot(pcx - icx, pcy - icy) / max(img_w, img_h)
        score = overlap * 100.0 + oob_shift * 25.0 + center_dist * 40.0 + idx * 4.0
        if score < best_score:
            best_score = score
            best_box = clamped
    assert best_box is not None
    return best_box


def annotate(input_path: str | Path, output_path: str | Path, spec: dict[str, Any]) -> dict[str, Any]:
    """Render UI callout annotations onto input_path and save to output_path."""
    in_path = Path(input_path).expanduser().resolve()
    out_path = Path(output_path).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    base = Image.open(in_path).convert("RGBA")
    orig_w, orig_h = base.size

    coord_space = spec.get("coord_space", "px")
    window_bounds = spec.get("window_bounds")
    viewport = spec.get("viewport")
    dpr = spec.get("dpr")
    items = spec.get("items", [])

    # Step 1: Resolve all item geometries into original image pixel coordinates
    resolved: list[dict[str, Any]] = []
    for raw in items:
        it = dict(raw)
        kind = str(it.get("type", "box")).lower()
        it["type"] = kind
        it["_color"] = _resolve_color(it.get("color"))
        it["_rect"] = _map_rect(it, orig_w, orig_h, coord_space, window_bounds, viewport, dpr)
        if "from" in it and it["from"] is not None:
            it["_from"] = _map_point(
                float(it["from"][0]), float(it["from"][1]), orig_w, orig_h, coord_space, window_bounds, viewport, dpr
            )
        if "to" in it and it["to"] is not None:
            it["_to"] = _map_point(
                float(it["to"][0]), float(it["to"][1]), orig_w, orig_h, coord_space, window_bounds, viewport, dpr
            )
        if "pos" in it and it["pos"] is not None:
            it["_pos"] = _map_point(
                float(it["pos"][0]), float(it["pos"][1]), orig_w, orig_h, coord_space, window_bounds, viewport, dpr
            )
        resolved.append(it)

    # Step 2: Optional crop before drawing so labels stay inside cropped frame
    crop_spec = spec.get("crop", False)
    crop_offset_x, crop_offset_y = 0.0, 0.0
    if crop_spec:
        if isinstance(crop_spec, (list, tuple)) and len(crop_spec) == 4:
            cx, cy, cw, ch = [float(v) for v in crop_spec]
            p1 = _map_point(cx, cy, orig_w, orig_h, coord_space, window_bounds, viewport, dpr)
            p2 = _map_point(cx + cw, cy + ch, orig_w, orig_h, coord_space, window_bounds, viewport, dpr)
            cbox = (
                int(max(0, min(p1[0], p2[0]))),
                int(max(0, min(p1[1], p2[1]))),
                int(min(orig_w, max(p1[0], p2[0]))),
                int(min(orig_h, max(p1[1], p2[1]))),
            )
        elif crop_spec == "auto":
            pts_x: list[float] = []
            pts_y: list[float] = []
            for it in resolved:
                if it.get("_rect"):
                    r = it["_rect"]
                    pts_x.extend([r[0], r[2]])
                    pts_y.extend([r[1], r[3]])
                for k in ("_from", "_to", "_pos"):
                    if it.get(k):
                        pts_x.append(it[k][0])
                        pts_y.append(it[k][1])
            if pts_x and pts_y:
                ux1, ux2 = min(pts_x), max(pts_x)
                uy1, uy2 = min(pts_y), max(pts_y)
                pad_x = max(240.0, (ux2 - ux1) * 0.65, orig_w * 0.14)
                pad_y = max(180.0, (uy2 - uy1) * 0.65, orig_h * 0.14)
                cbox = (
                    int(max(0, ux1 - pad_x)),
                    int(max(0, uy1 - pad_y)),
                    int(min(orig_w, ux2 + pad_x)),
                    int(min(orig_h, uy2 + pad_y)),
                )
            else:
                cbox = (0, 0, orig_w, orig_h)
        else:
            cbox = (0, 0, orig_w, orig_h)

        if cbox[2] - cbox[0] >= 120 and cbox[3] - cbox[1] >= 120:
            base = base.crop(cbox)
            crop_offset_x, crop_offset_y = float(cbox[0]), float(cbox[1])
            for it in resolved:
                if it.get("_rect"):
                    r = it["_rect"]
                    it["_rect"] = (
                        r[0] - crop_offset_x,
                        r[1] - crop_offset_y,
                        r[2] - crop_offset_x,
                        r[3] - crop_offset_y,
                    )
                for k in ("_from", "_to", "_pos"):
                    if it.get(k):
                        it[k] = (it[k][0] - crop_offset_x, it[k][1] - crop_offset_y)

    W, H = base.size
    # Auto visual scale relative to 1000px reference
    user_scale = spec.get("scale")
    scale = float(user_scale) if user_scale else max(0.85, min(2.4, min(W, H) / 850.0))

    # Supersampling factor for crisp anti-aliased curves & arrows
    ss = 2 if max(W, H) <= 2400 else 1

    def S(v: float) -> float:
        return v * scale * ss

    # Expand target rects with comfortable padding
    for it in resolved:
        if it.get("_rect") is not None:
            pad_px = float(it.get("pad", 6)) * scale
            x1, y1, x2, y2 = it["_rect"]
            it["_padded"] = (
                max(2.0, x1 - pad_px),
                max(2.0, y1 - pad_px),
                min(W - 2.0, x2 + pad_px),
                min(H - 2.0, y2 + pad_px),
            )
        else:
            it["_padded"] = None

    # Step 3: Optional spotlight dim mask (softly dims surrounding UI, keeps targets 100% bright)
    has_targets = any(it["type"] in ("box", "circle") and it["_padded"] for it in resolved)
    spotlight = spec.get("spotlight", has_targets)
    if spotlight and has_targets:
        dim_alpha = int(spec.get("spotlight_alpha", 96))
        dim_layer = Image.new("RGBA", (W * ss, H * ss), (12, 16, 24, dim_alpha))
        mask_draw = ImageDraw.Draw(dim_layer)
        cut_rad = S(10)
        for it in resolved:
            if it["type"] in ("box", "circle") and it["_padded"]:
                x1, y1, x2, y2 = [c * ss for c in it["_padded"]]
                if it["type"] == "circle":
                    mask_draw.ellipse([x1, y1, x2, y2], fill=(0, 0, 0, 0))
                else:
                    mask_draw.rounded_rectangle([x1, y1, x2, y2], radius=cut_rad, fill=(0, 0, 0, 0))
        if ss > 1:
            dim_layer = dim_layer.resize((W, H), Image.Resampling.LANCZOS)
        base = Image.alpha_composite(base, dim_layer)

    # Step 4: Draw vector overlay at supersampled resolution
    overlay = Image.new("RGBA", (W * ss, H * ss), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    stroke_w = S(4.2)
    halo_extra = S(2.6)
    corner_r = S(10.0)
    font_size = int(round(S(18.5)))
    label_font = _get_font(font_size)
    pill_pad_x = S(14.0)
    pill_pad_y = S(8.0)
    pill_r = S(9.0)
    pill_border = S(2.2)
    shadow_off = S(3.0)
    badge_r = S(15.0)
    arrow_head_len = S(18.0)
    arrow_head_w = S(14.0)
    label_gap = S(46.0)
    margin = S(14.0)

    # Collect obstacle boxes (in ss space) so labels avoid targets & other labels
    avoid_boxes: list[tuple[float, float, float, float]] = []
    for it in resolved:
        if it["_padded"]:
            p = it["_padded"]
            avoid_boxes.append((p[0] * ss, p[1] * ss, p[2] * ss, p[3] * ss))

    # Optional top title banner
    title = spec.get("title")
    if title:
        title_font = _get_font(int(round(S(20.0))))
        tw, th, _, _ = _measure_text(str(title), title_font)
        pw = tw + S(32.0)
        ph = th + S(16.0)
        # Prefer top-center; if colliding with a target, shift to top-left or bottom-center
        cand_titles = [
            ((W * ss - pw) / 2.0, margin),
            (margin, margin),
            (W * ss - margin - pw, margin),
            ((W * ss - pw) / 2.0, H * ss - margin - ph),
        ]
        chosen_t = cand_titles[0]
        for tx, ty in cand_titles:
            tb = (tx, ty, tx + pw, ty + ph)
            if sum(_overlap_area(tb, ab) for ab in avoid_boxes) == 0:
                chosen_t = (tx, ty)
                break
        tbox = (chosen_t[0], chosen_t[1], chosen_t[0] + pw, chosen_t[1] + ph)
        _draw_pill(draw, tbox, str(title), title_font, (24, 28, 36), S(11.0), S(2.0), shadow_off)
        avoid_boxes.append(tbox)

    # Pass A: Draw boxes and circles first
    for it in resolved:
        kind = it["type"]
        color = it["_color"]
        if kind in ("box", "circle") and it["_padded"]:
            x1, y1, x2, y2 = [c * ss for c in it["_padded"]]
            fill_alpha = int(it.get("fill_alpha", 26))
            fill_rgba = (*color, fill_alpha) if fill_alpha > 0 else None
            outer_w = int(round(stroke_w + halo_extra * 2))
            inner_w = max(2, int(round(stroke_w)))

            if kind == "circle":
                if fill_rgba:
                    draw.ellipse([x1, y1, x2, y2], fill=fill_rgba)
                draw.ellipse(
                    [x1 - halo_extra, y1 - halo_extra, x2 + halo_extra, y2 + halo_extra],
                    outline=(255, 255, 255, 235),
                    width=outer_w,
                )
                draw.ellipse([x1, y1, x2, y2], outline=(*color, 255), width=inner_w)
            else:
                if fill_rgba:
                    draw.rounded_rectangle([x1, y1, x2, y2], radius=corner_r, fill=fill_rgba)
                draw.rounded_rectangle(
                    [x1 - halo_extra, y1 - halo_extra, x2 + halo_extra, y2 + halo_extra],
                    radius=corner_r + halo_extra,
                    outline=(255, 255, 255, 235),
                    width=outer_w,
                )
                draw.rounded_rectangle([x1, y1, x2, y2], radius=corner_r, outline=(*color, 255), width=inner_w)

    # Pass B: Draw explicit arrows, step badges, and callout labels with leader arrows
    for it in resolved:
        kind = it["type"]
        color = it["_color"]
        label = it.get("label")
        step = it.get("step")

        if kind == "arrow" and it.get("_from") and it.get("_to"):
            p_from = (it["_from"][0] * ss, it["_from"][1] * ss)
            p_to = (it["_to"][0] * ss, it["_to"][1] * ss)
            _draw_arrow(draw, p_from, p_to, color, stroke_w * 1.15, arrow_head_len, arrow_head_w)
            if label:
                txt = f"{step}. {label}" if step is not None else str(label)
                tw, th, _, _ = _measure_text(txt, label_font)
                pw, ph = tw + pill_pad_x * 2, th + pill_pad_y * 2
                pbox = _clamp_box(p_from[0] - pw / 2.0, p_from[1] - ph / 2.0, pw, ph, W * ss, H * ss, margin)
                _draw_pill(draw, pbox, txt, label_font, color, pill_r, pill_border, shadow_off)
                avoid_boxes.append(pbox)
            elif step is not None:
                b = _draw_step_badge(draw, p_from[0], p_from[1], str(step), badge_r, color, pill_border, shadow_off)
                avoid_boxes.append(b)
            continue

        if kind in ("text", "callout") and label:
            pos = it.get("_pos")
            if pos is None and it["_padded"]:
                r = it["_padded"]
                pos = ((r[0] + r[2]) / 2.0, (r[1] + r[3]) / 2.0)
            if pos is not None:
                txt = f"{step}. {label}" if step is not None else str(label)
                tw, th, _, _ = _measure_text(txt, label_font)
                pw, ph = tw + pill_pad_x * 2, th + pill_pad_y * 2
                pbox = _clamp_box(pos[0] * ss - pw / 2.0, pos[1] * ss - ph / 2.0, pw, ph, W * ss, H * ss, margin)
                _draw_pill(draw, pbox, txt, label_font, color, pill_r, pill_border, shadow_off)
                avoid_boxes.append(pbox)
            continue

        if kind in ("box", "circle") and it["_padded"]:
            tbox = tuple(c * ss for c in it["_padded"])
            # Numbered step badge anchored cleanly at top-left corner of box
            if step is not None:
                bx = max(margin + badge_r, min(tbox[0], W * ss - margin - badge_r))
                by = max(margin + badge_r, min(tbox[1], H * ss - margin - badge_r))
                b_rect = _draw_step_badge(draw, bx, by, str(step), badge_r, color, pill_border, shadow_off)
                avoid_boxes.append(b_rect)

            if label:
                txt = str(label)
                tw, th, _, _ = _measure_text(txt, label_font)
                pw, ph = tw + pill_pad_x * 2, th + pill_pad_y * 2
                pref_pos = it.get("label_pos", "auto")
                if isinstance(pref_pos, (list, tuple)) and len(pref_pos) == 2:
                    mp = _map_point(
                        float(pref_pos[0]), float(pref_pos[1]), orig_w, orig_h, coord_space, window_bounds, viewport, dpr
                    )
                    pref_pos = [(mp[0] - crop_offset_x) * ss, (mp[1] - crop_offset_y) * ss]
                pbox = _pick_label_box(tbox, pw, ph, W * ss, H * ss, label_gap, margin, pref_pos, avoid_boxes)
                if it.get("arrow", True):
                    a_start, a_end = _closest_edge_points(pbox, tbox, S(6.0))
                    _draw_arrow(draw, a_start, a_end, color, stroke_w * 1.05, arrow_head_len, arrow_head_w)
                _draw_pill(draw, pbox, txt, label_font, color, pill_r, pill_border, shadow_off)
                avoid_boxes.append(pbox)

    if ss > 1:
        overlay = overlay.resize((W, H), Image.Resampling.LANCZOS)

    out = Image.alpha_composite(base, overlay)
    if out_path.suffix.lower() in (".jpg", ".jpeg"):
        out.convert("RGB").save(out_path, quality=92)
    else:
        out.save(out_path)

    return {
        "ok": True,
        "output": str(out_path),
        "size": [W, H],
        "orig_size": [orig_w, orig_h],
        "items_drawn": len(resolved),
        "font": _FONT_PATH or "default",
    }


def render_grid(input_path: str | Path, output_path: str | Path, step: int = 100) -> dict[str, Any]:
    """Overlay a 0..1000 coordinate grid onto input_path to aid vision-grounded positioning."""
    in_path = Path(input_path).expanduser().resolve()
    out_path = Path(output_path).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    base = Image.open(in_path).convert("RGBA")
    W, H = base.size
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    scale = max(0.85, min(2.0, min(W, H) / 900.0))
    font = _get_font(int(round(14 * scale)))
    minor_step = max(25, step // 2)

    # Minor lines
    for v in range(minor_step, 1000, minor_step):
        if v % step == 0:
            continue
        x = int(round(v / 1000.0 * W))
        y = int(round(v / 1000.0 * H))
        draw.line([(x, 0), (x, H)], fill=(0, 200, 255, 55), width=1)
        draw.line([(0, y), (W, y)], fill=(0, 200, 255, 55), width=1)

    # Major lines + coordinate labels
    for v in range(step, 1000, step):
        x = int(round(v / 1000.0 * W))
        y = int(round(v / 1000.0 * H))
        draw.line([(x, 0), (x, H)], fill=(255, 60, 48, 145), width=max(1, int(round(1.5 * scale))))
        draw.line([(0, y), (W, y)], fill=(255, 60, 48, 145), width=max(1, int(round(1.5 * scale))))

        lbl = str(v)
        tw, th, ox, oy = _measure_text(lbl, font)
        pad = 3
        # Top & bottom X labels
        for ly in (4, H - th - 10):
            draw.rectangle([x - tw / 2 - pad, ly, x + tw / 2 + pad, ly + th + pad * 2], fill=(0, 0, 0, 180))
            draw.text((x - tw / 2 - ox, ly + pad - oy), lbl, font=font, fill=(255, 255, 255, 255))
        # Left & right Y labels
        for lx in (4, W - tw - 10):
            draw.rectangle([lx, y - th / 2 - pad, lx + tw + pad * 2, y + th / 2 + pad], fill=(0, 0, 0, 180))
            draw.text((lx + pad - ox, y - th / 2 - oy), lbl, font=font, fill=(255, 255, 255, 255))

    out = Image.alpha_composite(base, overlay)
    out.save(out_path)
    return {"ok": True, "output": str(out_path), "size": [W, H], "grid_step": step}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Annotate UI screenshots with boxes, arrows, badges, and labels.")
    parser.add_argument("input", help="Input screenshot path")
    parser.add_argument("output", help="Output annotated PNG path")
    parser.add_argument("--spec", help="Path to JSON spec file (use '-' for stdin)")
    parser.add_argument("--spec-json", help="Inline JSON spec string")
    parser.add_argument("--grid", action="store_true", help="Render 0..1000 coordinate grid instead of annotations")
    parser.add_argument("--grid-step", type=int, default=100, help="Major grid interval (default 100)")
    args = parser.parse_args(argv)

    if args.grid:
        res = render_grid(args.input, args.output, step=args.grid_step)
        print(json.dumps(res, ensure_ascii=False))
        return 0

    if args.spec_json:
        spec = json.loads(args.spec_json)
    elif args.spec == "-":
        spec = json.loads(sys.stdin.read())
    elif args.spec:
        spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    else:
        raise SystemExit("Provide --spec, --spec-json, or --grid")

    res = annotate(args.input, args.output, spec)
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
