#!/usr/bin/env python3
"""Validate community packs and build the repository catalogue."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_FILE_BYTES = 5 * 1024 * 1024
PREVIEWS = ("preview-light.png", "preview-dark.png", "preview.png", "preview.gif")


class ValidationError(Exception):
    pass


def fail(errors: list[str], message: str) -> None:
    errors.append(message)


def load_json(path: Path, errors: list[str]) -> dict | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        fail(errors, f"{path.relative_to(ROOT)}: invalid JSON ({exc})")
        return None
    if not isinstance(value, dict):
        fail(errors, f"{path.relative_to(ROOT)}: top-level JSON must be an object")
        return None
    return value


def nonempty_string(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def count_items(value: object) -> int:
    if isinstance(value, list):
        return len(value)
    if isinstance(value, dict):
        return len(value)
    return 0


DYNAMIC_TOKEN_MODES = {"primary_tone", "secondary_tone", "neutral_tone", "role"}


def cursor_capabilities(data: dict) -> dict:
    """Return light/dark cursor counts and capabilities derived from pack content."""
    themes = data.get("cursors")
    themes = themes if isinstance(themes, dict) else {}
    palette = data.get("palette")
    palette = palette if isinstance(palette, dict) else {}
    tokens = palette.get("tokens")
    tokens = tokens if isinstance(tokens, dict) else {}

    dynamic_tokens = {
        name
        for name, token in tokens.items()
        if isinstance(token, dict) and token.get("mode") in DYNAMIC_TOKEN_MODES
    }

    supports_path_invert = False
    supports_seed = palette.get("supports_seed") is True and bool(dynamic_tokens)
    for theme in themes.values():
        if not isinstance(theme, dict):
            continue
        for cursor in theme.values():
            if not isinstance(cursor, dict):
                continue
            shapes = cursor.get("shapes")
            if not isinstance(shapes, list):
                continue
            for shape in shapes:
                if not isinstance(shape, dict):
                    continue
                invert = shape.get("invert")
                if isinstance(invert, str) and invert.strip().lower() not in ("", "none"):
                    supports_path_invert = True
                if shape.get("recolorable") is False:
                    continue
                if any(
                    isinstance(shape.get(key), str) and shape.get(key) in dynamic_tokens
                    for key in ("fill", "stroke")
                ):
                    supports_seed = True

    return {
        "light_count": count_items(themes.get("light")),
        "dark_count": count_items(themes.get("dark")),
        "supports_seed": supports_seed,
        "supports_path_invert": supports_path_invert,
    }


SPDX_ALLOWLIST = {
    "MIT",
    "GPL-3.0-only",
    "GPL-3.0-or-later",
    "Apache-2.0",
    "BSD-2-Clause",
    "BSD-3-Clause",
    "ISC",
    "MPL-2.0",
    "Unlicense",
    "CC0-1.0",
    "CC-BY-4.0",
    "CC-BY-SA-4.0",
    "CC-BY-NC-4.0",
    "CC-BY-NC-SA-4.0",
}

SPDX_ALIASES = {
    "mit": "MIT",
    "gplv3": "GPL-3.0-only",
    "gpl-3.0": "GPL-3.0-only",
    "gpl 3.0": "GPL-3.0-only",
    "gpl-3.0-only": "GPL-3.0-only",
    "gpl-3.0-or-later": "GPL-3.0-or-later",
    "gplv3+": "GPL-3.0-or-later",
    "apache 2.0": "Apache-2.0",
    "apache-2.0": "Apache-2.0",
    "apache2": "Apache-2.0",
    "cc0": "CC0-1.0",
    "cc0 1.0": "CC0-1.0",
    "cc0-1.0": "CC0-1.0",
    "cc by 4.0": "CC-BY-4.0",
    "cc-by-4.0": "CC-BY-4.0",
    "cc by-sa 4.0": "CC-BY-SA-4.0",
    "cc-by-sa-4.0": "CC-BY-SA-4.0",
    "cc by-nc 4.0": "CC-BY-NC-4.0",
    "cc-by-nc-4.0": "CC-BY-NC-4.0",
    "cc by-nc-sa 4.0": "CC-BY-NC-SA-4.0",
    "cc-by-nc-sa-4.0": "CC-BY-NC-SA-4.0",
}


def normalize_license(raw: str) -> tuple[str, str | None]:
    """Normalize common license aliases to SPDX IDs and return an optional warning."""
    cleaned = " ".join(str(raw).strip().split())
    if not cleaned:
        return "", None
    canonical = SPDX_ALIASES.get(cleaned.lower(), cleaned)
    if canonical in SPDX_ALLOWLIST:
        return canonical, None
    return canonical, f"非白名单 SPDX 协议标识：{canonical}（请确认是否为标准 SPDX ID）"


EFFECT_CHANNELS = {"trail_opacity", "ripple_opacity", "particle_opacity"}


def motion_capabilities(data: dict) -> dict:
    events: list[str] = []
    uses_physical_inputs = False
    uses_declarative_waves = False
    uses_effects = False
    uses_operators = False
    motions = data.get("motions")
    if isinstance(motions, list):
        for motion in motions:
            if not isinstance(motion, dict):
                continue
            applies = motion.get("applies_to")
            if isinstance(applies, list):
                for ev in applies:
                    if isinstance(ev, str) and ev and ev not in events:
                        events.append(ev)
            if motion.get("operator") is not None:
                uses_operators = True
            channels = motion.get("channels")
            if isinstance(channels, dict):
                for ch_name, track in channels.items():
                    if ch_name in EFFECT_CHANNELS:
                        uses_effects = True
                    if isinstance(track, dict):
                        if track.get("input") is not None:
                            uses_physical_inputs = True
                        if track.get("wave") is not None:
                            uses_declarative_waves = True
    return {
        "events": events,
        "uses_physical_inputs": uses_physical_inputs,
        "uses_declarative_waves": uses_declarative_waves,
        "uses_effects": uses_effects,
        "uses_operators": uses_operators,
    }


def pack_record(kind: str, directory: Path, errors: list[str]) -> dict | None:
    extension = {"cursor": ".ffcpack", "motion": ".ffmpack", "attachment": ".ffapack"}[kind]
    files = sorted(directory.glob(f"*{extension}"))
    if len(files) != 1:
        fail(errors, f"{directory.relative_to(ROOT)}: expected exactly one {extension} file")
        return None
    pack_file = files[0]
    if pack_file.stat().st_size > MAX_FILE_BYTES:
        fail(errors, f"{pack_file.relative_to(ROOT)}: file exceeds 5 MiB")
    data = load_json(pack_file, errors)
    if data is None:
        return None
    version_key = "format_version" if kind == "motion" else "schema_version"
    version_value = data.get(version_key)
    if isinstance(version_value, bool) or not isinstance(version_value, int):
        fail(errors, f"{pack_file.relative_to(ROOT)}: {version_key} must be an integer")
    for key in ("name", "version"):
        if not nonempty_string(data.get(key)):
            fail(errors, f"{pack_file.relative_to(ROOT)}: {key} must be a non-empty string")
    meta_path = directory / "meta.json"
    meta = load_json(meta_path, errors) if meta_path.exists() else {}
    if meta is None:
        meta = {}
    previews = [name for name in PREVIEWS if (directory / name).is_file()]
    digest = hashlib.sha256(pack_file.read_bytes()).hexdigest()
    record = {
        "type": kind,
        "name": data.get("name", ""),
        "version": data.get("version", ""),
        "author": data.get("author", ""),
        "directory": directory.relative_to(ROOT).as_posix(),
        "file": pack_file.relative_to(ROOT).as_posix(),
        "size_bytes": pack_file.stat().st_size,
        "sha256": digest,
        "previews": [f"{directory.relative_to(ROOT).as_posix()}/{name}" for name in previews],
    }
    if kind == "cursor":
        record["item_count"] = count_items(data.get("cursors"))
        record.update(cursor_capabilities(data))
    elif kind == "attachment":
        attachments = data.get("attachments")
        record["attachment_count"] = count_items(attachments)
        if isinstance(attachments, list):
            record["uses_signals"] = any(
                isinstance(a, dict) and a.get("signals") is not None
                for a in attachments
            )
            names = [
                str(a.get("name") or a.get("id")).strip()
                for a in attachments
                if isinstance(a, dict) and (a.get("name") or a.get("id"))
            ]
            if names:
                record["attachment_names"] = names
    else:
        motions = data.get("motions")
        record["motion_count"] = count_items(motions)
        record["preset_count"] = count_items(data.get("presets"))
        record.update(motion_capabilities(data))
        if isinstance(motions, list):
            names = [
                str(m.get("name") or m.get("id")).strip()
                for m in motions
                if isinstance(m, dict) and (m.get("name") or m.get("id"))
            ]
            if names:
                record["motion_names"] = names
    i18n_out: dict[str, dict[str, str]] = {}
    for source in (data.get("i18n"), meta.get("i18n")):
        if not isinstance(source, dict):
            continue
        for lang, entry in source.items():
            if not nonempty_string(lang) or not isinstance(entry, dict):
                continue
            localized = i18n_out.setdefault(lang.strip(), {})
            for field in ("name", "description"):
                val = entry.get(field)
                if nonempty_string(val):
                    localized[field] = str(val).strip()
    i18n_out = {lang: vals for lang, vals in sorted(i18n_out.items()) if vals}
    if i18n_out:
        record["i18n"] = i18n_out
    for key in ("description", "license", "homepage", "min_ffc_version", "download_url"):
        value = meta.get(key, data.get(key))
        if value not in (None, ""):
            if key == "license":
                value, warn = normalize_license(str(value))
                if warn:
                    print(f"[warn] {directory.relative_to(ROOT).as_posix()}: {warn}", file=sys.stderr)
            record[key] = value
    return record


def build_records() -> tuple[list[dict], list[str]]:
    records: list[dict] = []
    errors: list[str] = []
    seen_names: dict[str, str] = {}
    seen_dirs: dict[str, str] = {}
    for kind, root_name in (("cursor", "cursor-packs"), ("motion", "motion-packs"), ("attachment", "attachment-packs")):
        root = ROOT / root_name
        for directory in sorted(p for p in root.iterdir() if p.is_dir() and p.name != ".git"):
            relative = directory.relative_to(ROOT).as_posix()
            if directory.name in seen_dirs:
                fail(errors, f"duplicate directory name: {directory.name} ({seen_dirs[directory.name]}, {relative})")
            seen_dirs[directory.name] = relative
            record = pack_record(kind, directory, errors)
            if record is None:
                continue
            name_key = str(record["name"]).casefold()
            if name_key in seen_names:
                fail(errors, f"duplicate pack name: {record['name']} ({seen_names[name_key]}, {relative})")
            seen_names[name_key] = relative
            records.append(record)
    records.sort(key=lambda item: (item["type"], str(item["name"]).casefold(), str(item["directory"])))
    return records, errors


def update_readme(records: list[dict]) -> str:
    path = ROOT / "README.md"
    original = path.read_text(encoding="utf-8") if path.exists() else ""
    start = "<!-- PACKS_TABLE_START -->"
    end = "<!-- PACKS_TABLE_END -->"
    table = [start, "| 类型 | 名称 | 版本 | 作者 | 文件 | 预览 |", "| --- | --- | --- | --- | --- | --- |"]
    for item in records:
        previews = "、".join(f"[{Path(p).name}]({p})" for p in item["previews"]) or "—"
        table.append(f"| {'光标' if item['type'] == 'cursor' else ('动效' if item['type'] == 'motion' else '挂件')} | {item['name']} | {item['version']} | {item.get('author') or '—'} | [{Path(item['file']).name}]({item['file']}) | {previews} |")
    table.append(end)
    replacement = "\n".join(table)
    if start in original and end in original:
        before = original.split(start, 1)[0]
        after = original.split(end, 1)[1]
        return before + replacement + after
    return original.rstrip() + "\n\n" + replacement + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="validate without writing generated files")
    args = parser.parse_args()
    records, errors = build_records()
    if errors:
        print("\n".join(f"ERROR: {error}" for error in errors), file=sys.stderr)
        return 1
    if args.check:
        print(f"OK: validated {len(records)} pack(s)")
        return 0
    index = {"schema_version": 1, "generated_at": datetime.now(timezone.utc).isoformat(), "packs": records}
    (ROOT / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (ROOT / "README.md").write_text(update_readme(records), encoding="utf-8")
    print(f"Updated index.json and README.md with {len(records)} pack(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
