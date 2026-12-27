#!/usr/bin/env python3
"""Render available cursor themes as PNG contact sheets with ten cursors per row."""
from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from colorsys import hls_to_rgb, rgb_to_hls
from pathlib import Path
from typing import Any

COLUMNS = 10
CELL_SIZE = 64
PADDING = 8
ICON_SIZE = 48
THEME_BACKGROUNDS = {
    "light": ("#f5f4f8", "#ffffff"),
    "dark": ("#17171c", "#24242b"),
}


def number(value: Any) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"expected a finite number, got {value!r}")
    return f"{value:g}"


def point(value: Any) -> str:
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f"expected a two-number point, got {value!r}")
    return f"{number(value[0])} {number(value[1])}"


def path_data(commands: Any) -> str:
    if not isinstance(commands, list):
        raise ValueError("shape cmds must be an array")
    parts: list[str] = []
    for command in commands:
        if not isinstance(command, dict):
            raise ValueError("path command must be an object")
        op = command.get("op")
        if op in ("M", "L"):
            parts.append(f"{op} {point(command.get('p'))}")
        elif op == "Q":
            parts.append(f"Q {point(command.get('c'))} {point(command.get('p'))}")
        elif op == "C":
            parts.append(
                f"C {point(command.get('c1'))} {point(command.get('c2'))} {point(command.get('p'))}"
            )
        elif op == "Z":
            parts.append("Z")
        else:
            raise ValueError(f"unsupported path command: {op!r}")
    return " ".join(parts)


def rgb_hex(value: Any) -> str:
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(f"palette color must be an RGB triplet, got {value!r}")
    components = []
    for component in value:
        if isinstance(component, bool) or not isinstance(component, int) or not 0 <= component <= 255:
            raise ValueError(f"invalid RGB component: {component!r}")
        components.append(component)
    return "#" + "".join(f"{component:02x}" for component in components)


def palette_colors(palette: Any) -> dict[str, str]:
    if not isinstance(palette, dict) or not isinstance(palette.get("tokens"), dict):
        raise ValueError("pack palette must contain a tokens object")
    seed = palette.get("default_seed", [128, 128, 128])
    seed_hex = rgb_hex(seed)
    seed_rgb = [int(seed_hex[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    hue, _, saturation = rgb_to_hls(*seed_rgb)
    colors: dict[str, str] = {}
    for name, token in palette["tokens"].items():
        if not isinstance(token, dict):
            raise ValueError(f"palette token {name!r} must be an object")
        mode = token.get("mode")
        if mode == "fixed":
            colors[name] = rgb_hex(token.get("color"))
        elif mode in ("primary_tone", "neutral_tone"):
            tone = token.get("tone")
            if isinstance(tone, bool) or not isinstance(tone, (int, float)) or not 0 <= tone <= 100:
                raise ValueError(f"palette token {name!r} has an invalid tone")
            token_hue, token_saturation = (hue, saturation) if mode == "primary_tone" else (0, 0)
            rgb = hls_to_rgb(token_hue, tone / 100, token_saturation)
            colors[name] = "#" + "".join(f"{round(channel * 255):02x}" for channel in rgb)
        else:
            raise ValueError(f"unsupported palette mode for {name!r}: {mode!r}")
    return colors


def color(value: Any, colors: dict[str, str]) -> str:
    if value is None:
        return "none"
    if not isinstance(value, str):
        raise ValueError(f"shape color must be a token name or null, got {value!r}")
    if value in colors:
        return colors[value]
    if re.fullmatch(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})", value):
        return value
    raise ValueError(f"unknown palette token or invalid color: {value!r}")


def render_shape(shape: Any, colors: dict[str, str]) -> str:
    if not isinstance(shape, dict):
        raise ValueError("cursor shape must be an object")
    attributes = [
        f'd="{html.escape(path_data(shape.get("cmds")), quote=True)}"',
        f'fill="{color(shape.get("fill"), colors)}"',
        f'stroke="{color(shape.get("stroke"), colors)}"',
        f'stroke-width="{number(shape.get("stroke_width", 0))}"',
        'stroke-linecap="round"',
        'stroke-linejoin="round"',
    ]
    if "opacity" in shape:
        opacity = float(number(shape["opacity"]))
        if not 0 <= opacity <= 1:
            raise ValueError("shape opacity must be between 0 and 1")
        attributes.append(f'opacity="{number(opacity)}"')
    dash = shape.get("dash")
    if dash is not None:
        if not isinstance(dash, dict) or "on" not in dash or "off" not in dash:
            raise ValueError("shape dash must contain on and off lengths")
        attributes.append(f'stroke-dasharray="{number(dash["on"])} {number(dash["off"])}"')
    return f"<path {' '.join(attributes)}/>"


def render_bitmap(bitmap: Any, canvas_size: float, name: str) -> str:
    if not isinstance(bitmap, dict):
        raise ValueError(f"cursor {name!r} bitmap must be an object")
    b64 = ""
    frames = bitmap.get("frames")
    if isinstance(frames, list) and frames:
        first = frames[0]
        if isinstance(first, dict) and isinstance(first.get("png_base64"), str):
            b64 = first["png_base64"]
    if not b64 and isinstance(bitmap.get("png_base64"), str):
        b64 = bitmap["png_base64"]
    b64 = "".join(b64.split())
    if not b64:
        raise ValueError(f"cursor {name!r} bitmap must contain png_base64 or frames")

    raw_size = bitmap.get("size")
    if raw_size is None:
        bw, bh = float(canvas_size), float(canvas_size)
    elif (
        isinstance(raw_size, list)
        and len(raw_size) == 2
        and all(not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v) and v > 0 for v in raw_size)
    ):
        bw, bh = float(raw_size[0]), float(raw_size[1])
    else:
        raise ValueError(f"cursor {name!r} bitmap size must be two positive numbers")

    ix = (canvas_size - bw) / 2.0
    iy = (canvas_size - bh) / 2.0
    attrs = [
        f'x="{number(ix)}"',
        f'y="{number(iy)}"',
        f'width="{number(bw)}"',
        f'height="{number(bh)}"',
        f'href="data:image/png;base64,{html.escape(b64, quote=True)}"',
    ]
    if bitmap.get("pixelated"):
        attrs.append('image-rendering="pixelated"')
    return f"<image {' '.join(attrs)}/>"


def make_svg(pack: dict[str, Any], theme: str) -> str:
    themes = pack.get("cursors")
    if not isinstance(themes, dict) or not isinstance(themes.get(theme), dict):
        raise ValueError(f"pack has no {theme!r} cursor theme")
    cursors = list(themes[theme].items())
    if not cursors:
        raise ValueError(f"pack theme {theme!r} contains no cursors")
    canvas_size = pack.get("canvas_size", 32)
    if (
        isinstance(canvas_size, bool)
        or not isinstance(canvas_size, (int, float))
        or not math.isfinite(canvas_size)
        or canvas_size <= 0
    ):
        raise ValueError("canvas_size must be a positive number")

    has_vector = any(isinstance(c, dict) and c.get("bitmap") is None for _, c in cursors)
    colors = palette_colors(pack.get("palette")) if (pack.get("palette") is not None or has_vector) else {}
    rows = (len(cursors) + COLUMNS - 1) // COLUMNS
    width = PADDING * 2 + COLUMNS * CELL_SIZE
    height = PADDING * 2 + rows * CELL_SIZE
    scale = ICON_SIZE / canvas_size
    canvas_background, panel_background = THEME_BACKGROUNDS[theme]
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'<rect width="{width}" height="{height}" fill="{canvas_background}"/>',
        f'<rect x="4" y="4" width="{width - 8}" height="{height - 8}" rx="12" fill="{panel_background}"/>',
    ]
    for index, (name, cursor) in enumerate(cursors):
        if not isinstance(cursor, dict):
            raise ValueError(f"cursor {name!r} must be an object")
        bitmap = cursor.get("bitmap")
        shapes = cursor.get("shapes")
        if bitmap is None and not isinstance(shapes, list):
            raise ValueError(f"cursor {name!r} must contain a bitmap object or shapes array")
        column, row = index % COLUMNS, index // COLUMNS
        x = PADDING + column * CELL_SIZE + (CELL_SIZE - ICON_SIZE) / 2
        y = PADDING + row * CELL_SIZE + (CELL_SIZE - ICON_SIZE) / 2
        parts.append(f'<g transform="translate({x:g} {y:g}) scale({scale:g})">')
        if bitmap is not None:
            parts.append(render_bitmap(bitmap, float(canvas_size), name))
        else:
            parts.extend(render_shape(shape, colors) for shape in shapes)
        parts.append("</g>")
    parts.append("</svg>")
    return "".join(parts)


MAX_PREVIEW_EDGE = 1024


def optimize_png(path: Path, max_edge: int = MAX_PREVIEW_EDGE) -> None:
    """Proportionally cap the longest edge to `max_edge` and compress the PNG if Pillow is installed."""
    try:
        from PIL import Image
    except ImportError:
        return
    with Image.open(path) as im:
        has_alpha = im.mode == "RGBA" and im.getchannel("A").getextrema()[0] < 255
        if not has_alpha and im.mode != "RGB":
            im = im.convert("RGB")
        w, h = im.size
        if max(w, h) > max_edge:
            scale = max_edge / max(w, h)
            im = im.resize(
                (max(1, round(w * scale)), max(1, round(h * scale))),
                Image.Resampling.LANCZOS,
            )
        if not has_alpha:
            im = im.quantize(
                colors=256,
                method=Image.Quantize.FASTOCTREE,
                dither=Image.Dither.NONE,
            )
        im.save(path, format="PNG", optimize=True, compress_level=9)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate PNG previews for each available cursor theme."
    )
    parser.add_argument("pack", type=Path, help="path to a .ffcpack file")
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="directory for preview-light.png and preview-dark.png (default: beside the pack)",
    )
    args = parser.parse_args()

    try:
        import cairosvg
    except ImportError:
        parser.error(
            "CairoSVG is required; install it with: "
            "python -m pip install -r requirements-preview.txt"
        )

    try:
        pack = json.loads(args.pack.read_text(encoding="utf-8"))
        if not isinstance(pack, dict):
            raise ValueError("pack JSON must contain an object")
        themes = pack.get("cursors")
        if not isinstance(themes, dict):
            raise ValueError("pack cursors must contain a theme object")
        available_themes = [theme for theme in ("light", "dark") if theme in themes]
        if not available_themes:
            raise ValueError("pack has no light or dark cursor theme to render")
        output_dir = args.output_dir or args.pack.parent
        output_dir.mkdir(parents=True, exist_ok=True)
        for theme in available_themes:
            svg = make_svg(pack, theme)
            output = output_dir / f"preview-{theme}.png"
            cairosvg.svg2png(bytestring=svg.encode("utf-8"), write_to=str(output))
            optimize_png(output)
            print(f"Created {output} ({COLUMNS} cursors per row)")
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
