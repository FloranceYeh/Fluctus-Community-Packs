#!/usr/bin/env python3
"""Sync community packs to a rolling GitHub Release and emit stats.json.

Keeps `index.json` and `README.md` untouched by hosting both versioned pack
assets (`<dir_basename>-<version>.<ext>`) and cumulative download statistics
(`stats.json`) on a dedicated rolling Release (`packs-dist` by default).
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from build_index import ROOT, build_records  # noqa: E402

SCHEMA_VERSION = 1
DEFAULT_RELEASE_TAG = "packs-dist"
DEFAULT_RELEASE_NAME = "Community Packs Distribution & Stats"
DEFAULT_RELEASE_BODY = (
    "Automated rolling release hosting versioned community pack assets and "
    "cumulative download statistics (`stats.json`) for Filide Fluctus Cursor.\n\n"
    "Do not edit or delete assets manually; this release is maintained by "
    "`.github/workflows/sync-release-stats.yml`."
)
DEFAULT_APP_REPO = "FloranceYeh/Filide-Fluctus-Cursor"
STATS_ASSET_NAME = "stats.json"
USER_AGENT = "Fluctus-Community-Packs-StatsSync/1.0"
API_BASE = "https://api.github.com"

_NON_ASSET_CHAR_RE = re.compile(r"[^A-Za-z0-9._-]+")
_MULTI_DASH_RE = re.compile(r"-+")
_MULTI_DOT_RE = re.compile(r"\.+")
_NEXT_LINK_RE = re.compile(r'<([^>]+)>;\s*rel="next"')

REJECTED_APP_SUFFIXES = (
    ".sha256",
    ".sha512",
    ".asc",
    ".sig",
    ".ffcpack",
    ".ffmpack",
    ".json",
    ".txt",
)
ACCEPTED_APP_SUFFIXES = (
    ".pkg.tar.zst",
    ".tar.gz",
    ".tar.xz",
    ".zip",
    ".exe",
    ".msi",
    ".dmg",
    ".pkg",
    ".appimage",
    ".deb",
    ".rpm",
)


def _as_non_neg_int(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        return 0
    return max(0, value)


def normalize_version_for_asset(raw: str) -> str:
    """Strip a single leading v/V only when immediately followed by an ASCII digit."""
    stripped = raw.strip()
    if len(stripped) >= 2 and stripped[0] in ("v", "V") and stripped[1].isascii() and stripped[1].isdigit():
        return stripped[1:]
    return stripped


def sanitize_asset_token(raw: str) -> str | None:
    """Sanitize a filename component into ASCII [A-Za-z0-9._-] matching the Rust client."""
    cleaned = raw.strip()
    if not cleaned:
        return None
    cleaned = _NON_ASSET_CHAR_RE.sub("-", cleaned)
    cleaned = _MULTI_DASH_RE.sub("-", cleaned)
    cleaned = _MULTI_DOT_RE.sub(".", cleaned)
    cleaned = cleaned.strip(".-")
    return cleaned or None


def release_asset_filename(record: dict[str, Any]) -> str | None:
    """Return deterministic unique Release asset name, or None for external download_url packs."""
    custom_url = str(record.get("download_url") or "").strip()
    if custom_url:
        return None
    directory = str(record.get("directory") or "").strip()
    dir_basename = directory.rsplit("/", 1)[-1]
    dir_token = sanitize_asset_token(dir_basename)
    ver_token = sanitize_asset_token(normalize_version_for_asset(str(record.get("version") or "")))
    if not dir_token or not ver_token:
        raise ValueError(
            f"cannot derive safe Release asset name for directory={directory!r}, "
            f"version={record.get('version')!r}"
        )
    ext = "ffcpack" if record.get("type") == "cursor" else "ffmpack"
    return f"{dir_token}-{ver_token}.{ext}"


def is_app_installer_asset(name: str) -> bool:
    """Return True if a release asset name represents an application installer/package."""
    lower = name.strip().lower()
    if not lower or lower.endswith(REJECTED_APP_SUFFIXES):
        return False
    return lower.endswith(ACCEPTED_APP_SUFFIXES)


def _normalize_prev_pack(entry: object) -> dict[str, Any]:
    if not isinstance(entry, dict):
        return {
            "downloads": 0,
            "archived_downloads": 0,
            "current_version": None,
            "current_asset": None,
            "asset_sha256": None,
            "by_asset": {},
        }
    raw_by_asset = entry.get("by_asset")
    by_asset: dict[str, int] = {}
    if isinstance(raw_by_asset, dict):
        for key, value in raw_by_asset.items():
            if isinstance(key, str) and key.strip():
                by_asset[key.strip()] = _as_non_neg_int(value)
    return {
        "downloads": _as_non_neg_int(entry.get("downloads")),
        "archived_downloads": _as_non_neg_int(entry.get("archived_downloads")),
        "current_version": entry.get("current_version") if isinstance(entry.get("current_version"), str) else None,
        "current_asset": entry.get("current_asset") if isinstance(entry.get("current_asset"), str) else None,
        "asset_sha256": entry.get("asset_sha256") if isinstance(entry.get("asset_sha256"), str) else None,
        "by_asset": by_asset,
    }


def _live_asset_sha256(asset: dict[str, Any]) -> str | None:
    digest = asset.get("digest")
    if not isinstance(digest, str):
        return None
    if digest.lower().startswith("sha256:"):
        hex_part = digest[7:].strip().lower()
        if len(hex_part) == 64:
            return hex_part
    return None


def _needs_replace(record: dict[str, Any], asset_name: str, live_asset: dict[str, Any], prev_pack: dict[str, Any]) -> bool:
    expected_sha = str(record.get("sha256") or "").strip().lower()
    expected_size = _as_non_neg_int(record.get("size_bytes"))
    if _as_non_neg_int(live_asset.get("size")) != expected_size:
        return True
    live_sha = _live_asset_sha256(live_asset)
    if live_sha and expected_sha and live_sha != expected_sha:
        return True
    prev_sha = prev_pack.get("asset_sha256")
    if (
        prev_pack.get("current_asset") == asset_name
        and isinstance(prev_sha, str)
        and prev_sha.strip()
        and expected_sha
        and prev_sha.strip().lower() != expected_sha
    ):
        return True
    return False


def plan_pack_sync(
    records: list[dict[str, Any]],
    live_assets: dict[str, dict[str, Any]],
    prev_packs: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Compute upload/replace/skip actions and ensure asset filename uniqueness."""
    actions: list[dict[str, Any]] = []
    seen_assets: dict[str, str] = {}
    for record in records:
        asset_name = release_asset_filename(record)
        if asset_name is None:
            continue
        directory = str(record["directory"])
        if asset_name in seen_assets:
            raise RuntimeError(
                f"duplicate Release asset filename {asset_name!r} for "
                f"{seen_assets[asset_name]!r} and {directory!r}"
            )
        seen_assets[asset_name] = directory
        live_asset = live_assets.get(asset_name)
        prev_pack = _normalize_prev_pack(prev_packs.get(directory))
        if live_asset is None:
            action = "upload"
        elif _needs_replace(record, asset_name, live_asset, prev_pack):
            action = "replace"
        else:
            action = "skip"
        actions.append(
            {
                "action": action,
                "directory": directory,
                "asset_name": asset_name,
                "record": record,
                "live_asset": live_asset,
            }
        )
    return actions, seen_assets


def compute_next_pack_stats(
    records: list[dict[str, Any]],
    live_assets: dict[str, dict[str, Any]],
    prev_packs: dict[str, Any],
    replaced_live_counts: dict[str, int] | None = None,
) -> dict[str, dict[str, Any]]:
    """Merge live Release asset download counts into a monotonic historical snapshot."""
    replaced = replaced_live_counts or {}
    next_packs: dict[str, dict[str, Any]] = {}
    if isinstance(prev_packs, dict):
        for directory, entry in prev_packs.items():
            if isinstance(directory, str) and directory.strip():
                next_packs[directory.strip()] = _normalize_prev_pack(entry)

    active_dirs: set[str] = set()
    for record in records:
        asset_name = release_asset_filename(record)
        if asset_name is None:
            continue
        directory = str(record["directory"]).strip()
        active_dirs.add(directory)
        pack = _normalize_prev_pack(next_packs.get(directory))
        by_asset = dict(pack["by_asset"])
        archived = pack["archived_downloads"]

        # Refresh any previously known assets for this pack monotonically.
        for key, prev_val in list(by_asset.items()):
            if key == asset_name and asset_name in replaced:
                continue
            live_entry = live_assets.get(key)
            if live_entry is not None:
                by_asset[key] = max(prev_val, _as_non_neg_int(live_entry.get("download_count")))

        # Handle the active version's asset (banking counts before in-place replacement).
        if asset_name in replaced:
            banked = max(by_asset.get(asset_name, 0), _as_non_neg_int(replaced[asset_name]))
            archived += banked
            by_asset[asset_name] = 0
        else:
            live_entry = live_assets.get(asset_name)
            live_count = _as_non_neg_int(live_entry.get("download_count")) if live_entry else 0
            by_asset[asset_name] = max(by_asset.get(asset_name, 0), live_count)

        sorted_by_asset = dict(sorted(by_asset.items()))
        pack["archived_downloads"] = archived
        pack["by_asset"] = sorted_by_asset
        pack["downloads"] = archived + sum(sorted_by_asset.values())
        pack["current_version"] = str(record["version"])
        pack["current_asset"] = asset_name
        pack["asset_sha256"] = str(record["sha256"]).strip().lower()
        next_packs[directory] = pack

    # Keep historical non-active packs intact while refreshing any still-live assets.
    for directory, pack in list(next_packs.items()):
        if directory in active_dirs:
            continue
        by_asset = dict(pack["by_asset"])
        for key, prev_val in list(by_asset.items()):
            live_entry = live_assets.get(key)
            if live_entry is not None:
                by_asset[key] = max(prev_val, _as_non_neg_int(live_entry.get("download_count")))
        sorted_by_asset = dict(sorted(by_asset.items()))
        pack["by_asset"] = sorted_by_asset
        pack["downloads"] = pack["archived_downloads"] + sum(sorted_by_asset.values())
        next_packs[directory] = pack

    return dict(sorted(next_packs.items()))


def aggregate_app_downloads(
    app_repo: str,
    releases: list[dict[str, Any]],
    prev_app: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Aggregate application installer downloads across GitHub Releases monotonically."""
    prev = prev_app if isinstance(prev_app, dict) else {}
    by_release: dict[str, int] = {}
    raw_prev_by_release = prev.get("by_release")
    if isinstance(raw_prev_by_release, dict):
        for tag, value in raw_prev_by_release.items():
            if isinstance(tag, str) and tag.strip():
                by_release[tag.strip()] = _as_non_neg_int(value)

    latest_stable_tag: str | None = None
    first_non_draft_tag: str | None = None
    for release in releases:
        if not isinstance(release, dict) or release.get("draft") is True:
            continue
        tag = str(release.get("tag_name") or "").strip()
        if not tag:
            continue
        if first_non_draft_tag is None:
            first_non_draft_tag = tag
        if latest_stable_tag is None and release.get("prerelease") is not True:
            latest_stable_tag = tag
        live_sum = 0
        assets = release.get("assets")
        if isinstance(assets, list):
            for asset in assets:
                if not isinstance(asset, dict):
                    continue
                name = str(asset.get("name") or "")
                if is_app_installer_asset(name):
                    live_sum += _as_non_neg_int(asset.get("download_count"))
        by_release[tag] = max(by_release.get(tag, 0), live_sum)

    sorted_by_release = dict(sorted(by_release.items()))
    prev_latest = prev.get("latest_tag") if isinstance(prev.get("latest_tag"), str) else None
    latest_tag = latest_stable_tag or first_non_draft_tag or prev_latest
    latest_downloads = sorted_by_release.get(latest_tag, 0) if latest_tag else 0
    return {
        "repo": app_repo,
        "total_downloads": sum(sorted_by_release.values()),
        "latest_tag": latest_tag,
        "latest_downloads": latest_downloads,
        "by_release": sorted_by_release,
    }


def stats_changed(prev_stats: dict[str, Any] | None, next_stats: dict[str, Any]) -> bool:
    """Compare stats payloads ignoring `generated_at` for idempotent Release updates."""
    if not isinstance(prev_stats, dict):
        return True
    prev_key = (
        prev_stats.get("schema_version"),
        prev_stats.get("release_tag"),
        prev_stats.get("app"),
        prev_stats.get("packs"),
    )
    next_key = (
        next_stats.get("schema_version"),
        next_stats.get("release_tag"),
        next_stats.get("app"),
        next_stats.get("packs"),
    )
    return prev_key != next_key


class GitHubApiError(RuntimeError):
    def __init__(self, status: int | None, message: str) -> None:
        super().__init__(message)
        self.status = status


class GitHubClient:
    """Minimal stdlib GitHub REST client scoped strictly to HTTPS requests."""

    def __init__(self, token: str | None = None, timeout: int = 60) -> None:
        self.token = token.strip() if token else None
        self.timeout = timeout

    def _api_request(
        self,
        method: str,
        url: str,
        data: bytes | None = None,
        content_type: str | None = None,
    ) -> tuple[bytes, dict[str, str]]:
        if not url.startswith("https://api.github.com/") and not url.startswith("https://uploads.github.com/"):
            raise ValueError(f"refusing to send authenticated GitHub request to {url!r}")
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": USER_AGENT,
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if content_type:
            headers["Content-Type"] = content_type
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                resp_headers = {k.lower(): v for k, v in resp.headers.items()}
                return resp.read(), resp_headers
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")[:500]
            raise GitHubApiError(exc.code, f"GitHub API {method} {url} failed: HTTP {exc.code} {body}") from exc
        except urllib.error.URLError as exc:
            raise GitHubApiError(None, f"GitHub API {method} {url} failed: {exc.reason}") from exc

    def download_public_url(self, url: str) -> bytes:
        """Download a Release asset without forwarding the GitHub Authorization header."""
        if not url.startswith("https://"):
            raise ValueError(f"only https:// URLs are allowed: {url!r}")
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"}, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            raise GitHubApiError(exc.code, f"Download {url} failed: HTTP {exc.code}") from exc
        except urllib.error.URLError as exc:
            raise GitHubApiError(None, f"Download {url} failed: {exc.reason}") from exc

    def get_json(self, path: str) -> Any:
        raw, _ = self._api_request("GET", f"{API_BASE}{path}")
        return json.loads(raw.decode("utf-8"))

    def get_paginated(self, path: str) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        next_url: str | None = f"{API_BASE}{path}"
        while next_url:
            if not next_url.startswith(f"{API_BASE}/"):
                raise GitHubApiError(None, f"unexpected pagination URL: {next_url!r}")
            raw, headers = self._api_request("GET", next_url)
            page = json.loads(raw.decode("utf-8"))
            if isinstance(page, list):
                results.extend(item for item in page if isinstance(item, dict))
            link_header = headers.get("link", "")
            match = _NEXT_LINK_RE.search(link_header)
            next_url = match.group(1) if match else None
        return results

    def ensure_release(self, repo: str, tag: str) -> dict[str, Any]:
        encoded_tag = urllib.parse.quote(tag, safe="")
        try:
            return self.get_json(f"/repos/{repo}/releases/tags/{encoded_tag}")
        except GitHubApiError as exc:
            if exc.status != 404:
                raise
        payload = json.dumps(
            {
                "tag_name": tag,
                "name": DEFAULT_RELEASE_NAME,
                "body": DEFAULT_RELEASE_BODY,
                "draft": False,
                "prerelease": False,
            }
        ).encode("utf-8")
        raw, _ = self._api_request(
            "POST",
            f"{API_BASE}/repos/{repo}/releases",
            data=payload,
            content_type="application/json",
        )
        return json.loads(raw.decode("utf-8"))

    def list_release_assets(self, repo: str, release_id: int) -> list[dict[str, Any]]:
        return self.get_paginated(f"/repos/{repo}/releases/{release_id}/assets?per_page=100")

    def delete_asset(self, repo: str, asset_id: int) -> None:
        self._api_request("DELETE", f"{API_BASE}/repos/{repo}/releases/assets/{asset_id}")

    def upload_asset(self, upload_url_template: str, name: str, data: bytes, content_type: str) -> dict[str, Any]:
        base_url = upload_url_template.split("{", 1)[0]
        encoded_name = urllib.parse.quote(name, safe="")
        url = f"{base_url}?name={encoded_name}"
        raw, _ = self._api_request("POST", url, data=data, content_type=content_type)
        return json.loads(raw.decode("utf-8"))


def _index_live_assets(raw_assets: object) -> dict[str, dict[str, Any]]:
    assets: dict[str, dict[str, Any]] = {}
    if isinstance(raw_assets, list):
        for asset in raw_assets:
            if isinstance(asset, dict) and isinstance(asset.get("name"), str):
                assets[asset["name"]] = asset
    return assets


def _load_existing_stats(api: GitHubClient, live_assets: dict[str, dict[str, Any]]) -> dict[str, Any]:
    asset = live_assets.get(STATS_ASSET_NAME)
    if not asset:
        return {}
    url = asset.get("browser_download_url")
    if not isinstance(url, str) or not url.startswith("https://"):
        return {}
    try:
        raw = api.download_public_url(url)
        parsed = json.loads(raw.decode("utf-8"))
    except (GitHubApiError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        print(f"[warn] could not read existing {STATS_ASSET_NAME}: {exc}", file=sys.stderr)
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _detect_packs_repo(explicit: str | None) -> str:
    if explicit and explicit.strip():
        return explicit.strip()
    env_repo = os.environ.get("PACKS_REPO") or os.environ.get("GITHUB_REPOSITORY")
    if env_repo and env_repo.strip():
        return env_repo.strip()
    return "FloranceYeh/Fluctus-Community-Packs"


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync community packs to rolling Release and update stats.json")
    parser.add_argument("--dry-run", action="store_true", help="validate and print planned actions without API writes")
    parser.add_argument("--tag", default=DEFAULT_RELEASE_TAG, help=f"rolling release tag (default: {DEFAULT_RELEASE_TAG})")
    parser.add_argument("--packs-repo", default=None, help="GitHub owner/repo hosting community packs")
    parser.add_argument(
        "--app-repo",
        default=os.environ.get("APP_REPO", DEFAULT_APP_REPO),
        help=f"GitHub owner/repo hosting app releases (default: {DEFAULT_APP_REPO})",
    )
    parser.add_argument("--skip-app-fetch", action="store_true", help="skip fetching app release download stats")
    parser.add_argument("--force-stats", action="store_true", help="re-upload stats.json even when counts are unchanged")
    args = parser.parse_args()

    records, errors = build_records()
    if errors:
        print("\n".join(f"ERROR: {err}" for err in errors), file=sys.stderr)
        return 1

    packs_repo = _detect_packs_repo(args.packs_repo)
    if args.dry_run:
        actions, _ = plan_pack_sync(records, {}, {})
        print(f"[dry-run] validated {len(records)} pack(s), {len(actions)} Release asset(s) for {packs_repo}@{args.tag}:")
        for item in actions:
            print(f"  - {item['action']}: {item['directory']} -> {item['asset_name']}")
        if not args.skip_app_fetch:
            print(f"[dry-run] would aggregate app release downloads from {args.app_repo}")
        return 0

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        print("ERROR: GITHUB_TOKEN (or GH_TOKEN) is required unless --dry-run is specified", file=sys.stderr)
        return 1

    api = GitHubClient(token=token)
    release = api.ensure_release(packs_repo, args.tag)
    upload_url = str(release.get("upload_url") or "")
    if not upload_url:
        print("ERROR: release response missing upload_url", file=sys.stderr)
        return 1

    release_id = release.get("id")
    if isinstance(release_id, int):
        live_assets = _index_live_assets(api.list_release_assets(packs_repo, release_id))
    else:
        live_assets = _index_live_assets(release.get("assets"))
    prev_stats = _load_existing_stats(api, live_assets)
    prev_packs = prev_stats.get("packs") if isinstance(prev_stats.get("packs"), dict) else {}
    prev_app = prev_stats.get("app") if isinstance(prev_stats.get("app"), dict) else None

    actions, _ = plan_pack_sync(records, live_assets, prev_packs)
    replaced_live_counts: dict[str, int] = {}
    for item in actions:
        action = item["action"]
        asset_name = item["asset_name"]
        record = item["record"]
        if action == "skip":
            print(f"[skip] {asset_name} is up to date")
            continue
        pack_path = ROOT / str(record["file"])
        data = pack_path.read_bytes()
        if action == "replace":
            old_asset = item["live_asset"]
            old_id = int(old_asset["id"])
            replaced_live_counts[asset_name] = _as_non_neg_int(old_asset.get("download_count"))
            print(
                f"[replace] {asset_name} (banking {replaced_live_counts[asset_name]} download(s), "
                f"deleting asset {old_id})"
            )
            api.delete_asset(packs_repo, old_id)
        else:
            print(f"[upload] {asset_name} ({len(data)} bytes)")
        uploaded = api.upload_asset(upload_url, asset_name, data, "application/octet-stream")
        live_assets[asset_name] = uploaded

    next_packs = compute_next_pack_stats(records, live_assets, prev_packs, replaced_live_counts)
    if args.skip_app_fetch:
        next_app = copy.deepcopy(prev_app) if prev_app is not None else aggregate_app_downloads(args.app_repo, [], None)
    else:
        try:
            app_releases = api.get_paginated(f"/repos/{args.app_repo}/releases?per_page=100")
            next_app = aggregate_app_downloads(args.app_repo, app_releases, prev_app)
        except (GitHubApiError, ValueError, json.JSONDecodeError) as exc:
            print(f"[warn] failed to fetch app releases from {args.app_repo}, keeping previous snapshot: {exc}", file=sys.stderr)
            next_app = copy.deepcopy(prev_app) if prev_app is not None else aggregate_app_downloads(args.app_repo, [], None)

    next_stats: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "release_tag": args.tag,
        "app": next_app,
        "packs": next_packs,
    }

    has_stats_asset = STATS_ASSET_NAME in live_assets
    if has_stats_asset and not args.force_stats and not stats_changed(prev_stats, next_stats):
        print(f"[skip] {STATS_ASSET_NAME} counts are unchanged")
        return 0

    encoded_stats = (json.dumps(next_stats, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if has_stats_asset:
        old_stats_id = int(live_assets[STATS_ASSET_NAME]["id"])
        api.delete_asset(packs_repo, old_stats_id)
    api.upload_asset(upload_url, STATS_ASSET_NAME, encoded_stats, "application/json")
    print(f"[upload] {STATS_ASSET_NAME} ({len(encoded_stats)} bytes, {len(next_packs)} pack(s), app_total={next_app['total_downloads']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
