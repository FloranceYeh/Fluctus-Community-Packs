#!/usr/bin/env python3
"""Check or apply a pack submission described by a GitHub Issue."""
from __future__ import annotations

import argparse
import html
import json
from build_index import cursor_capabilities, normalize_license
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_TOTAL_BYTES = 10 * 1024 * 1024
URL_RE = re.compile(r"https?://[^\s<>\)\]\"']+")
MARKDOWN_LINK_RE = re.compile(r"\[([^]]+)\]\((https?://[^)]+)\)")
PACK_EXTENSIONS = {".ffcpack": "cursor", ".ffmpack": "motion", ".ffapack": "attachment"}
PREVIEW_EXTENSIONS = {".png", ".gif"}


def urls_from_issue(text: str) -> list[str]:
    return list(dict.fromkeys(html.unescape(url).rstrip(".,") for url in URL_RE.findall(text)))


def attachment_urls(text: str) -> tuple[list[str], list[str]]:
    zip_urls: list[str] = []
    preview_urls: list[str] = []
    labelled = {url: label for label, url in MARKDOWN_LINK_RE.findall(text)}
    for url in urls_from_issue(text):
        hint = (labelled.get(url, "") + " " + urlparse(url).path).casefold()
        suffix = Path(urlparse(url).path).suffix.casefold()
        if suffix == ".zip" or hint.endswith(".zip") or " .zip" in hint:
            zip_urls.append(url)
        elif suffix in PREVIEW_EXTENSIONS or any(hint.endswith(ext) for ext in PREVIEW_EXTENSIONS):
            preview_urls.append(url)
    return list(dict.fromkeys(zip_urls)), list(dict.fromkeys(preview_urls))


def issue_field(text: str, label: str) -> str:
    pattern = re.compile(r"###\s+" + re.escape(label) + r"\s*\n\s*([^#]+?)(?=\n###|\Z)", re.IGNORECASE)
    match = pattern.search(text)
    return match.group(1).strip() if match else ""


def validate_json(path: Path, kind: str) -> tuple[dict | None, list[str]]:
    errors: list[str] = []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return None, [f"{path.name}: invalid JSON ({exc})"]
    if not isinstance(data, dict):
        return None, [f"{path.name}: top-level value must be an object"]
    key = "format_version" if kind == "motion" else "schema_version"
    if isinstance(data.get(key), bool) or not isinstance(data.get(key), int):
        errors.append(f"{path.name}: {key} must be an integer")
    for required in ("name", "version"):
        if not isinstance(data.get(required), str) or not data[required].strip():
            errors.append(f"{path.name}: {required} must be a non-empty string")
    return data, errors


def safe_extract(archive: Path, destination: Path) -> list[Path]:
    extracted: list[Path] = []
    total = 0
    with zipfile.ZipFile(archive) as zf:
        for info in zf.infolist():
            name = Path(info.filename)
            if name.is_absolute() or ".." in name.parts:
                raise ValueError(f"zip slip path rejected: {info.filename}")
            if info.is_dir():
                continue
            if info.file_size > MAX_FILE_BYTES:
                raise ValueError(f"file exceeds 5 MiB: {info.filename}")
            total += info.file_size
            if total > MAX_TOTAL_BYTES:
                raise ValueError("uncompressed archive exceeds 10 MiB")
            target = (destination / name).resolve()
            if destination.resolve() not in target.parents:
                raise ValueError(f"zip slip path rejected: {info.filename}")
            if info.external_attr >> 16 & 0o170000 == 0o120000:
                raise ValueError(f"symbolic link rejected: {info.filename}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as source, target.open("wb") as output:
                shutil.copyfileobj(source, output, length=1024 * 64)
            extracted.append(target)
    return extracted


def download(url: str, destination: Path) -> Path:
    suffix = Path(urlparse(url).path).suffix.lower()
    target = destination / ("attachment" + (suffix if suffix in PACK_EXTENSIONS or suffix in PREVIEW_EXTENSIONS or suffix == ".zip" else ".bin"))
    request = urllib.request.Request(url, headers={"User-Agent": "fluctus-community-packs/1"})
    with urllib.request.urlopen(request, timeout=30) as response, target.open("wb") as output:
        size = 0
        while True:
            chunk = response.read(1024 * 64)
            if not chunk:
                break
            size += len(chunk)
            if size > MAX_TOTAL_BYTES:
                raise ValueError(f"download exceeds 10 MiB: {url}")
            output.write(chunk)
    return target


def find_pack(root: Path) -> tuple[Path, str] | None:
    candidates = [(path, PACK_EXTENSIONS[path.suffix.lower()]) for path in root.rglob("*") if path.is_file() and path.suffix.lower() in PACK_EXTENSIONS]
    return candidates[0] if len(candidates) == 1 else None


def slug(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")
    return cleaned[:60] or "submission"


def report(
    data: dict | None,
    kind: str,
    errors: list[str],
    preview_count: int,
    auto_generate_preview: bool = False,
    generated_preview_count: int = 0,
) -> str:
    lines = ["## Fluctus Community Packs 预检结果", ""]
    if errors:
        lines += ["❌ **预检未通过**", ""] + [f"- {error}" for error in errors]
    else:
        key = {"cursor": "cursors", "motion": "motions", "attachment": "attachments"}[kind]
        value = data.get(key, [])
        if kind == "cursor" and isinstance(value, dict):
            count = sum(len(theme) if isinstance(theme, dict) else 0 for theme in value.values())
        else:
            count = len(value) if isinstance(value, (list, dict)) else 0
        if generated_preview_count:
            preview_summary = f"自动生成 {generated_preview_count} 张"
        elif auto_generate_preview:
            preview_summary = "未提供，批准入库时将自动生成"
        else:
            preview_summary = f"{preview_count} 张"
        lines += [
            "✅ **预检通过 ✓**",
            "",
            f"- 类型：{'光标包' if kind == 'cursor' else ('动效包' if kind == 'motion' else '挂件包')}",
            f"- 包名：{data.get('name', '')}",
            f"- 版本：{data.get('version', '')}",
            f"- 作者：{data.get('author') or '未填写'}",
        ]
        if kind == "cursor":
            caps = cursor_capabilities(data)
            parts = []
            if caps["light_count"]:
                parts.append(f"亮色 {caps['light_count']}")
            if caps["dark_count"]:
                parts.append(f"暗色 {caps['dark_count']}")
            if not parts:
                parts.append("亮色 0")
            capabilities = ["支持种子色"] if caps["supports_seed"] else ["固定配色"]
            if caps["supports_path_invert"]:
                capabilities.append("支持反色")
            lines += [
                f"- 光标数量：{' + '.join(parts)}",
                f"- 能力：{' · '.join(capabilities)}",
            ]
        else:
            lines.append(f"- 数量：{count}")
        lines.append(f"- 预览图：{preview_summary}")
    return "\n".join(lines)


def generate_previews(pack: Path, output_dir: Path) -> list[Path]:
    renderer = ROOT / "scripts" / "render_cursor_preview.py"
    completed = subprocess.run(
        [sys.executable, str(renderer), str(pack), "--output-dir", str(output_dir)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if completed.returncode:
        detail = completed.stderr.strip() or completed.stdout.strip()
        raise ValueError(f"automatic preview generation failed: {detail}")
    previews = sorted(output_dir.glob("preview-*.png"))
    if not previews:
        raise ValueError("automatic preview generation produced no preview images")
    return previews


def process(mode: str, issue_body: str, author: str, license_value: str = "", description: str = "") -> str:
    urls = urls_from_issue(issue_body)
    zip_urls, preview_urls = attachment_urls(issue_body)
    if len(zip_urls) != 1:
        return "## Fluctus Community Packs 预检结果\n\n❌ **预检未通过**\n\n- 需要在 Issue 中附加一个 zip 文件，内含一个 .ffcpack、.ffmpack 或 .ffapack。"
    with tempfile.TemporaryDirectory(prefix="fluctus-submission-") as temporary:
        work = Path(temporary)
        try:
            archive = download(zip_urls[0], work)
            if archive.suffix != ".zip":
                archive = archive.with_suffix(".zip")
                Path(download(zip_urls[0], work)).replace(archive)
            extracted = work / "extracted"
            extracted.mkdir()
            files = safe_extract(archive, extracted)
            found = find_pack(extracted)
            if found is None:
                return "## Fluctus Community Packs 预检结果\n\n❌ **预检未通过**\n\n- 压缩包必须且只能包含一个 .ffcpack、.ffmpack 或 .ffapack 文件。"
            pack, kind = found
            data, errors = validate_json(pack, kind)
            preview_files = [path for path in files if path.suffix.lower() in PREVIEW_EXTENSIONS]
            if not preview_files and preview_urls:
                preview_files.extend(download(url, work) for url in preview_urls)
            auto_generate_preview = (
                kind == "cursor" and not preview_files and not errors and data is not None
            )
            generated_preview_count = 0
            if mode == "apply" and auto_generate_preview:
                generated_dir = work / "generated-previews"
                generated_dir.mkdir()
                preview_files = generate_previews(pack, generated_dir)
                generated_preview_count = len(preview_files)
            result = report(
                data,
                kind,
                errors,
                len(preview_files),
                auto_generate_preview,
                generated_preview_count,
            )
            if mode == "apply" and not errors and data is not None:
                dir_map = {"cursor": "cursor-packs", "motion": "motion-packs", "attachment": "attachment-packs"}
                directory = ROOT / dir_map[kind] / (slug(author) + "-" + slug(str(data["name"])))
                if directory.exists():
                    raise ValueError("destination already exists: " + str(directory.relative_to(ROOT)))
                directory.mkdir(parents=True)
                minified = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
                (directory / pack.name).write_text(minified, encoding="utf-8")
                for preview in preview_files:
                    shutil.copy2(preview, directory / (preview.name if preview.name.startswith("preview") else "preview" + preview.suffix.lower()))
                license_value = license_value or issue_field(issue_body, "开源或分发协议")
                license_value, lic_warn = normalize_license(license_value)
                if lic_warn:
                    result += "\n- ⚠️ " + lic_warn
                description = description or issue_field(issue_body, "简介与适配版本")
                meta = {key: value for key, value in (("license", license_value), ("description", description)) if value and key not in data}
                if meta:
                    (directory / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                subprocess.run([sys.executable, str(ROOT / "scripts" / "build_index.py")], check=True, cwd=ROOT)
                result += "\\n\\n已写入 " + str(directory.relative_to(ROOT).as_posix()) + "，索引已更新。"
            return result
        except (OSError, ValueError, zipfile.BadZipFile, urllib.error.URLError) as exc:
            return "## Fluctus Community Packs 预检结果\\n\\n❌ **预检未通过**\\n\\n- " + str(exc)

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("check", "apply"), required=True)
    parser.add_argument("--body", default="")
    parser.add_argument("--body-file", type=Path)
    parser.add_argument("--author", default="community")
    parser.add_argument("--license", default="")
    parser.add_argument("--description", default="")
    args = parser.parse_args()
    body = args.body_file.read_text(encoding="utf-8") if args.body_file else args.body
    print(process(args.mode, body, args.author, args.license, args.description))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
