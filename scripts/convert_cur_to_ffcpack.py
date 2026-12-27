#!/usr/bin/env python3
"""Interactive / CLI tool to convert Windows .cur / .ani cursors (or a pack folder with install.inf)
into a single-file .ffcpack using optional inline bitmap entries.

Pure Python 3 standard library — no extra dependencies required.
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import struct
import sys
import zlib
from pathlib import Path
from typing import Any

PNG_SIG = b"\x89PNG\r\n\x1a\n"
MAX_IMAGE_EDGE = 512

# Standard Windows cursor registry order / scheme slots -> .ffcpack CursorKind keys.
WIN_SLOT_ORDER = [
    "normal",
    "help",
    "progress",
    "wait",
    "crosshair",
    "text",
    "pen",
    "not-allowed",
    "ns-resize",
    "ew-resize",
    "nwse-resize",
    "nesw-resize",
    "move",
    "alternate",
    "pointer",
    "location",
    "person",
]

# Common filename / INF key aliases -> .ffcpack CursorKind key.
SLOT_ALIASES: dict[str, str] = {
    "normal": "normal",
    "arrow": "normal",
    "pointer_arrow": "normal",
    "select": "normal",
    "default": "normal",
    "help": "help",
    "helpsel": "help",
    "appstarting": "progress",
    "working": "progress",
    "background": "progress",
    "progress": "progress",
    "wait": "wait",
    "busy": "wait",
    "cross": "crosshair",
    "crosshair": "crosshair",
    "precision": "crosshair",
    "ibeam": "text",
    "text": "text",
    "beam": "text",
    "nwpen": "pen",
    "pen": "pen",
    "handwriting": "pen",
    "no": "not-allowed",
    "unavailable": "not-allowed",
    "not-allowed": "not-allowed",
    "forbidden": "not-allowed",
    "sizens": "ns-resize",
    "ns-resize": "ns-resize",
    "vert": "ns-resize",
    "vertical": "ns-resize",
    "sizewe": "ew-resize",
    "ew-resize": "ew-resize",
    "horz": "ew-resize",
    "horizontal": "ew-resize",
    "sizenwse": "nwse-resize",
    "nwse-resize": "nwse-resize",
    "dgn1": "nwse-resize",
    "diag1": "nwse-resize",
    "sizenesw": "nesw-resize",
    "nesw-resize": "nesw-resize",
    "dgn2": "nesw-resize",
    "diag2": "nesw-resize",
    "sizeall": "move",
    "move": "move",
    "all": "move",
    "up": "alternate",
    "alternate": "alternate",
    "uparrow": "alternate",
    "hand": "pointer",
    "link": "pointer",
    "pointer": "pointer",
    "pin": "location",
    "location": "location",
    "person": "person",
    "grab": "grab",
    "openhand": "grab",
    "grabbing": "grabbing",
    "closedhand": "grabbing",
    "copy": "copy",
    "alias": "alias",
    "col-resize": "col-resize",
    "row-resize": "row-resize",
    "vertical-text": "vertical-text",
    "cell": "cell",
    "zoom-in": "zoom-in",
    "zoom-out": "zoom-out",
    "context-menu": "context-menu",
    "all-scroll": "all-scroll",
    "right-ptr": "right-ptr",
}


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def encode_rgba_png(width: int, height: int, rgba: bytes) -> bytes:
    """Encode raw top-down RGBA bytes into a valid compressed PNG."""
    stride = width * 4
    raw = bytearray()
    for y in range(height):
        raw.append(0)  # filter type 0 (None)
        raw.extend(rgba[y * stride : (y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=9)
    return PNG_SIG + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", idat) + _png_chunk(b"IEND", b"")


def decode_dib_to_rgba(dib: bytes) -> tuple[int, int, bytes]:
    """Decode an ICO/CUR BITMAPINFOHEADER DIB (32/24/8/4/1-bit BI_RGB) to top-down RGBA."""
    if len(dib) < 40:
        raise ValueError("DIB header too short")
    header_size, width, raw_height, _planes, bpp, compression = struct.unpack_from("<IiiHHI", dib, 0)
    if header_size < 40 or compression != 0:
        raise ValueError(f"Unsupported DIB header (size={header_size}, compression={compression})")
    height = abs(raw_height) // 2  # XOR + AND masks are stacked in CUR/ICO DIBs
    if width <= 0 or height <= 0 or width > MAX_IMAGE_EDGE or height > MAX_IMAGE_EDGE:
        raise ValueError(f"Unsupported cursor image size: {width}x{height}")
    bottom_up = raw_height > 0

    clr_used = struct.unpack_from("<I", dib, 32)[0]
    if bpp <= 8:
        palette_count = clr_used if clr_used > 0 else (1 << bpp)
    else:
        palette_count = 0

    offset = header_size
    palette: list[tuple[int, int, int, int]] = []
    for _ in range(palette_count):
        if offset + 4 > len(dib):
            raise ValueError("Truncated DIB palette")
        b, g, r, _ = dib[offset : offset + 4]
        palette.append((r, g, b, 255))
        offset += 4

    xor_row_stride = ((width * bpp + 31) // 32) * 4
    and_row_stride = ((width + 31) // 32) * 4
    xor_size = xor_row_stride * height
    and_offset = offset + xor_size
    if offset + xor_size > len(dib):
        raise ValueError("Truncated DIB pixel data")
    has_and = and_offset + and_row_stride * height <= len(dib)

    out = bytearray(width * height * 4)
    has_nonzero_alpha = False
    if bpp == 32:
        for y in range(height):
            src_y = (height - 1 - y) if bottom_up else y
            row_start = offset + src_y * xor_row_stride
            for x in range(width):
                px = row_start + x * 4
                if dib[px + 3] != 0:
                    has_nonzero_alpha = True
                    break
            if has_nonzero_alpha:
                break

    for y in range(height):
        src_y = (height - 1 - y) if bottom_up else y
        xor_row = offset + src_y * xor_row_stride
        and_row = and_offset + src_y * and_row_stride
        for x in range(width):
            masked = False
            if has_and:
                byte = dib[and_row + (x // 8)]
                masked = bool((byte >> (7 - (x % 8))) & 1)

            if bpp == 32:
                b, g, r, a = dib[xor_row + x * 4 : xor_row + x * 4 + 4]
                if not has_nonzero_alpha:
                    a = 0 if masked else 255
            elif bpp == 24:
                b, g, r = dib[xor_row + x * 3 : xor_row + x * 3 + 3]
                a = 0 if masked else 255
            elif bpp == 8:
                idx = dib[xor_row + x]
                r, g, b, _ = palette[idx] if idx < len(palette) else (0, 0, 0, 255)
                a = 0 if masked else 255
            elif bpp == 4:
                byte = dib[xor_row + x // 2]
                idx = (byte >> 4) if (x % 2 == 0) else (byte & 0x0F)
                r, g, b, _ = palette[idx] if idx < len(palette) else (0, 0, 0, 255)
                a = 0 if masked else 255
            elif bpp == 1:
                byte = dib[xor_row + x // 8]
                idx = (byte >> (7 - (x % 8))) & 1
                r, g, b, _ = palette[idx] if idx < len(palette) else (0, 0, 0, 255)
                a = 0 if masked else 255
            else:
                raise ValueError(f"Unsupported BMP bit depth: {bpp}")

            dst = (y * width + x) * 4
            out[dst : dst + 4] = bytes((r, g, b, a))

    return width, height, bytes(out)


def _png_dimensions(png: bytes) -> tuple[int, int]:
    if len(png) < 24 or png[:8] != PNG_SIG or png[12:16] != b"IHDR":
        raise ValueError("Invalid PNG data")
    w, h = struct.unpack_from(">II", png, 16)
    return int(w), int(h)


def parse_cur_bytes(data: bytes) -> tuple[bytes, int, int, int, int]:
    """Parse a .cur buffer and return `(png_bytes, width, height, hotspot_x, hotspot_y)`."""
    if len(data) < 6:
        raise ValueError(".cur file too short")
    reserved, img_type, count = struct.unpack_from("<HHH", data, 0)
    if reserved != 0 or img_type not in (1, 2) or count == 0:
        raise ValueError(f"Invalid .cur header (reserved={reserved}, type={img_type}, count={count})")

    best_entry: tuple[int, int, int, int, int, int] | None = None  # (area, w, h, hx, hy, off, size)
    best: tuple[int, int, int, int, int, int, int] | None = None
    for i in range(count):
        base = 6 + i * 16
        if base + 16 > len(data):
            raise ValueError("Truncated .cur directory entry")
        b_w, b_h, _colors, _res, hx, hy, size, off = struct.unpack_from("<BBBBHHII", data, base)
        w = b_w or 256
        h = b_h or 256
        if off + size > len(data):
            continue
        score = w * h
        if best is None or score > best[0]:
            best = (score, w, h, hx, hy, off, size)

    if best is None:
        raise ValueError("No valid image entry found in .cur")

    _, w, h, hx, hy, off, size = best
    payload = data[off : off + size]
    if payload.startswith(PNG_SIG):
        pw, ph = _png_dimensions(payload)
        return payload, pw, ph, hx, hy
    dw, dh, rgba = decode_dib_to_rgba(payload)
    return encode_rgba_png(dw, dh, rgba), dw, dh, hx, hy


def parse_ani_bytes(data: bytes) -> list[tuple[bytes, int, int, int, int, int]]:
    """Parse a Windows .ani RIFF/ACON file.

    Returns a list of `(png_bytes, width, height, hotspot_x, hotspot_y, duration_ms)`.
    """
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"ACON":
        raise ValueError("Not a valid RIFF ACON (.ani) file")

    default_jif_rate = 6  # ~100ms fallback
    rates: list[int] = []
    seq: list[int] = []
    icons: list[bytes] = []

    def walk(start: int, end: int) -> None:
        nonlocal default_jif_rate, rates, seq
        pos = start
        while pos + 8 <= end:
            chunk_id = data[pos : pos + 4]
            chunk_size = struct.unpack_from("<I", data, pos + 4)[0]
            body_start = pos + 8
            body_end = min(body_start + chunk_size, end)
            body = data[body_start:body_end]
            if chunk_id == b"LIST" and len(body) >= 4:
                walk(body_start + 4, body_end)
            elif chunk_id == b"anih" and len(body) >= 32:
                # ANIHeader: cbSize, nFrames, nSteps, cx, cy, cBitCount, cPlanes, JifRate, flags
                default_jif_rate = struct.unpack_from("<I", body, 28)[0] or 1
            elif chunk_id == b"rate":
                rates = list(struct.unpack(f"<{len(body) // 4}I", body[: (len(body) // 4) * 4]))
            elif chunk_id == b"seq ":
                seq = list(struct.unpack(f"<{len(body) // 4}I", body[: (len(body) // 4) * 4]))
            elif chunk_id == b"icon":
                icons.append(body)
            pos = body_start + chunk_size + (chunk_size & 1)

    walk(12, len(data))
    if not icons:
        raise ValueError("No icon frames found in .ani file")

    order = seq if seq else list(range(len(icons)))
    frames: list[tuple[bytes, int, int, int, int, int]] = []
    for step_idx, icon_idx in enumerate(order):
        if icon_idx >= len(icons):
            continue
        png, w, h, hx, hy = parse_cur_bytes(icons[icon_idx])
        jiffies = rates[step_idx] if step_idx < len(rates) else default_jif_rate
        duration_ms = max(16, round(jiffies * 1000.0 / 60.0))
        frames.append((png, w, h, hx, hy, duration_ms))

    if not frames:
        raise ValueError("No decodable frames found in .ani file")
    return frames


def _read_text_auto(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-16", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def parse_inf_mapping(inf_path: Path) -> dict[str, Path]:
    """Parse Windows cursor install.inf and map CursorKind ids to local .cur/.ani paths."""
    text = _read_text_auto(inf_path)
    strings: dict[str, str] = {}
    section = ""
    scheme_reg_line = ""

    for raw_line in text.splitlines():
        line = raw_line.split(";", 1)[0].strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip().lower()
            continue
        if section == "strings" and "=" in line:
            k, v = line.split("=", 1)
            strings[k.strip().lower()] = v.strip().strip('"')
        elif section == "scheme.reg" and "schemes" in line.lower() and "=" in line:
            scheme_reg_line = line
        elif section == "scheme.reg" and not scheme_reg_line and '"' in line:
            scheme_reg_line = line

    def expand(val: str) -> str:
        return re.sub(r"%([^%]+)%", lambda m: strings.get(m.group(1).lower(), m.group(0)), val)

    # First check [Scheme.Reg] comma-separated list of %var% entries.
    mapping: dict[str, Path] = {}
    if scheme_reg_line:
        if "=" in scheme_reg_line:
            rhs = scheme_reg_line.split("=", 1)[-1]
        elif ",," in scheme_reg_line:
            rhs = scheme_reg_line.split(",,", 1)[-1]
        else:
            quoted = re.findall(r'"([^"]*)"', scheme_reg_line)
            rhs = quoted[-1] if quoted else scheme_reg_line
        rhs = expand(rhs).strip().strip('"')
        parts = [p.strip().strip('"') for p in rhs.split(",")]
        for idx, name in enumerate(parts):
            if idx >= len(WIN_SLOT_ORDER) or not name:
                continue
            cand = inf_path.parent / Path(name.replace("\\", "/")).name
            if cand.is_file():
                mapping[WIN_SLOT_ORDER[idx]] = cand

    # Fallback: scan [Strings] keys like pointer="normal.cur", hand="link.ani"
    if not mapping:
        for k, v in strings.items():
            slot = SLOT_ALIASES.get(k)
            if not slot:
                continue
            cand = inf_path.parent / Path(v.replace("\\", "/")).name
            if cand.is_file() and cand.suffix.lower() in (".cur", ".ani"):
                mapping[slot] = cand

    return mapping


def guess_slot_from_filename(path: Path) -> str | None:
    stem = re.sub(r"[^a-z0-9]+", "-", path.stem.lower()).strip("-")
    if stem in SLOT_ALIASES:
        return SLOT_ALIASES[stem]
    for token in stem.split("-"):
        if token in SLOT_ALIASES:
            return SLOT_ALIASES[token]
    return None


def build_cursor_entry(
    path: Path,
    canvas_size: float,
    pixelated: bool,
) -> dict[str, Any]:
    raw = path.read_bytes()
    ext = path.suffix.lower()
    if ext == ".ani":
        frames = parse_ani_bytes(raw)
        first_png, w, h, hx, hy, _ = frames[0]
        hx_norm = round(hx * canvas_size / max(w, 1), 2)
        hy_norm = round(hy * canvas_size / max(h, 1), 2)
        return {
            "hotspot": [hx_norm, hy_norm],
            "bitmap": {
                "png_base64": base64.b64encode(first_png).decode("ascii"),
                "size": [canvas_size, canvas_size],
                "pixelated": pixelated,
                "frames": [
                    {
                        "png_base64": base64.b64encode(f_png).decode("ascii"),
                        "duration_ms": f_ms,
                    }
                    for f_png, _, _, _, _, f_ms in frames
                ],
            },
        }
    elif ext == ".cur":
        png, w, h, hx, hy = parse_cur_bytes(raw)
        hx_norm = round(hx * canvas_size / max(w, 1), 2)
        hy_norm = round(hy * canvas_size / max(h, 1), 2)
        return {
            "hotspot": [hx_norm, hy_norm],
            "bitmap": {
                "png_base64": base64.b64encode(png).decode("ascii"),
                "size": [canvas_size, canvas_size],
                "pixelated": pixelated,
            },
        }
    raise ValueError(f"Unsupported file type: {path.suffix} (expected .cur or .ani)")


def collect_cursors(input_path: Path) -> dict[str, Path]:
    if input_path.is_file():
        slot = guess_slot_from_filename(input_path) or "normal"
        return {slot: input_path}

    infs = sorted(input_path.glob("*.inf"))
    mapping: dict[str, Path] = {}
    if infs:
        mapping.update(parse_inf_mapping(infs[0]))

    for f in sorted(input_path.iterdir()):
        if not f.is_file() or f.suffix.lower() not in (".cur", ".ani"):
            continue
        if f in mapping.values():
            continue
        slot = guess_slot_from_filename(f)
        if slot and slot not in mapping:
            mapping[slot] = f
    return mapping


def prompt(label: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    try:
        val = input(f"{label}{suffix}: ").strip()
    except EOFError:
        return default
    return val or default


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convert Windows .cur / .ani cursors (or folder with install.inf) to .ffcpack."
    )
    parser.add_argument("-i", "--input", type=Path, help="Path to a .cur/.ani file or cursor pack folder")
    parser.add_argument("-o", "--output", type=Path, help="Output .ffcpack path")
    parser.add_argument("--name", help="Cursor pack display name")
    parser.add_argument("--version", help="Pack version (default: 1.0.0)")
    parser.add_argument("--author", help="Pack author")
    parser.add_argument("--min-ffc-version", help="Optional minimum Filide Fluctus Cursor version")
    parser.add_argument("--theme", choices=("both", "light", "dark"), help="Target theme slot(s)")
    parser.add_argument("--pixelated", action="store_true", help="Enable nearest-neighbor scaling for pixel-art cursors")
    parser.add_argument("--canvas-size", type=float, default=32.0, help="Logical canvas size (default: 32.0)")
    args = parser.parse_args()

    interactive = args.input is None or args.name is None
    input_path = args.input
    if input_path is None:
        raw_in = prompt("输入 .cur / .ani 文件或包含 install.inf 的文件夹路径")
        if not raw_in:
            print("已取消：未提供输入路径。", file=sys.stderr)
            return 1
        input_path = Path(raw_in.strip('"').strip("'")).expanduser()
    if not input_path.exists():
        print(f"错误：找不到路径：{input_path}", file=sys.stderr)
        return 1

    mapping = collect_cursors(input_path)
    if not mapping:
        print(f"错误：在 {input_path} 中未找到可识别的 .cur / .ani 光标文件。", file=sys.stderr)
        return 1

    print(f"识别到 {len(mapping)} 个光标槽位：{', '.join(mapping.keys())}")

    default_name = input_path.stem if input_path.is_file() else input_path.name
    name = args.name or (prompt("光标包名称", default_name) if interactive else default_name)
    version = args.version or (prompt("版本号", "1.0.0") if interactive else "1.0.0")
    author = args.author if args.author is not None else (prompt("作者（可留空）", "") if interactive else "")
    min_ffc_version = (
        args.min_ffc_version
        if args.min_ffc_version is not None
        else (prompt("最低客户端版本 min_ffc_version（可留空）", "") if interactive else "")
    )
    theme = args.theme or (prompt("写入主题槽位 (both / light / dark)", "both").lower() if interactive else "both")
    if theme not in ("both", "light", "dark"):
        theme = "both"
    pixelated = args.pixelated
    if interactive and not args.pixelated:
        ans = prompt("是否为像素风光标（关闭抗锯齿）？(y/N)", "N").lower()
        pixelated = ans in ("y", "yes", "1", "true")

    default_slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", name).strip("-").lower() or "custom-cursor"
    default_out = (input_path.parent if input_path.is_file() else input_path.parent) / f"{default_slug}.ffcpack"
    out_path = args.output
    if out_path is None:
        if interactive:
            raw_out = prompt("输出 .ffcpack 路径", str(default_out))
            out_path = Path(raw_out.strip('"').strip("'")).expanduser()
        else:
            out_path = default_out

    entries: dict[str, dict[str, Any]] = {}
    for slot, fpath in mapping.items():
        try:
            entries[slot] = build_cursor_entry(fpath, args.canvas_size, pixelated)
        except Exception as exc:
            print(f"[warn] 跳过 {slot} ({fpath.name}): {exc}", file=sys.stderr)

    if not entries:
        print("错误：所有光标文件均解析失败。", file=sys.stderr)
        return 1

    cursors: dict[str, dict[str, Any]] = {
        "light": dict(entries) if theme in ("both", "light") else {},
        "dark": dict(entries) if theme in ("both", "dark") else {},
    }

    pack: dict[str, Any] = {
        "schema_version": 1,
        "name": name,
        "version": version,
        "author": author,
        "canvas_size": args.canvas_size,
        "palette": {
            "supports_seed": False,
            "default_seed": [5, 150, 105],
            "tokens": {},
        },
        "cursors": cursors,
    }
    if min_ffc_version.strip():
        pack["min_ffc_version"] = min_ffc_version.strip()

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已生成：{out_path}（{len(entries)} 个光标，{out_path.stat().st_size / 1024:.1f} KB）")
    print("提示：当前 .ffcpack 位图字段（bitmap）需配合支持位图兼容的 Filide Fluctus Cursor 版本使用。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
